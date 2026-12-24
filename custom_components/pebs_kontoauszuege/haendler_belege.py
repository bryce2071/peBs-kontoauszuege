"""Belege von Händlern aus dem Postfach (ab 1.41.0): was hinter einer Zahlung an GitHub steckt.

Kontoauszug und PayPal-Mail nennen bei GitHub nur den Händler. Wofür bezahlt wurde (Sponsoring eines Projekts, Abo),
steht allein in der Mail „Payment Receipt“ von GitHub. ``lesen`` macht daraus einen Beleg, ``anwenden`` ordnet ihn zu:
GitHub rechnet in Dollar ab, deshalb über Händler, Tag und einen passenden Kurs statt über den genauen Betrag. Fehlt
die Mail eines Monats, gilt der Posten der Belege davor und danach, wenn beide gleich sind (zuordnung „serie“).

Nur Anzeige und Suche. Die Mails kommen mit denen von PayPal (koordinator._paypal_lauf). Ohne Home Assistant testbar.
"""

from __future__ import annotations

import re
from typing import Any

from .hilfen import tage, text_norm

ART = "haendler"
SUCHE = "from:noreply@github.com subject:receipt"
ABSENDER = ["noreply@github.com"]
FENSTER = (-1, 6)  # Tage vom Beleg bis zur Buchung
KURS = (0.6, 1.3)  # so viel Euro je Dollar sind möglich (mit Gebühren und Steuer)
SERIE_TAGE = 70  # so weit dürfen die Belege davor und danach weg sein

_SUMME = re.compile(r"^(?:sub)?total\b|\bamount\s*:|^(?:tax|vat|gst|sales tax|discount|credit)\b", re.I)


def _posten(zeile: str, sponsoring: bool) -> str:
    z = re.sub(r"\$\s*(\d[\d.,]*)", r"\1 $", zeile)
    z = re.sub(r"(\d) \$ USD\b", r"\1 $", z)
    z = re.sub(r"\s*(?:/|\ba|\bper)\s*month\b", " im Monat", z, flags=re.I)
    z = re.sub(r"\s*(?:/|\ba|\bper)\s*year\b", " im Jahr", z, flags=re.I)
    z = " ".join(re.sub(r"\s+-\s+", " – ", z).split())
    return f"Sponsoring {z}" if sponsoring else z


def lesen(mail: dict[str, Any]) -> dict[str, Any] | None:
    """Mail „Payment Receipt“ von GitHub (uid, datum, von, text) → Beleg oder None."""
    if "github" not in str(mail.get("von") or "").lower():
        return None
    zeilen = [" ".join(z.split()) for z in str(mail.get("text") or "").splitlines()]
    zeilen = [z for z in zeilen if z]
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


def anwenden(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]]) -> None:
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
    je_uid = {b["uid"]: b for b in ziel}
    for b in buchungen:
        p = b.get("_paar") or {}
        if p.get("rolle") == "abbuchung" and (h := (je_uid.get(p.get("id")) or {}).get("_haendler_beleg")):
            b["_haendler_beleg"] = {**h, "zuordnung": "serie" if h["zuordnung"] == "serie" else "paar"}
