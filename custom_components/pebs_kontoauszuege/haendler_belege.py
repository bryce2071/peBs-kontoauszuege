"""Belege von Händlern aus dem Postfach: was hinter einer Zahlung an GitHub (ab 1.41.0) oder Amazon (ab 1.43.0) steckt.

Kontoauszug und PayPal-Mail nennen bei GitHub nur den Händler. Wofür bezahlt wurde (Sponsoring eines Projekts, Abo),
steht allein in der Mail „Payment Receipt“ von GitHub. ``lesen`` macht daraus einen Beleg, ``anwenden`` ordnet ihn zu:
GitHub rechnet in Dollar ab, deshalb über Händler, Tag und einen passenden Kurs statt über den genauen Betrag. Fehlt
die Mail eines Monats, gilt der Posten der Belege davor und danach, wenn beide gleich sind (zuordnung „serie“).

Amazon: Die „Bestellbestätigung“ nennt Bestellnummer, Artikel, Preise und Endbetrag – auch zu Bestellungen vor dem
Beginn von peBs Bestellliste. Zugeordnet über die Bestellnummer im Verwendungszweck, ohne Nummer über genau den
Endbetrag. Was peBs Bestellliste schon zugeordnet hat, bleibt.

Nur Anzeige und Suche. Die Mails kommen mit denen von PayPal (koordinator._paypal_lauf). Ohne Home Assistant testbar.
"""

from __future__ import annotations

import re
from typing import Any

from .hilfen import tage, text_norm

ART = "haendler"
SUCHE = "(from:noreply@github.com subject:receipt) from:bestellbestaetigung@amazon.de"  # in { }: eins davon
ABSENDER = ["noreply@github.com", "bestellbestaetigung@amazon.de"]
FENSTER = (-1, 6)  # Tage vom Beleg bis zur Buchung
KURS = (0.6, 1.3)  # so viel Euro je Dollar sind möglich (mit Gebühren und Steuer)
SERIE_TAGE = 70  # so weit dürfen die Belege davor und danach weg sein
FENSTER_AMAZON = (0, 21)  # Tage von der Bestellung bis zur Abbuchung (beim Versand), ohne Bestellnummer
AMAZON_NR = re.compile(r"\b[D\d]\d\d-\d{7}-\d{7}\b")

_SUMME = re.compile(r"^(?:sub)?total\b|\bamount\s*:|^(?:tax|vat|gst|sales tax|discount|credit)\b", re.I)


def _posten(zeile: str, sponsoring: bool) -> str:
    z = re.sub(r"\$\s*(\d[\d.,]*)", r"\1 $", zeile)
    z = re.sub(r"(\d) \$ USD\b", r"\1 $", z)
    z = re.sub(r"\s*(?:/|\ba|\bper)\s*month\b", " im Monat", z, flags=re.I)
    z = re.sub(r"\s*(?:/|\ba|\bper)\s*year\b", " im Jahr", z, flags=re.I)
    z = " ".join(re.sub(r"\s+-\s+", " – ", z).split())
    return f"Sponsoring {z}" if sponsoring else z


def _amazon(mail: dict[str, Any], zeilen: list[str], datum: str) -> dict[str, Any] | None:
    """Bestellbestätigung → {bestellungen: [{nr, summe, posten: [[Artikel, Preis]]}]} (eine Mail kann mehrere haben)."""
    je: dict[str, dict[str, Any]] = {}
    nr, summe_folgt = "", False
    for i, z in enumerate(zeilen):
        if m := AMAZON_NR.search(z):
            nr = m.group(0)
            je.setdefault(nr, {"nr": nr, "summe": None, "posten": []})
            continue
        if not nr:
            continue
        if re.match(r"Endbetrag\b", z, re.I):
            summe_folgt = True
        if m := re.search(r"EUR\s*(\d[\d.]*,\d{2})", z):
            wert = float(m.group(1).replace(".", "").replace(",", "."))
            if summe_folgt:
                je[nr]["summe"], summe_folgt = wert, False
            elif je[nr]["posten"] and je[nr]["posten"][-1][1] is None:
                je[nr]["posten"][-1][1] = wert
            continue
        weiter = zeilen[i + 1] if i + 1 < len(zeilen) else ""
        # Format ab 2025: „7 99 €“ je Artikel, am Ende „Summe“ und „37.96€“ (über alle Bestellungen der Mail)
        if (m := re.fullmatch(r"(\d[\d.]*) (\d{2}) €", z)) and je[nr]["posten"] and je[nr]["posten"][-1][1] is None:
            je[nr]["posten"][-1][1] = float(f"{m.group(1).replace('.', '')}.{m.group(2)}")
            continue
        if z == "Summe" and len(je) == 1 and (m := re.fullmatch(r"(\d[\d,]*\.\d{2})\s*€", weiter)):
            je[nr]["summe"] = float(m.group(1).replace(",", ""))
            break
        if re.match(r"(?:Zustand|Verkauft von)\s*:|Verkauf durch ", weiter) and not re.match(r"(?:Zustand|Verkauft von|Verkauf durch|EUR)\b", z):
            je[nr]["posten"].append([z[:160], None])
    best = [x for x in je.values() if x["posten"]]
    return {"id": f"hb{mail.get('uid')}", "art": ART, "haendler": "Amazon", "datum": datum,
            "bestellungen": best} if best else None


def lesen(mail: dict[str, Any]) -> dict[str, Any] | None:
    """Mail „Payment Receipt“ von GitHub oder Bestellbestätigung von Amazon (uid, datum, von, text) → Beleg oder None."""
    von = str(mail.get("von") or "").lower()
    if "github" not in von and "@amazon.de" not in von:
        return None
    zeilen = [" ".join(z.split()) for z in str(mail.get("text") or "").splitlines()]
    zeilen = [z for z in zeilen if z]
    if "@amazon.de" in von:
        datum = str(mail.get("datum") or "")[:10]
        return _amazon(mail, zeilen, datum) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum) else None
    start = next((i for i, z in enumerate(zeilen) if z.upper().startswith("GITHUB RECEIPT")), None)
    datum = str(mail.get("datum") or "")[:10]
    if start is None or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum):
        return None
    posten, sponsoring, dollar, nr = [], False, None, ""
    for z in zeilen[start + 1:]:
        if m := re.match(r"Total\s*:\s*\$\s*([\d,]+(?:\.\d+)?)", z, re.I):
            dollar = float(m.group(1).replace(",", ""))
        elif m := re.match(r"Transaction ID\s*:\s*(\S+)", z, re.I):
            nr = m.group(1)[:60]
        elif dollar is None and re.match(r"Sponsorships?\s*:$", z, re.I):
            sponsoring = True
        elif dollar is None and z.endswith(":"):
            sponsoring = False
        elif dollar is None and not _SUMME.search(z):
            posten.append(_posten(z, sponsoring))
    if not dollar or not posten:
        return None
    b = {"id": f"hb{mail.get('uid')}", "art": ART, "haendler": "GitHub", "artikel": "; ".join(posten)[:200],
         "dollar": dollar, "datum": datum}
    return b | ({"nr": nr} if nr else {})


def _passt(b: dict[str, Any]) -> bool:
    text = f"{b.get('gegenpartei')} {b.get('zweck')} {(b.get('_paypal_beleg') or {}).get('haendler')}"
    return "github" in text_norm(text)


def _cent(v: Any) -> int:
    return round(abs(float(v or 0)) * 100)


def _amazon_anwenden(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]]) -> None:
    je_nr = {x["nr"]: (b, x) for b in belege for x in b.get("bestellungen") or []}
    if not je_nr:
        return

    def setzen(b: dict[str, Any], nr: str, zuordnung: str) -> None:
        mail, x = je_nr[nr]
        genau = [p for p in x["posten"] if p[1] is not None and _cent(p[1]) == _cent(b["betrag"])]
        namen = [p[0] for p in (genau if len(genau) == 1 else x["posten"])]
        text = "; ".join(namen[:3]) + (f" +{len(namen) - 3}" if len(namen) > 3 else "")
        b["_haendler_beleg"] = {"haendler": "Amazon", "artikel": text, "datum": mail["datum"], "nr": nr,
                                "beleg": mail["id"], "zuordnung": zuordnung, "summe": x["summe"],
                                "teil": len(genau) != 1 and _cent(x["summe"]) != _cent(b["betrag"])}

    benutzt: set[str] = set()
    offen: dict[int, list[dict[str, Any]]] = {}
    for b in buchungen:
        if b.get("_bestellung") or b.get("_haendler_beleg") or b.get("_bon_teil") or b.get("split") or b.get("_beitrag"):
            continue
        if m := AMAZON_NR.search(str(b.get("zweck") or "")):
            if m.group(0) in je_nr:
                setzen(b, m.group(0), "nummer")
                benutzt.add(m.group(0))
        elif (b.get("betrag") or 0) < 0 and (b.get("_paar") or {}).get("rolle") != "abbuchung" and re.search(
                r"amazon|amzn", text_norm(f"{b.get('gegenpartei')} {b.get('zweck')} {b.get('_paypal_fuer') or ''}")):
            offen.setdefault(_cent(b["betrag"]), []).append(b)
    kanten = sorted(((d, b["uid"], nr, b) for nr, (mail, x) in je_nr.items() if nr not in benutzt and x["summe"]
                     for b in offen.get(_cent(x["summe"]), ())
                     if FENSTER_AMAZON[0] <= (d := tage(mail["datum"], b["datum"])) <= FENSTER_AMAZON[1]),
                    key=lambda k: k[:3])
    for d, uid, nr, b in kanten:
        # zwei verschiedene Bestellungen gleich nah: lieber keine als eine geratene
        if nr in benutzt or b.get("_haendler_beleg") or any(
                e == d and u == uid and n != nr and n not in benutzt for e, u, n, _b in kanten):
            continue
        benutzt.add(nr)
        setzen(b, nr, "betrag")


def anwenden(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]]) -> None:
    """GitHub und Amazon zuordnen; die Abbuchung eines PayPal-Paars bekommt den Beleg der Zahlung."""
    _github_anwenden(buchungen, [x for x in belege if x.get("haendler") == "GitHub"])
    _amazon_anwenden(buchungen, [x for x in belege if x.get("haendler") == "Amazon"])
    je_uid = {b["uid"]: b for b in buchungen}
    for b in buchungen:
        p = b.get("_paar") or {}
        if p.get("rolle") == "abbuchung" and not b.get("_haendler_beleg") and (
                h := (je_uid.get(p.get("id")) or {}).get("_haendler_beleg")):
            b["_haendler_beleg"] = {**h, "zuordnung": "serie" if h["zuordnung"] == "serie" else "paar"}


def _github_anwenden(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]]) -> None:
    """Setzt ``_haendler_beleg`` (Felder des Belegs, zuordnung „datum“, „paar“ oder „serie“). Eins zu eins; passen zwei
    Belege mit verschiedenen Posten gleich gut, bleibt die Buchung ohne."""
    if not belege:
        return
    ziel = [b for b in buchungen if (b.get("betrag") or 0) < 0 and not b.get("_bon_teil") and not b.get("split")
            and (b.get("_paar") or {}).get("rolle") != "abbuchung" and _passt(b)]

    def kurs_ok(b: dict[str, Any], x: dict[str, Any]) -> bool:
        return KURS[0] <= abs(b["betrag"]) / x["dollar"] <= KURS[1]

    def setzen(b: dict[str, Any], x: dict[str, Any], zuordnung: str) -> None:
        b["_haendler_beleg"] = {**{k: v for k, v in x.items() if k not in ("id", "art")}, "beleg": x["id"],
                                "zuordnung": zuordnung}

    kanten = sorted(((abs(d), b["uid"], x["id"], b, x) for b in ziel for x in belege
                     if FENSTER[0] <= (d := tage(x["datum"], b["datum"])) <= FENSTER[1] and kurs_ok(b, x)),
                    key=lambda k: k[:3])
    benutzt: set[str] = set()
    unklar: set[str] = set()
    for d, uid, xid, b, x in kanten:
        if xid in benutzt or uid in unklar or b.get("_haendler_beleg"):
            continue
        if any(e == d and u == uid and i not in benutzt and y["artikel"] != x["artikel"] for e, u, i, _b, y in kanten):
            unklar.add(uid)
            continue
        benutzt.add(xid)
        setzen(b, x, "datum")
    for b in ziel:
        if b.get("_haendler_beleg") or b["uid"] in unklar:
            continue
        nah = [x for x in belege if abs(tage(x["datum"], b["datum"])) <= SERIE_TAGE]
        vor = max((x for x in nah if x["datum"] <= b["datum"]), key=lambda x: x["datum"], default=None)
        nach = min((x for x in nah if x["datum"] > b["datum"]), key=lambda x: x["datum"], default=None)
        if vor and nach and vor["artikel"] == nach["artikel"] and kurs_ok(b, vor):
            setzen(b, {k: v for k, v in vor.items() if k != "nr"}, "serie")
