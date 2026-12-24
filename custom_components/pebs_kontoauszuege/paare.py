"""Gegenbuchungen derselben Zahlung: Zahlung im PayPal-Konto ↔ Abbuchung bei Kreditkarte oder Girokonto.

Zahlt PayPal mit der Kreditkarte oder per Lastschrift vom Girokonto, steht ein Einkauf zweimal im Export: als Zahlung im
PayPal-Konto (mit dem Händler) und als Abbuchung bei Karte bzw. Bank. Finanzguru markiert die Abbuchung meist als
Umbuchung, aber nicht immer – dann zählte der Einkauf doppelt. Hier werden beide verbunden (``_paar``), und die
Abbuchung gilt als Umbuchung: Gezählt wird die Zahlung im PayPal-Konto, wie bei den übrigen PayPal-Umbuchungen.
Dasselbe gilt für Gutschriften (Erstattung zurück auf die Karte, Auszahlung von PayPal aufs Girokonto).

Dieselbe Zahlung ist es bei gleichem Betrag, wenigen Tagen Abstand (``FENSTER``) und einem Beleg dafür:
- „PayPal“ im Text der Abbuchung (Lastschrift „PayPal Europe …“, Karte „PAYPAL *…“ bzw. Zweck „PayPal“) – nicht
  „Zettle by PayPal“, das ist ein Kartenleser im Laden,
- derselbe Händler, nur bei Kreditkarten (deren Abrechnung nennt oft nur den Händler); „Google“ allein genügt hier
  nicht – Käufe bei Google mit Karte und mit PayPal sehen gleich aus,
- derselbe Händler bei einer Abbuchung vom Girokonto, die Finanzguru als Umbuchung markiert hat – auch ohne „PayPal“
  im Text („…/. HÄNDLER, Ihr Einkauf bei HÄNDLER“, ab 1.28.0),
- derselbe Google-Beleg an beiden Buchungen (``google_paare``, nach dem Abgleich der Belege in google.zuordnen),
- Zahlung an Google ohne Beleg auf beiden Seiten: Kreditkarte höchstens einen Tag neben der Zahlung im PayPal-Konto
  (``GOOGLE_FENSTER``) – trägt eine der beiden einen Beleg, entscheidet der.

Eine Zahlung, zu der es schon eine Abbuchung als Umbuchung gibt (meist von Finanzguru markiert), bekommt keine zweite.
Hat man selbst festgelegt, ob eine Buchung Umbuchung ist (Dienst ``buchung``, Feld ``umbuchung``), gilt das; das Paar
wird dann nur angezeigt. Ohne Home Assistant testbar.

Verträge (ab 1.28.0): Gegenbuchungen (``spiegel``) gehen nicht in die Erkennung – den Vertrag trägt die Zahlung im
PayPal-Konto, die sich mit ``abbuchung_konto`` merkt, von welchem Konto PayPal abbucht. Das SEPA-Mandat von PayPal ist
ein Sammelmandat (``ist_paypal_abbuchung``, sonst gesamt.sammelmandate_markieren): Es kennzeichnet keinen Vertrag.

Fehlt die Zahlung im PayPal-Konto (ab 1.29.0, ``ausgaben_ohne_zahlung``): Finanzguru führt die Abbuchung als Umbuchung
ins PayPal-Konto, dort steht aber nur die „Automatische Aufladung“ – dann ist die Abbuchung der einzige Beleg des
Einkaufs und zählt als Ausgabe. Raten und „Später bezahlen“ (PayPal selbst als Empfänger) bleiben Umbuchung.
"""

from __future__ import annotations

import datetime as dt
import re
from bisect import bisect_left, bisect_right
from typing import Any

from .google import ist_google
from .hilfen import tage, text_norm
from .kategorien import konto_typ, suchtext

FENSTER = (-3, 5)  # Tage von der Zahlung im PayPal-Konto bis zur Abbuchung (Karten buchen oft einen Tag früher)
GOOGLE_FENSTER = (-1, 1)  # ohne Beleg nur „Google“ auf beiden Seiten: enger, ein Kauf mit Karte sähe gleich aus
# Ab 1.29.0 (ausgaben_ohne_zahlung): Zahlungen im PayPal-Konto, die zu einer Abbuchung ohne Paar gehören könnten
AUSGABE_VORHER = 7  # so viele Tage darf die Abbuchung vor der Zahlung im PayPal-Konto liegen …
AUSGABE_NACHHER = 45  # … und so viele danach („Später bezahlen“ bucht nach 30 Tagen ab)
AUSGABE_AEHNLICH = 0.05  # derselbe Händler mit höchstens 5 % anderem Betrag (Umrechnung aus einer anderen Währung)
AUFLADUNG_TAGE = 3  # „Automatische Aufladung“ im PayPal-Konto zur Abbuchung: höchstens so viele Tage auseinander
# Ab 1.38.0 (fremde_mandate): ab wann ein Mandat von PayPal zu einem anderen PayPal-Konto gehört
FREMD_MIND = 10  # so viele Abbuchungen braucht es mindestens (auch: so viele Paare beim eigenen Mandat)
FREMD_PAARE = 0.05  # höchstens dieser Anteil passt (zufällig) zu Zahlungen im PayPal-Konto des Exports
EIGEN_PAARE = 0.3  # ein Mandat des PayPal-Kontos im Export: mindestens dieser Anteil passt
QUELLEN = ("Kreditkarte", "Girokonto")  # womit PayPal bezahlt
PAYPAL_TEXT = re.compile(r"paypal|\bpp\s?\*|\bpp\.\d")
NICHT_PAYPAL = re.compile(r"zettle|izettle")  # Kartenzahlung an einem Kartenleser von PayPal – kein PayPal-Konto
# Wörter, die keinen Händler kennzeichnen (Zahlungsdienste, Rechtsformen, Buchungsarten, Füllwörter)
LEER = frozenset({
    "paypal", "europe", "sarl", "s.a.r.l", "cie", "sca", "zahlung", "zahlungen", "einkauf", "lastschrift", "gutschrift",
    "abbuchung", "ueberweisung", "kartenzahlung", "sonstige", "sonstiges", "online", "shop", "store", "markt",
    "service", "services", "payment", "payments", "deutschland", "germany", "deutsche", "gmbh", "mbh", "kgaa",
    "visa", "mastercard", "card", "karte", "debit", "kredit", "bank", "transaktion", "referenz", "bestellung",
    "bestellnummer", "rechnung", "kunde", "kundennummer", "danke", "vielen", "fuer", "ihre", "ihren", "einen", "eine",
    "und", "von", "the", "www", "http", "https", "europa", "international", "limited", "ltd", "inc", "llc",
    "aufladung", "automatische", "guthaben",
})
GOOGLE_WOERTER = frozenset({"google", "play", "youtube", "commerce", "ireland", "googleplay"})


def ist_paypal_konto(b: dict[str, Any]) -> bool:
    return konto_typ(str(b.get("konto") or "")) == "PayPal"


def _quelle(b: dict[str, Any]) -> str | None:
    """Kontotyp, wenn PayPal von diesem Konto abbuchen kann (Kreditkarte, Girokonto), sonst None."""
    t = konto_typ(str(b.get("konto") or ""))
    return t if t in QUELLEN else None


def _cent(b: dict[str, Any]) -> int:
    return round(abs(b["betrag"]) * 100)


def _woerter(*texte: Any) -> set[str]:
    """Kennwörter eines Händlers: ab vier Zeichen, ohne Zahlen und allgemeine Wörter."""
    t = text_norm(" ".join(str(x or "") for x in texte))
    return {w for w in re.findall(r"[a-z0-9&]{4,}", t) if w not in LEER and not w.isdigit()}


def _paypal_text(b: dict[str, Any]) -> bool:
    t = suchtext(b)
    return bool(PAYPAL_TEXT.search(t)) and not NICHT_PAYPAL.search(t)


def ist_paypal_abbuchung(b: dict[str, Any]) -> bool:
    """Buchung von PayPal bei Bank oder Karte („PayPal“ im Text, nicht Zettle). Ihr SEPA-Mandat gilt für alle Einkäufe
    mit PayPal (Sammelmandat) – es kennzeichnet keinen Vertrag (ab 1.28.0, ``vertraege._mandat``)."""
    return not ist_paypal_konto(b) and _paypal_text(b)


def spiegel(b: dict[str, Any]) -> bool:
    """Ab 1.28.0: Ist die Buchung nur die andere Seite einer Zahlung mit PayPal? Das sind die Abbuchung bei Bank oder
    Karte zu einer Zahlung im PayPal-Konto (Paar) und Umbuchungen im PayPal-Konto selbst („Automatische Aufladung“
    vom Bankkonto, Auszahlung). Für Verträge zählt nur die Zahlung beim Händler – sonst wurde aus jedem Abo über
    PayPal ein zweiter Vertrag beim Girokonto, mit eigenen „nächsten Zahlungen“.

    Eine Abbuchung von PayPal ohne Zahlung im PayPal-Konto (z. B. Raten für einen Einkauf mit PayPal – im PayPal-Konto
    steht dann nur die Aufladung) ist die einzige Spur der Zahlung und bleibt. Hat man selbst festgelegt, dass die
    Abbuchung keine Umbuchung ist, bleibt sie ebenfalls eine Zahlung."""
    if not b.get("_umbuchung"):
        return False
    return (b.get("_paar") or {}).get("rolle") == "abbuchung" or ist_paypal_konto(b)


def abbuchung_konto(reihe: list[dict[str, Any]]) -> str | None:
    """Ab 1.28.0: Von welchem Konto PayPal die Zahlungen eines Vertrags im PayPal-Konto abbucht – das der neuesten der
    letzten drei Zahlungen mit Abbuchung (Paar, bzw. die Abbuchung selbst, wenn die Zahlung im PayPal-Konto im Export
    fehlt). None, wenn zuletzt nichts abgebucht wurde (z. B. vom PayPal-Guthaben). Für die Prognose des Girokontos und
    „bezahlt über …“ in der Karte."""
    for b in sorted(reihe, key=lambda x: x["datum"])[-3:][::-1]:
        if ist_paypal_konto(b):
            p = b.get("_paar") or {}
            if p.get("rolle") == "zahlung" and p.get("konto"):
                return str(p["konto"])
        elif _paypal_text(b) or (b.get("_paar") or {}).get("rolle") == "abbuchung":
            return str(b["konto"])
    return None


def _haendler_gleich(f: dict[str, Any], p: dict[str, Any]) -> bool:
    """Nennen Abbuchung und Zahlung denselben Händler? Bei Google zählt „Google“ selbst nicht."""
    wf = _woerter(f.get("gegenpartei"), f.get("zweck"))
    wp = _woerter(p.get("gegenpartei"), p.get("_haendler"))
    gemeinsam = wf & wp
    if ist_google(f) or ist_google(p):
        gemeinsam -= GOOGLE_WOERTER
    return bool(gemeinsam)


def _zahlung(b: dict[str, Any]) -> bool:
    """Echte Zahlung im PayPal-Konto (keine Aufladung oder Umbuchung, nicht aufgeteilt)."""
    return (bool(b.get("betrag")) and not b.get("_umbuchung") and not b.get("split") and not b.get("_paar")
            and ist_paypal_konto(b))


def _abbuchung(b: dict[str, Any]) -> bool:
    """Kann diese Buchung die Abbuchung zu einer PayPal-Zahlung sein (Konto, Betrag, nicht aufgeteilt)? Nicht, wenn
    sie zu einem anderen PayPal-Konto gehört (ab 1.38.0, ``fremde_mandate``)."""
    return not b.get("_paypal_fremd") and bool(b.get("betrag")) and not b.get("split") and not b.get("_paar") and _quelle(b) is not None


def _name(b: dict[str, Any]) -> str:
    return str(b.get("_name_eigen") or b.get("_name") or b.get("gegenpartei") or "")[:60]


def verbinden(f: dict[str, Any], p: dict[str, Any], grund: str) -> None:
    """Abbuchung ``f`` und Zahlung ``p`` im PayPal-Konto als dieselbe Zahlung markieren; ``f`` wird Umbuchung, außer
    man hat selbst etwas anderes festgelegt. ``grund``: google, paypal oder haendler."""
    f.pop("_paypal_bleibt", None)  # ab 1.29.0: mit Paar ist klar, wozu die Abbuchung gehört
    if f.get("_umbuchung_eigen"):
        herkunft = "eigen"  # eigene Angabe – das Paar wird nur angezeigt
    elif f.get("_umbuchung") or f.get("_paypal_ausgabe"):
        herkunft = "finanzguru"
        if f.pop("_paypal_ausgabe", None):  # doch eine Zahlung im PayPal-Konto: wieder Umbuchung wie bei Finanzguru
            f["_umbuchung"] = True
            f.pop("_google_vertrag", None)
    else:
        herkunft = "erkannt"
        f["_umbuchung"] = True
        f.pop("_google_vertrag", None)  # die Zahlung im PayPal-Konto trägt den Vertrag
    abstand = tage(p["datum"], f["datum"])
    # beide_zaehlen: man hat selbst festgelegt, dass die Abbuchung mitzählt – dann zählt der Einkauf doppelt
    gemeinsam = {"grund": grund, "herkunft": herkunft, "tage": abstand, "beide_zaehlen": not f.get("_umbuchung")}
    f["_paar"] = {"rolle": "abbuchung", "id": p["uid"], "konto": p["konto"], "datum": p["datum"], "name": _name(p),
                  **gemeinsam}
    p["_paar"] = {"rolle": "zahlung", "id": f["uid"], "konto": f["konto"], "datum": f["datum"], "name": _name(f),
                  **gemeinsam}


def erkennen(buchungen: list[dict[str, Any]]) -> int:
    """Abbuchungen zu Zahlungen im PayPal-Konto finden (PayPal im Text, derselbe Händler) – vor dem Abgleich mit
    Bestellungen und Google-Belegen, damit diese die Abbuchung als Umbuchung derselben Zahlung sehen. Gibt die Zahl
    der neu als Umbuchung erkannten Abbuchungen zurück."""
    je_cent: dict[int, list[dict[str, Any]]] = {}
    for p in buchungen:
        if _zahlung(p):
            je_cent.setdefault(_cent(p), []).append(p)
    if not je_cent:
        return 0
    kanten: list[tuple[tuple[Any, ...], dict[str, Any], dict[str, Any], str]] = []
    for f in buchungen:
        if not _abbuchung(f) or ist_paypal_konto(f):
            continue
        zahlungen = je_cent.get(_cent(f))
        if not zahlungen:
            continue
        paypal = _paypal_text(f)
        karte = _quelle(f) == "Kreditkarte"
        if not paypal and not karte and not f.get("_umbuchung"):
            # Vom Girokonto bucht PayPal meist mit „PayPal“ im Text ab, manchmal steht dort nur „…/. HÄNDLER, Ihr
            # Einkauf bei HÄNDLER“. Hat Finanzguru so eine Abbuchung als Umbuchung markiert, zählt sie mit, wenn
            # derselbe Händler dasteht (ab 1.28.0) – sonst blieb sie ohne Paar und wurde ein zweiter Vertrag.
            continue
        for p in zahlungen:
            if (p["betrag"] > 0) != (f["betrag"] > 0):
                continue
            abstand = tage(p["datum"], f["datum"])
            if not FENSTER[0] <= abstand <= FENSTER[1]:
                continue
            haendler = _haendler_gleich(f, p)
            if not paypal and not haendler:
                continue
            # schon vorhandene Umbuchungen zuerst (die Zahlung ist dann bezahlt), dann der passendste Händler, dann der
            # kleinste Abstand. Vom Girokonto bucht PayPal erst nach der Zahlung ab: Eine Abbuchung vor der Zahlung
            # kommt dort erst danach dran (ab 1.28.0) – sonst nahm sie bei zwei gleichen Zahlungen eine Woche
            # auseinander die spätere, und die frühere blieb ohne Abbuchung.
            vorher = abstand < 0 and _quelle(f) == "Girokonto"
            wert = (not f.get("_umbuchung"), not haendler, vorher, abs(abstand), abstand < 0, f["datum"], f["uid"],
                    p["uid"])
            kanten.append((wert, f, p, "paypal" if paypal else "haendler"))
    kanten.sort(key=lambda k: k[0])
    neu = 0
    for _wert, f, p, grund in kanten:
        if f.get("_paar") or p.get("_paar"):
            continue
        vorher = bool(f.get("_umbuchung"))
        verbinden(f, p, grund)
        neu += int(not vorher and bool(f.get("_umbuchung")))
    return neu


_KENNUNG = re.compile(r"\bpp\.(\d{3,})", re.IGNORECASE)  # „…/PP.1234.PP/…“ im Zweck, je Mandat gleich


def _mandat(b: dict[str, Any]) -> tuple[str, str, str]:
    return str(b.get("konto")), str(b.get("glaeubiger") or ""), str(b.get("mandat") or "")


def fremde_mandate(buchungen: list[dict[str, Any]], namen: dict[str, str] | None = None) -> int:
    """Ab 1.38.0: Abbuchungen erkennen, die zu einem anderen PayPal-Konto gehören als dem im Export – etwa dem des
    Partners, das vom selben Girokonto abbucht. Finanzguru schreibt auch sie dem eigenen PayPal-Konto zu und erfindet
    dort eine „Automatische Aufladung“; in den Aktivitäten von PayPal sucht man sie dann vergeblich.

    Jedes PayPal-Konto hat bei der Bank sein eigenes SEPA-Mandat. Fremd ist ein Mandat, wenn von mindestens
    ``FREMD_MIND`` Abbuchungen (seit der ersten Zahlung im PayPal-Konto des Exports) höchstens ``FREMD_PAARE`` zu einer
    Zahlung dort passen – aber nur, wenn es daneben ein eigenes gibt (``FREMD_MIND`` Paare, ``EIGEN_PAARE``). Sonst
    fehlen vielleicht nur die Zahlungen im Export. Abbuchungen ohne Mandat zählen über die Kennung „PP.1234“ im Zweck
    dazu, wenn sie beim selben Konto nur bei fremden Mandaten vorkommt.

    Läuft vor ``erkennen`` und setzt ``_paypal_fremd`` {mandat, name}; ``namen``: eigene Namen je Mandat (Dienst
    ``paypal_konto``). Probiert die Paare an Kopien aus, die Buchungen selbst bleiben sonst unverändert."""
    probe = [dict(b) for b in buchungen if ist_paypal_konto(b) or _quelle(b) is not None]
    ab = min((b["datum"] for b in probe if _zahlung(b)), default=None)
    if ab is None:
        return 0
    erkennen(probe)
    je: dict[tuple[str, str, str], list[int]] = {}
    for b in probe:
        if b.get("mandat") and (b.get("betrag") or 0) < 0 and b["datum"] >= ab and _paypal_lastschrift(b):
            z = je.setdefault(_mandat(b), [0, 0])
            z[0] += 1
            z[1] += int(bool(b.get("_paar")))
    if not any(p >= FREMD_MIND and p >= EIGEN_PAARE * n for n, p in je.values()):
        return 0
    fremd = {m for m, (n, p) in je.items() if n >= FREMD_MIND and p <= FREMD_PAARE * n}
    if not fremd:
        return 0
    kennungen: dict[tuple[str, str], set[tuple[str, str, str]]] = {}
    for b in probe:
        if b.get("mandat") and _paypal_lastschrift(b):
            for k in _KENNUNG.findall(str(b.get("zweck") or "")):
                kennungen.setdefault((str(b["konto"]), k), set()).add(_mandat(b))
    anzahl = 0
    for b in buchungen:
        if (b.get("betrag") or 0) >= 0 or not _paypal_lastschrift(b):
            continue
        m: tuple[str, str, str] | None = _mandat(b)
        if not b.get("mandat"):
            treffer = {x for k in _KENNUNG.findall(str(b.get("zweck") or ""))
                       for x in kennungen.get((str(b["konto"]), k), ())}
            m = min(treffer) if treffer and treffer <= fremd else None
        if m in fremd:
            b["_paypal_fremd"] = {"mandat": m[2], "name": str((namen or {}).get(m[2]) or "")}
            anzahl += 1
    return anzahl


_EINKAUF_BEI = re.compile(r"ihr einkauf bei\s+(.+?)\s*(?:,|$)", re.IGNORECASE)


def _haendler_name(b: dict[str, Any]) -> str:
    """Für wen PayPal das Geld abgebucht hat: der Händler der Zahlung im PayPal-Konto, sonst „Ihr Einkauf bei …“ aus dem
    Verwendungszweck, sonst die Gegenpartei des Exports (wenn sie nicht nur PayPal selbst ist)."""
    p = b.get("_paar") or {}
    if p.get("rolle") == "abbuchung" and p.get("name"):
        return str(p["name"])[:60]
    if m := _EINKAUF_BEI.search(str(b.get("zweck") or "")):
        return m.group(1).strip()[:60]
    g = str(b.get("gegenpartei") or "")
    return g[:60] if _woerter(g) else ""


_EINKAUF = re.compile(r"\bihr einkauf bei\b", re.IGNORECASE)  # so schreibt PayPal den Zweck seiner Lastschriften


def _paypal_lastschrift(b: dict[str, Any]) -> bool:
    """Abbuchung von PayPal bei Bank oder Karte: „PayPal“ im Text, das Sammelmandat von PayPal
    (gesamt.sammelmandate_markieren) oder PayPals Zweck „…, Ihr Einkauf bei …“."""
    return (not ist_paypal_konto(b) and _quelle(b) is not None
            and (_paypal_text(b) or bool(b.get("_sammelmandat")) or bool(_EINKAUF.search(str(b.get("zweck") or "")))))


def _tag(datum: str) -> int:
    return dt.date.fromisoformat(str(datum)[:10]).toordinal()


def ausgaben_ohne_zahlung(buchungen: list[dict[str, Any]]) -> int:
    """Ab 1.29.0: Abbuchungen von PayPal bei Bank oder Karte, die Finanzguru als Umbuchung führt (das Geld geht ins
    eigene PayPal-Konto), zu denen im PayPal-Konto aber keine Zahlung an den Händler steht – oft fehlt sie im Export,
    nur die „Automatische Aufladung“ ist da. Dann ist die Abbuchung der einzige Beleg des Einkaufs und zählt als
    Ausgabe: ``_umbuchung`` False, ``_paypal_ausgabe`` (fuer, aufladung, konto – die Aufladung mit demselben Betrag,
    falls es sie gibt). Läuft nach ``erkennen`` und vor Bestellungen und Google-Belegen, damit diese die Abbuchung als
    echte Zahlung sehen; findet ``google_paare`` später doch eine Zahlung, wird sie in ``verbinden`` wieder Umbuchung.

    Umbuchung bleiben (``_paypal_bleibt`` mit ``grund``):
    - ``paypal``: Die Abbuchung nennt keinen Händler oder PayPal selbst („Ihr Einkauf bei PayPal (Europe) …“, leer) –
      so sehen Raten, „Später bezahlen“ und Geld an Personen aus. Den Einkauf trägt die Zahlung im PayPal-Konto;
      zählten die Raten mit, wäre er doppelt.
    - ``zahlung``: Im PayPal-Konto steht eine Zahlung ohne eigene Abbuchung (kein Paar) mit genau diesem Betrag – oder
      beim selben Händler mit höchstens ``AUSGABE_AEHNLICH`` anderem Betrag (Währung) –, ``AUSGABE_NACHHER`` Tage vor
      bis ``AUSGABE_VORHER`` Tage nach der Abbuchung: vermutlich derselbe Einkauf (mit id, datum, name, betrag, konto).
    Ab 1.39.0 zählen Abbuchungen für ein anderes PayPal-Konto (``fremde_mandate``) immer, auch ohne Händler.
    Eine eigene Angabe (Umbuchung ja oder nein) geht immer vor. Rückgabe: Zahl der Abbuchungen, die jetzt zählen."""
    frei = sorted(((_tag(p["datum"]), p) for p in buchungen
                   if ist_paypal_konto(p) and (p.get("betrag") or 0) < 0 and not p.get("split") and not p.get("_paar")),
                  key=lambda x: (x[0], x[1]["uid"]))
    frei_tage = [t for t, _ in frei]
    aufladungen: dict[int, list[tuple[int, dict[str, Any]]]] = {}
    for a in buchungen:
        if ist_paypal_konto(a) and (a.get("betrag") or 0) > 0 and a.get("_umbuchung") and not a.get("split"):
            aufladungen.setdefault(_cent(a), []).append((_tag(a["datum"]), a))
    n = 0
    for f in buchungen:
        if (not f.get("_umbuchung") or f.get("_umbuchung_eigen") or f.get("_paar") or f.get("split")
                or (f.get("betrag") or 0) >= 0 or not _paypal_lastschrift(f)):
            continue
        fuer = _haendler_name(f)
        woerter = set() if PAYPAL_TEXT.search(text_norm(fuer)) else _woerter(fuer)
        if not woerter and f.get("_paypal_fremd"):
            # ab 1.39.0: Geld an Personen, Raten o. Ä. über ein anderes PayPal-Konto – dessen Zahlungen stehen in keinem
            # Export, die Abbuchung ist also die einzige Spur und zählt als Ausgabe
            fuer = "" if PAYPAL_TEXT.search(text_norm(fuer)) else fuer
        elif not woerter:
            f["_paypal_bleibt"] = {"grund": "paypal"}
            continue
        t, c = _tag(f["datum"]), _cent(f)
        von, bis = bisect_left(frei_tage, t - AUSGABE_NACHHER), bisect_right(frei_tage, t + AUSGABE_VORHER)
        passend = [(_cent(p) != c, abs(tp - t), p["uid"], p) for tp, p in frei[von:bis]
                   if _cent(p) == c or (abs(_cent(p) - c) <= AUSGABE_AEHNLICH * _cent(p) and woerter
                                        & _woerter(p.get("gegenpartei"), p.get("zweck"), p.get("_haendler")))]
        if passend and not f.get("_paypal_fremd"):  # ein anderes PayPal-Konto: dort steht der Einkauf nicht
            p = min(passend, key=lambda x: x[:3])[3]
            f["_paypal_bleibt"] = {"grund": "zahlung", "id": p["uid"], "datum": p["datum"], "name": _name(p),
                                   "betrag": p["betrag"], "konto": p["konto"]}
            continue
        auf = min(((abs(ta - t), a["uid"], a) for ta, a in aufladungen.get(c, []) if abs(ta - t) <= AUFLADUNG_TAGE),
                  key=lambda x: x[:2], default=None)
        f["_umbuchung"] = False
        f["_paypal_ausgabe"] = {"fuer": fuer[:60], "aufladung": auf[2]["datum"] if auf else None,
                                "konto": auf[2]["konto"] if auf and not f.get("_paypal_fremd") else None}
        n += 1
    return n


def empfaenger_setzen(buchungen: list[dict[str, Any]]) -> int:
    """Ab 1.27.0: Wer das Geld einer Abbuchung wirklich bekommt. Bucht PayPal bei Bank oder Karte ab („PayPal“ im
    Text, verbunden mit einer Zahlung im PayPal-Konto, ab 1.29.0 auch über das Sammelmandat von PayPal oder als
    Abbuchung aus ``ausgaben_ohne_zahlung``), geht das Geld an das PayPal-Konto – der Händler, den der
    Export oft als Gegenpartei nennt, bekommt es von dort. Setzt ``_empfaenger`` („PayPal (<PayPal-Konto>)“, bei
    mehreren PayPal-Konten ohne Paar nur „PayPal“) und ``_paypal_fuer`` (der Händler). Die Zahlung im PayPal-Konto
    behält ihre Gegenpartei als Empfänger. Rückgabe: Zahl der Abbuchungen mit Empfänger PayPal."""
    konten = sorted({str(b.get("konto")) for b in buchungen if ist_paypal_konto(b) and b.get("konto")})
    n = 0
    for b in buchungen:
        if ist_paypal_konto(b) or _quelle(b) is None or not b.get("betrag") or b["betrag"] >= 0:
            continue
        p = b.get("_paar") or {}
        gepaart = p.get("rolle") == "abbuchung"
        # ab 1.29.0 auch ohne „PayPal“ im Text: Sammelmandat von PayPal bzw. Abbuchung ohne Zahlung im PayPal-Konto
        if not gepaart and not (_paypal_text(b) or b.get("_sammelmandat") or b.get("_paypal_ausgabe")
                                or b.get("_paypal_bleibt")):
            continue
        aufladung = (b.get("_paypal_ausgabe") or {}).get("konto")  # das PayPal-Konto mit der Aufladung dazu
        konto = str(p.get("konto") or "") if gepaart else (aufladung or (konten[0] if len(konten) == 1 else ""))
        if fremd := b.get("_paypal_fremd"):  # ab 1.38.0: das Mandat gehört zu einem anderen PayPal-Konto
            konto = fremd["name"] or "anderes PayPal-Konto"
        b["_empfaenger"] = f"PayPal ({konto})" if konto else "PayPal"
        # ab 1.29.0 nicht „für PayPal (Europe) …“ – bei Raten und „Später bezahlen“ nennt PayPal sich selbst
        if (fuer := _haendler_name(b)) and not PAYPAL_TEXT.search(text_norm(fuer)):
            b["_paypal_fuer"] = fuer
        n += 1
    return n


def haendler_angleichen(buchungen: list[dict[str, Any]]) -> int:
    """Ab 1.28.0: Lastschriften von PayPal bei Bank oder Karte ohne Zahlung im PayPal-Konto (keine Gegenbuchung, keine
    Umbuchung – die Zahlung im PayPal-Konto fehlt im Export) bekommen für die Vertragserkennung den Händler der
    Zahlungen im PayPal-Konto (``_vertrag_haendler``): wenn sie ihn nennen (Wörter ab vier Zeichen, auch „Ihr Einkauf
    bei …“) und dort genau derselbe Betrag vorkommt. Der Export schreibt den Händler auf beiden Seiten oft verschieden
    („Musterwolke“ bzw. „Musterwolke Inc, Cloud-Abo“) – sonst fehlte dem Vertrag diese Zahlung. Rückgabe: Zahl der
    angeglichenen Lastschriften."""
    je_wort: dict[str, set[str]] = {}
    betraege: dict[str, set[int]] = {}
    for p in buchungen:
        if not ist_paypal_konto(p) or p.get("_umbuchung") or not p.get("betrag") or not p.get("_haendler"):
            continue
        h = str(p["_haendler"])
        betraege.setdefault(h, set()).add(_cent(p) if p["betrag"] > 0 else -_cent(p))
        for w in _woerter(p.get("gegenpartei"), h):
            je_wort.setdefault(w, set()).add(h)
    n = 0
    for b in buchungen:
        if (ist_paypal_konto(b) or b.get("_umbuchung") or not b.get("betrag") or b.get("_paar")
                or not (b.get("_sammelmandat") or _paypal_text(b))):
            continue
        cent = _cent(b) if b["betrag"] > 0 else -_cent(b)
        passend = sorted({h for w in _woerter(b.get("gegenpartei"), b.get("_paypal_fuer")) for h in je_wort.get(w, ())
                          if cent in betraege[h]})
        if len(passend) == 1 and passend[0] != b.get("_haendler"):
            b["_vertrag_haendler"] = passend[0]
            n += 1
    return n


def _per_paypal(g: dict[str, Any]) -> bool:
    """Wurde laut Google-Beleg mit PayPal bezahlt?"""
    return g.get("quelle") == "paypal" or "paypal" in text_norm(g.get("zahlung"))


def google_paare(buchungen: list[dict[str, Any]]) -> int:
    """Nach dem Abgleich der Google-Belege: Abbuchungen, die laut Beleg zu einer Zahlung im PayPal-Konto gehören.

    a) google.zuordnen hat die Abbuchung als Gegenbuchung („paar“) der Zahlung im PayPal-Konto erkannt, sie aber
       wie eine echte Zahlung gezählt, weil Finanzguru sie nicht als Umbuchung markiert hat (z. B. Karte mit dem Namen
       der App und Zweck „Google“, ohne „PayPal“).
    b) Die Abbuchung bekam den Beleg selbst, obwohl laut Beleg mit PayPal bezahlt wurde (Karte bucht am Tag des
       Belegs, PayPal einen Tag später): Der Beleg geht an die Zahlung im PayPal-Konto.
    c) Keine der beiden hat einen Beleg: Kreditkarte und PayPal-Konto zahlen an Google, gleicher Betrag, höchstens
       einen Tag auseinander (läuft auch ganz ohne Belege aus dem Postfach).
    Gibt die Zahl der neu als Umbuchung erkannten Abbuchungen zurück."""
    nach_beleg: dict[str, list[dict[str, Any]]] = {}
    je_cent: dict[int, list[dict[str, Any]]] = {}
    for b in buchungen:
        g = b.get("_google")
        if g and g.get("beleg"):
            nach_beleg.setdefault(str(g["beleg"]), []).append(b)
        if _zahlung(b):
            je_cent.setdefault(_cent(b), []).append(b)
    neu = 0
    # a) Gegenbuchung laut Beleg
    for f in buchungen:
        g = f.get("_google")
        if not g or g.get("zuordnung") != "paar" or not _abbuchung(f) or ist_paypal_konto(f):
            continue
        p = next((x for x in nach_beleg.get(str(g.get("beleg")), []) if x is not f and _zahlung(x)
                  and (x.get("_google") or {}).get("zuordnung") in ("betrag", "serie")), None)
        if p is None:
            continue
        vorher = bool(f.get("_umbuchung"))
        verbinden(f, p, "google")
        neu += int(not vorher and bool(f.get("_umbuchung")))
    # b) Beleg einer PayPal-Zahlung an der Abbuchung, die Zahlung im PayPal-Konto ohne Beleg
    for f in buchungen:
        g = f.get("_google")
        if (not g or g.get("zuordnung") not in ("betrag", "serie") or not _per_paypal(g) or not _abbuchung(f)
                or ist_paypal_konto(f) or f.get("_umbuchung")):
            continue
        kandidaten = []
        for p in je_cent.get(_cent(f), []):
            if p.get("_google") or p.get("_paar") or (p["betrag"] > 0) != (f["betrag"] > 0):
                continue
            abstand = tage(p["datum"], f["datum"])
            if FENSTER[0] <= abstand <= FENSTER[1] and (p.get("_google_kandidat") or _beleg_passt(g, p)):
                kandidaten.append((abs(abstand), abstand < 0, p["datum"], p["uid"], p))
        if not kandidaten:
            continue
        p = min(kandidaten, key=lambda k: k[:4])[4]
        p["_google"] = dict(g)
        p["_google_kandidat"] = True
        if f.get("_google_vertrag"):
            p["_google_vertrag"] = f["_google_vertrag"]
        f["_google"] = {**g, "zuordnung": "paar"}
        vorher = bool(f.get("_umbuchung"))
        verbinden(f, p, "google")
        neu += int(not vorher and bool(f.get("_umbuchung")))
    # c) Zahlung an Google ohne Beleg auf beiden Seiten (Beleg fehlt im Postfach oder ist noch nicht geholt): Karte
    #    höchstens einen Tag neben der Zahlung im PayPal-Konto; vorhandene Umbuchungen zuerst
    offen = [f for f in buchungen if not f.get("_google") and _abbuchung(f) and _quelle(f) == "Kreditkarte"
             and ist_google(f)]
    offen.sort(key=lambda f: (not f.get("_umbuchung"), f["datum"], f["uid"]))
    for f in offen:
        kandidaten = []
        for p in je_cent.get(_cent(f), []):
            if p.get("_google") or p.get("_paar") or (p["betrag"] > 0) != (f["betrag"] > 0) or not ist_google(p):
                continue
            abstand = tage(p["datum"], f["datum"])
            if GOOGLE_FENSTER[0] <= abstand <= GOOGLE_FENSTER[1]:
                kandidaten.append((abs(abstand), abstand < 0, p["datum"], p["uid"], p))
        if kandidaten:
            vorher = bool(f.get("_umbuchung"))
            verbinden(f, min(kandidaten, key=lambda k: k[:4])[4], "google_ohne_beleg")
            neu += int(not vorher and bool(f.get("_umbuchung")))
    return neu


def uebersicht(buchungen: list[dict[str, Any]]) -> dict[str, Any]:
    """Für den Tab „Prüfungen“: wie viele Abbuchungen zu Zahlungen im PayPal-Konto gehören – von Finanzguru markiert,
    hier erkannt (mit Summe und Kennungen für „Zeigen“) oder laut eigener Angabe. Ab 1.29.0 dazu die Abbuchungen ohne
    Zahlung im PayPal-Konto (``ausgaben_ohne_zahlung``): ``ausgabe`` (zählen jetzt) und ``bleibt`` (bleiben Umbuchung,
    je Grund in ``bleibt_gruende``), mit Summen und Kennungen."""
    aus: dict[str, Any] = {"finanzguru": 0, "erkannt": 0, "eigen": 0, "summe_erkannt": 0.0, "erkannt_ids": [],
                           "ausgabe": 0, "summe_ausgabe": 0.0, "ausgabe_ids": [],
                           "bleibt": 0, "summe_bleibt": 0.0, "bleibt_ids": [], "bleibt_gruende": {}}
    for b in sorted(buchungen, key=lambda x: (x["datum"], x["uid"])):
        if b.get("_paypal_fremd"):
            pass  # ab 1.39.0 nur in „fremd“: Dort fehlt keine Zahlung im eigenen PayPal-Konto
        elif b.get("_paypal_ausgabe"):
            aus["ausgabe"] += 1
            aus["summe_ausgabe"] += abs(b["betrag"])
            aus["ausgabe_ids"].append(b["uid"])
        elif (bleibt := b.get("_paypal_bleibt")) and b.get("_umbuchung"):
            aus["bleibt"] += 1
            aus["summe_bleibt"] += abs(b["betrag"])
            aus["bleibt_ids"].append(b["uid"])
            aus["bleibt_gruende"][bleibt["grund"]] = aus["bleibt_gruende"].get(bleibt["grund"], 0) + 1
        p = b.get("_paar")
        if not p or p.get("rolle") != "abbuchung":
            continue
        aus[p["herkunft"]] = aus.get(p["herkunft"], 0) + 1
        if p["herkunft"] == "erkannt":
            aus["summe_erkannt"] += abs(b["betrag"])
            aus["erkannt_ids"].append(b["uid"])
    for k in ("erkannt", "ausgabe", "bleibt"):
        aus[f"summe_{k}"] = round(aus[f"summe_{k}"], 2)
        aus[f"{k}_ids"] = aus[f"{k}_ids"][-500:]
    aus["fremd"] = _fremd_uebersicht(buchungen)
    return aus


def _fremd_uebersicht(buchungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ab 1.38.0: je Mandat eines anderen PayPal-Kontos Konto, Name, Anzahl, Summe, Zeitraum, häufigste Händler."""
    je: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for b in buchungen:
        if (f := b.get("_paypal_fremd")) and not b.get("_bon_teil"):
            je.setdefault((str(b["konto"]), f["mandat"]), []).append(b)
    aus = []
    for (konto, mandat), reihe in je.items():
        reihe.sort(key=lambda b: (b["datum"], b["uid"]))
        haendler: dict[str, int] = {}
        for b in reihe:
            if n := b.get("_paypal_fuer"):
                haendler[n] = haendler.get(n, 0) + 1
        offen = [b for b in reihe if b.get("_umbuchung")]
        aus.append({"mandat": mandat, "konto": konto, "name": reihe[0]["_paypal_fremd"]["name"], "anzahl": len(reihe),
                    "summe": round(sum(abs(b["betrag"]) for b in reihe), 2), "von": reihe[0]["datum"],
                    "bis": reihe[-1]["datum"], "haendler": sorted(haendler, key=lambda n: (-haendler[n], n))[:4],
                    "umbuchung": len(offen), "summe_umbuchung": round(sum(abs(b["betrag"]) for b in offen), 2),
                    "ids": [b["uid"] for b in reihe][-500:]})
    return sorted(aus, key=lambda x: (x["bis"], x["mandat"]), reverse=True)


def namen_setzen(namen: dict[str, str] | None, mandat: str, name: str | None) -> dict[str, str]:
    """Eigenen Namen für das PayPal-Konto eines Mandats merken; leer entfernt ihn."""
    aus = {k: v for k, v in (namen or {}).items() if k != mandat}
    if name := " ".join(str(name or "").split())[:40]:
        aus[mandat] = name
    return aus


def _beleg_passt(g: dict[str, Any], p: dict[str, Any]) -> bool:
    """Nennt die Zahlung im PayPal-Konto die App oder den Entwickler aus dem Beleg (ohne „Google“ im Text)?"""
    namen = _woerter(g.get("app"), g.get("entwickler"), g.get("artikel")) - GOOGLE_WOERTER
    return bool(namen & _woerter(p.get("gegenpartei"), p.get("zweck")))
