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
- derselbe Google-Beleg an beiden Buchungen (``google_paare``, nach dem Abgleich der Belege in google.zuordnen),
- Zahlung an Google ohne Beleg auf beiden Seiten: Kreditkarte höchstens einen Tag neben der Zahlung im PayPal-Konto
  (``GOOGLE_FENSTER``) – trägt eine der beiden einen Beleg, entscheidet der.

Eine Zahlung, zu der es schon eine Abbuchung als Umbuchung gibt (meist von Finanzguru markiert), bekommt keine zweite.
Hat man selbst festgelegt, ob eine Buchung Umbuchung ist (Dienst ``buchung``, Feld ``umbuchung``), gilt das; das Paar
wird dann nur angezeigt. Ohne Home Assistant testbar.
"""

from __future__ import annotations

import re
from typing import Any

from .google import ist_google
from .hilfen import tage, text_norm
from .kategorien import konto_typ, suchtext

FENSTER = (-3, 5)  # Tage von der Zahlung im PayPal-Konto bis zur Abbuchung (Karten buchen oft einen Tag früher)
GOOGLE_FENSTER = (-1, 1)  # ohne Beleg nur „Google“ auf beiden Seiten: enger, ein Kauf mit Karte sähe gleich aus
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
    """Kann diese Buchung die Abbuchung zu einer PayPal-Zahlung sein (Konto, Betrag, nicht aufgeteilt)?"""
    return bool(b.get("betrag")) and not b.get("split") and not b.get("_paar") and _quelle(b) is not None


def _name(b: dict[str, Any]) -> str:
    return str(b.get("_name_eigen") or b.get("_name") or b.get("gegenpartei") or "")[:60]


def verbinden(f: dict[str, Any], p: dict[str, Any], grund: str) -> None:
    """Abbuchung ``f`` und Zahlung ``p`` im PayPal-Konto als dieselbe Zahlung markieren; ``f`` wird Umbuchung, außer
    man hat selbst etwas anderes festgelegt. ``grund``: google, paypal oder haendler."""
    if f.get("_umbuchung_eigen"):
        herkunft = "eigen"  # eigene Angabe – das Paar wird nur angezeigt
    elif f.get("_umbuchung"):
        herkunft = "finanzguru"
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
        if not paypal and not karte:
            continue  # vom Girokonto bucht PayPal immer mit „PayPal“ im Text ab
        for p in zahlungen:
            if (p["betrag"] > 0) != (f["betrag"] > 0):
                continue
            abstand = tage(p["datum"], f["datum"])
            if not FENSTER[0] <= abstand <= FENSTER[1]:
                continue
            haendler = _haendler_gleich(f, p)
            if not paypal and not haendler:
                continue
            # schon vorhandene Umbuchungen zuerst (die Zahlung ist dann bezahlt), dann der passendste Händler und der
            # kleinste Abstand
            wert = (not f.get("_umbuchung"), not haendler, abs(abstand), abstand < 0, f["datum"], f["uid"], p["uid"])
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


def empfaenger_setzen(buchungen: list[dict[str, Any]]) -> int:
    """Ab 1.27.0: Wer das Geld einer Abbuchung wirklich bekommt. Bucht PayPal bei Bank oder Karte ab („PayPal“ im
    Text oder verbunden mit einer Zahlung im PayPal-Konto), geht das Geld an das PayPal-Konto – der Händler, den der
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
        if not gepaart and not _paypal_text(b):
            continue
        konto = str(p.get("konto") or "") if gepaart else (konten[0] if len(konten) == 1 else "")
        b["_empfaenger"] = f"PayPal ({konto})" if konto else "PayPal"
        if fuer := _haendler_name(b):
            b["_paypal_fuer"] = fuer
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
    hier erkannt (mit Summe und Kennungen für „Zeigen“) oder laut eigener Angabe."""
    aus: dict[str, Any] = {"finanzguru": 0, "erkannt": 0, "eigen": 0, "summe_erkannt": 0.0, "erkannt_ids": []}
    for b in buchungen:
        p = b.get("_paar")
        if not p or p.get("rolle") != "abbuchung":
            continue
        aus[p["herkunft"]] = aus.get(p["herkunft"], 0) + 1
        if p["herkunft"] == "erkannt":
            aus["summe_erkannt"] += abs(b["betrag"])
            aus["erkannt_ids"].append(b["uid"])
    aus["summe_erkannt"] = round(aus["summe_erkannt"], 2)
    aus["erkannt_ids"] = aus["erkannt_ids"][-500:]
    return aus


def _beleg_passt(g: dict[str, Any], p: dict[str, Any]) -> bool:
    """Nennt die Zahlung im PayPal-Konto die App oder den Entwickler aus dem Beleg (ohne „Google“ im Text)?"""
    namen = _woerter(g.get("app"), g.get("entwickler"), g.get("artikel")) - GOOGLE_WOERTER
    return bool(namen & _woerter(p.get("gegenpartei"), p.get("zweck")))
