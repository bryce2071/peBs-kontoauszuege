"""PayPal-Belege aus dem Postfach (ab 1.40.0): wofür eine Zahlung mit PayPal war.

Im Kontoauszug steht bei PayPal oft kein Händler (Raten, „Später bezahlen“, Geld an Personen) und nie, was gekauft
wurde. Eine Abfrage der PayPal-Aktivitäten bietet PayPal Privatkonten nicht an – zu fast jeder Zahlung schickt es aber
eine Mail mit Händler, Betrag, Datum, Transaktionscode und oft Artikel, Bestellnummer oder Mitteilung. ``lesen`` macht
daraus einen Beleg, ``anwenden`` ordnet ihn der Buchung zu (gleicher Betrag auf den Cent, Tage daneben, Händlername):

1. Zahlung im PayPal-Konto (und über das Paar ihre Abbuchung bei Bank oder Karte),
2. Rate bzw. „Bezahlung nach 30 Tagen“ → Abbuchung ohne Händler, mit dem Kauf dahinter,
3. übrige Belege → Abbuchung ohne Zahlung im PayPal-Konto,
4. Belege eines anderen Inhabers (weitergeleitete Mails, z. B. des Partners) → Abbuchung über dessen Mandat.

Nur Anzeige und Suche – Umbuchung, Kategorie und Verträge bleiben, wie sie sind. Ohne Home Assistant testbar.
"""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

from . import haendler_belege, paare
from .google import _MONATE, _preise, _zeilen, datum_lesen
from .hilfen import tage, text_norm

# Erhöhen, wenn gespeicherte Belege nach einer Änderung am Lesen falsch wären – dann wird alles neu gelesen
LESER_VERSION = 1
# Ab 1.41.0 kommen die Belege von GitHub (ab 1.43.0 auch Amazon) mit (haendler_belege.py) – { } heißt in Gmail „eins davon“
SUCHE = {"suche": "{from:service@paypal.de from:service@paypal.com from:service@intl.paypal.com "
                  f"{haendler_belege.SUCHE}}}",
         "absender": ["paypal.de", "paypal.com", *haendler_belege.ABSENDER]}

FENSTER = (-2, 5)  # Tage vom Beleg bis zur Buchung im PayPal-Konto
FENSTER_BANK = (-1, 8)  # … bis zur Abbuchung bei Bank oder Karte
FENSTER_RATE = (-3, 7)  # … von der angekündigten Rate bis zur Abbuchung
OHNE_NAMEN = 3  # nennt die Buchung den Händler nicht (oder anders), höchstens so viele Tage daneben

_MONAT = "|".join(sorted(_MONATE, key=len, reverse=True))
_TAG = rf"\d{{1,2}}\.\s*(?i:{_MONAT})\.?\s+\d{{4}}"
_GELD = r"(?:€\s*\d[\d.,]*|\d[\d.,]*\s*€)(?:\s*EUR)?"
_CODE = re.compile(r"\b((?:O-)?[0-9A-Z]{17})\b")


def _euro(s: Any) -> float | None:
    p = _preise(str(s or ""))
    return p[0][0] if p else None


def _nach(zeilen: list[str], kopf: str) -> str:
    """Rest der Zeile nach ``kopf``, sonst die nächste Zeile."""
    for i, z in enumerate(zeilen):
        if m := re.match(kopf + r"\s*:?\s*(.*)$", z, re.I):
            return m.group(1).strip() or (zeilen[i + 1] if i + 1 < len(zeilen) else "")
    return ""


def _name(s: str) -> str:
    s = re.sub(r"\s*\([^)]*@[^)]*\)", "", " ".join(str(s or "").split())).strip(" .,…")
    return s[:80]


def lesen(mail: dict[str, Any]) -> dict[str, Any] | None:
    """Mail von PayPal (uid, datum, betreff, text) → Beleg oder None (Login, Werbung, Vertragstexte, fremde Währung
    ohne Euro-Betrag). ``art``: zahlung, karte, person, bestellt (nur autorisiert), eingang, erstattung, rate, spaeter,
    plan (neue Ratenzahlung mit allen Terminen)."""
    zeilen = _zeilen(mail.get("text"))
    voll = "\n".join(zeilen).split("Copyright ©")[0]
    betreff = " ".join(str(mail.get("betreff") or "").split())
    kopf = "\n".join(zeilen[:14])
    inhaber = ""
    if m := re.search(r"(?:^|\n)Hallo,? ([^\n!,]{3,60})|(?:^|\n)([^\n,]{3,60}), hier ist Ihr Beleg", kopf):
        inhaber = _name(m.group(1) or m.group(2))
    b: dict[str, Any] = {"art": "", "haendler": "", "betrag": None, "inhaber": inhaber}
    datum = None

    if m := re.search(rf"Ihre (?:nächste )?Zahlung über ({_GELD}) wird am ({_TAG})[^\n]*abgebucht", voll):
        # angekündigte Abbuchung: Rate oder „Bezahlung nach 30 Tagen“
        rate = "nächste Rate" in voll or "Ratenzahlung" in betreff
        b.update(art="rate" if rate else "spaeter", betrag=_euro(m.group(1)), haendler=_nach(zeilen, "Händler"))
        datum = datum_lesen(m.group(2))
        if rate:
            b["offen"] = _euro(_nach(zeilen, "Ausstehender Gesamtbetrag"))
            n = len(re.findall(rf"\n\*?\s*{_GELD} am {_TAG}", voll))
            if b["offen"] and abs(n * b["betrag"] - b["offen"]) < b["betrag"] / 2:  # lange Pläne nennt PayPal gekürzt
                b["raten"] = n
    elif m := re.search(rf"Wir haben (.+?) in Ihrem Namen bezahlt.{{0,80}}?Einkauf über ({_GELD})", voll, re.S):
        termine = [[datum_lesen(d), _euro(p)] for p, d in re.findall(rf"({_GELD}) am ({_TAG})", voll)]
        b.update(art="plan", haendler=m.group(1), betrag=_euro(m.group(2)), termine=[t for t in termine if t[0] and t[1]])
    elif re.search(r"\b(?:Rückzahlung|Erstattung|zurückgezahlt)\b", "\n".join([betreff, *zeilen[:3]]), re.I):
        m = re.search(rf"(?:^|\n)(.+?) hat Ihnen ({_GELD})", voll)
        v = re.search(r"(?:Rückzahlung|Erstattung) von (.+?)(?: erhalten| über |$)", betreff, re.I)
        b.update(art="erstattung", haendler=m.group(1) if m else v.group(1) if v else "",
                 betrag=_euro(m.group(2)) if m else _euro(_nach(zeilen, "Zurückgezahlter Betrag"))
                 or _euro(next((z for z in zeilen if "€" in z), "")))
        datum = datum_lesen(_nach(zeilen, "Transaktionsdatum der Rückzahlung"))
    elif m := re.search(rf"(?:^|\n)(.+?) hat (?:dir|Ihnen) ({_GELD}) gesendet", voll):
        b.update(art="eingang", haendler=m.group(1), betrag=_euro(m.group(2)))
    elif m := re.search(r"PayPal Card bei (.+?) am (.+?) verwendet", voll):
        b.update(art="karte", haendler=m.group(1), betrag=_euro(_nach(zeilen, "Gesamtbetrag")))
        datum = datum_lesen(m.group(2))
    elif m := re.search(rf"(?:Sie haben|Du hast) (?:eine Zahlung über )?({_GELD}) an (.+?) (gezahlt|gesendet|autorisiert)",
                        voll):
        b.update(betrag=_euro(m.group(1)), haendler=m.group(2),
                 art={"gesendet": "person", "autorisiert": "bestellt"}.get(m.group(3), "zahlung"))
    elif m := re.search(rf"(?:Sie haben|Du hast) ({_GELD}) per Link gesendet", voll):
        b.update(art="person", betrag=_euro(m.group(1)))
    elif m := re.search(rf"Sie haben eine Bestellung über ({_GELD}) bei (.+?) aufgegeben", voll):
        b.update(art="bestellt", betrag=_euro(m.group(1)), haendler=m.group(2))
    elif m := re.search(rf"(?:^|\n)Sie haben (.+?) ({_GELD}) gezahlt", voll):
        b.update(art="zahlung", haendler=m.group(1), betrag=_euro(m.group(2)))
    elif m := re.search(r"(?:^|\n)Vielen Dank für Ihre Zahlung an ([^\n]+)", voll):
        b.update(art="zahlung", haendler=m.group(1), betrag=_euro(_nach(zeilen, "Zahlungsbetrag")),
                 artikel=_nach(zeilen, "Zahlungen für"))
    elif "hier ist Ihr Beleg" in kopf:
        h = re.sub(r"\s*Sie haben keine Nachricht eingegeben.*$", "",
                   _nach(zeilen, "Zahlung an Mitteilung an Zahlungsempfänger"))
        b.update(art="zahlung", haendler=h, betrag=_euro(_nach(zeilen, "Gesamtbetrag dieser Transaktion")))
    if not b["art"] or not b["betrag"]:
        return None
    b["haendler"] = _name(b["haendler"])

    if not datum and (i := voll.find("Transaktionsdatum")) >= 0:
        datum = datum_lesen(voll[i:i + 160])
    if not datum and (m := re.search(r"Transaktionscode Date\n([^\n]+)", voll)):
        datum = datum_lesen(m.group(1))
    datum = datum or str(mail.get("datum") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum):
        return None
    if (i := voll.find("Transaktionscode")) >= 0 and (c := _CODE.search(voll[i:i + 160])):
        b["code"] = c.group(1)
    if m := re.search(r"(?:Bestellnummer|Rechnungsnummer)\s*:?\s*\*?\s*([A-Za-z0-9][\w\-/.]{3,45})", voll):
        b["nr"] = m.group(1)
    if not b.get("artikel"):
        # „Musterartikel 12,00 €“ direkt vor „Menge: 1“; reine Kürzel („3GVW-FF“) sind eine Nummer, kein Artikel
        namen = [" ".join(x.split()) for x in re.findall(r"\n([^\n]+?)\s+\d[\d.,]*\s*€\s*\nMenge\s*:", voll)]
        b["artikel"] = "; ".join(n for n in namen if not re.fullmatch(r"[A-Z0-9\-]{4,}|(?=\S*\d)[a-z0-9\-]{12,}\.*", n))
        if not b.get("nr") and namen and not b["artikel"]:
            b["nr"] = namen[0][:45]
    b["artikel"] = re.sub(r"\.{3}(?=;|$)", " …", str(b["artikel"]))[:160]
    if b["art"] in ("person", "eingang", "erstattung"):
        for i, z in enumerate(zeilen):
            if m := re.match(r"(?:Deine|Ihre) Mitteilung\b(?: an)?\s*(.*)$", z):
                rest = m.group(1).strip()
                if b["haendler"] and rest.startswith(b["haendler"]):
                    rest = rest[len(b["haendler"]):].strip()
                b["mitteilung"] = (rest or (zeilen[i + 1] if i + 1 < len(zeilen) else ""))[:160]
                break
    uid = str(mail.get("uid") or "")
    return {k: v for k, v in b.items() if v not in (None, "", [])} | {"id": f"pp{uid}", "datum": datum}


# ---------------------------------------------------------------- Zuordnung

_ALLGEMEIN = {"gmbh", "limited", "ireland", "europe", "deutschland", "payment", "payments", "online", "shop", "store",
              "retail", "group", "paypal", "einkauf", "consulting", "software"}


def _woerter(*texte: Any) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{4,}", text_norm(" ".join(str(t or "") for t in texte)).replace("amzn", "amazon"))
            if w not in _ALLGEMEIN and not w.isdigit()}


def _name_passt(x: dict[str, Any], b: dict[str, Any]) -> bool:
    a, z = _woerter(x.get("haendler")), _woerter(b.get("gegenpartei"), b.get("zweck"))
    return any(v.startswith(w[:6]) or w.startswith(v[:6]) for w in a for v in z)


def _cent(v: Any) -> int:
    return round(abs(float(v or 0)) * 100)


def _vergeben(belege: list[dict[str, Any]], buchungen: list[dict[str, Any]], fenster: tuple[int, int],
              benutzt: set[str]) -> int:
    """Eins zu eins: mit passendem Namen zuerst, dann der kleinste Abstand. Passen ohne Namen zwei Belege verschiedener
    Händler gleich gut, bleibt die Buchung ohne Beleg."""
    je: dict[int, list[dict[str, Any]]] = {}
    for b in buchungen:
        if b.get("betrag") and not b.get("_paypal_beleg") and not b.get("split") and not b.get("_bon_teil"):
            je.setdefault(_cent(b["betrag"]), []).append(b)
    kanten = []
    for x in belege:
        if x["id"] in benutzt:
            continue
        ein = x["art"] in ("eingang", "erstattung")
        for b in je.get(_cent(x["betrag"]), ()):
            d = tage(x["datum"], b["datum"])
            if (b["betrag"] > 0) != ein or not fenster[0] <= d <= fenster[1]:
                continue
            name = _name_passt(x, b)
            if not name and x["art"] not in ("rate", "spaeter") and abs(d) > OHNE_NAMEN:
                continue
            kanten.append(((not name, x["art"] == "bestellt", abs(d)), x["id"], b["uid"], x, b))
    kanten.sort(key=lambda k: k[:3])
    n = 0
    for wert, xid, uid, x, b in kanten:
        if xid in benutzt or b.get("_paypal_beleg"):
            continue
        if wert[0] and any(w == wert and u == uid and i != xid and i not in benutzt
                           and y.get("haendler") != x.get("haendler") for w, i, u, y, _b in kanten):
            continue
        benutzt.add(xid)
        b["_paypal_beleg"] = {**{k: v for k, v in x.items() if k not in ("id", "inhaber", "termine")},
                              "beleg": xid, "zuordnung": "betrag"}
        n += 1
    return n


def _raten(belege: list[dict[str, Any]], zahlungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Angekündigte Abbuchungen mit dem Kauf dahinter; Raten aus einem Plan, zu denen keine Ankündigung da ist, dazu."""
    aus = [dict(x) for x in belege if x["art"] in ("rate", "spaeter")]
    plaene = [x for x in belege if x["art"] == "plan"]
    for p in plaene:
        termine = p.get("termine") or []
        for i, (tag, betrag) in enumerate(termine):
            if not any(x["art"] == "rate" and _cent(x["betrag"]) == _cent(betrag) and abs(tage(x["datum"], tag)) <= 3
                       for x in aus):
                aus.append({"id": f"{p['id']}r{i}", "art": "rate", "haendler": p.get("haendler", ""), "datum": tag,
                            "betrag": betrag, "inhaber": p.get("inhaber", ""), "raten": len(termine) - i,
                            "offen": round(sum(t[1] for t in termine[i:]), 2)})
    for x in aus:
        kauf = None
        if x["art"] == "rate":
            p = next((p for p in plaene if any(_cent(t[1]) == _cent(x["betrag"]) and abs(tage(t[0], x["datum"])) <= 3
                                               for t in p.get("termine") or [])), None)
            if p:
                kauf = {"datum": p["datum"], "betrag": p["betrag"], "nr": p.get("nr", "")}
        else:
            kauf = {"datum": None, "betrag": x["betrag"], "nr": ""}
        if not kauf:
            continue
        passend = [b for b in zahlungen if b["betrag"] < 0 and _cent(b["betrag"]) == _cent(kauf["betrag"]) and (
            abs(tage(kauf["datum"], b["datum"])) <= 5 if kauf["datum"] else 5 <= tage(b["datum"], x["datum"]) <= 65)]
        if passend:
            b = min(passend, key=lambda b: (not _name_passt(x, b), b["datum"], b["uid"]))
            best = b.get("_bestellung") or {}
            kauf.update(datum=b["datum"], id=b["uid"], artikel=[str(a)[:120] for a in best.get("artikel") or []][:4])
            kauf["nr"] = kauf["nr"] or str(best.get("nr") or "")
        if kauf["datum"]:
            x["kauf"] = {k: v for k, v in kauf.items() if v not in (None, "", [])}
    return aus


def anwenden(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]]) -> dict[str, Any]:
    """Setzt ``_paypal_beleg`` (Felder des Belegs, zuordnung „betrag“ oder „paar“) bzw. ``_paypal_ohne_beleg`` (PayPal
    nennt keinen Händler, und es gibt keinen Beleg) und ergänzt ``_paypal_fuer``. Rückgabe: Übersicht für die Karte."""
    konto = [b for b in buchungen if paare.ist_paypal_konto(b) and not b.get("_umbuchung")]
    abbuchungen = [b for b in buchungen if (b.get("betrag") or 0) < 0 and not b.get("_bon_teil")
                   and not b.get("split") and not (b.get("_paar") or {}).get("rolle")
                   and (b.get("_paypal_fremd") or paare._paypal_lastschrift(b))]
    eigene = [b for b in abbuchungen if not b.get("_paypal_fremd")]
    fremde = [b for b in abbuchungen if b.get("_paypal_fremd")]
    # Wem gehört das PayPal-Konto im Export? Dem Inhaber, dessen Belege dort am häufigsten passen
    je: dict[int, list[str]] = {}
    for b in konto:
        je.setdefault(_cent(b["betrag"]), []).append(b["datum"])
    treffer = Counter(x.get("inhaber", "") for x in belege
                      if any(FENSTER[0] <= tage(x["datum"], d) <= FENSTER[1] for d in je.get(_cent(x["betrag"]), ())))
    inhaber = treffer.most_common(1)[0][0] if treffer else ""
    meine = [x for x in belege if not x.get("inhaber") or x["inhaber"] == inhaber]
    andere = [x for x in belege if x.get("inhaber") and x["inhaber"] != inhaber] if inhaber else []
    benutzt: set[str] = set()

    zahlung = ("zahlung", "karte", "person", "bestellt", "eingang", "erstattung")
    _vergeben([x for x in meine if x["art"] in zahlung], konto, FENSTER, benutzt)
    je_uid = {b["uid"]: b for b in konto}
    for b in buchungen:
        p = b.get("_paar") or {}
        if p.get("rolle") == "abbuchung" and (z := je_uid.get(p.get("id"))) and z.get("_paypal_beleg"):
            b["_paypal_beleg"] = {**z["_paypal_beleg"], "zuordnung": "paar"}
    _vergeben(_raten(meine, konto), eigene, FENSTER_RATE, benutzt)
    _vergeben([x for x in meine if x["art"] in zahlung], eigene, FENSTER_BANK, benutzt)
    _vergeben(_raten(andere, []), fremde, FENSTER_RATE, benutzt)
    _vergeben([x for x in andere if x["art"] in zahlung], fremde, FENSTER_BANK, benutzt)

    for b in abbuchungen:
        g = b.get("_paypal_beleg")
        if g and g.get("haendler") and not b.get("_paypal_fuer"):
            b["_paypal_fuer"] = g["haendler"][:60]
        if not g and not b.get("_paypal_fuer") and not b.get("_google"):
            b["_paypal_ohne_beleg"] = True
    aus = [b for b in konto if b["betrag"] < 0]
    ohne = sorted((b for b in abbuchungen if b.get("_paypal_ohne_beleg")), key=lambda b: (b["datum"], b["uid"]))
    ab = min((x["datum"] for x in belege), default=None)
    return {
        "belege": len(belege), "ab": ab, "inhaber": inhaber,
        "andere_inhaber": sorted({x["inhaber"] for x in andere}),
        "zahlungen": len(aus), "zahlungen_mit": sum(1 for b in aus if b.get("_paypal_beleg")),
        "abbuchungen": len(eigene), "abbuchungen_mit": sum(1 for b in eigene if b.get("_paypal_beleg")),
        "fremde": len(fremde), "fremde_mit": sum(1 for b in fremde if b.get("_paypal_beleg")),
        "ohne": len(ohne), "ohne_fremd": sum(1 for b in ohne if b.get("_paypal_fremd")),
        "ohne_ids": [b["uid"] for b in ohne][-500:],
        "mit_ids": [b["uid"] for b in sorted((b for b in [*aus, *abbuchungen] if b.get("_paypal_beleg")),
                                             key=lambda b: (b["datum"], b["uid"]))][-500:],
    }
