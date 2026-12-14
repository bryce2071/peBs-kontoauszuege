"""Google-Belege aus dem Postfach: was hinter „Google Play Store“, „Google“ oder „YouTube“ im Kontoauszug steckt.

Bank, Kreditkarte und PayPal nennen bei Google nur den Händler. Was gekauft wurde, steht nur in den Mails:

- Google Play schickt zu jeder Zahlung „Beleg für deine Google Play-Bestellung vom …“ mit Bestellnummer, Artikel,
  App, Entwickler, Preis, Abo-Zeitraum und Zahlungsmethode – auch für Verlängerungen, das Ende eines Probeabos,
  Abo-Änderungen und Käufe von Familienmitgliedern. Probeabos (0,00 €), eingelöste Play Points und Käufe nur mit
  Play-Guthaben bezahlen nichts von einem Konto und zählen nicht.
- PayPal schickt „Beleg für Ihre Zahlung an Google …“ mit Transaktionscode und – je nach Jahr – der Beschreibung.
  Das deckt auch Abos ab, die Google direkt abrechnet und für die es keinen Play-Beleg gibt (z. B. YouTube). Fehlt
  die Beschreibung, übernimmt die Serie sie: gleicher Händler, gleicher Tag im Monat, ähnlicher Betrag.

Play- und PayPal-Beleg derselben Zahlung werden eins (Play kennt den Artikel, PayPal den Transaktionscode). Dann wird
jeder Beleg einer Buchung zugeordnet: gleicher Betrag auf den Cent, Buchung bis 2 Tage vor bis 6 Tage nach dem Beleg,
bei mehreren Möglichkeiten die zeitlich nächste und die mit passender Zahlungsart. Umbuchungen derselben Zahlung
(PayPal: Abbuchung bei der Bank) bekommen die Zuordnung der echten Zahlung.

Die Mails kommen über den peBs Assistenten (``pebs_assistent.postfach_lesen``, Text wie ein einfacher Leser). Hier
wird nur gelesen und zugeordnet – ohne Home Assistant testbar.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from .hilfen import kurz_id, plus_tage, tage, text_norm

# Erhöhen, wenn sich das Lesen so ändert, dass gespeicherte Belege falsch wären – dann wird alles neu gelesen
LESER_VERSION = 3

# Gmail-Suche je Quelle (für andere Postfächer: nur nach Absender) – nur Belege, keine Werbung oder Hinweise
SUCHEN: dict[str, dict[str, Any]] = {
    "play": {"suche": "from:googleplay-noreply@google.com (subject:Beleg OR subject:Receipt OR subject:aktualisiert "
                      "OR subject:updated)",
             "absender": ["googleplay-noreply@google.com"]},
    "paypal": {"suche": "from:(service@paypal.de OR service@paypal.com OR service@intl.paypal.com) (google OR youtube)",
               "absender": ["paypal.de", "paypal.com"]},
}

FENSTER = (-2, 6)  # Buchung bis 2 Tage vor bzw. 6 Tage nach dem Beleg (Karten buchen später, Zeitzonen)
FENSTER_PAAR = 6  # Umbuchung (Abbuchung bei der Bank) bis 6 Tage neben der echten Zahlung
ZUSAMMEN_STUNDEN = 26  # Play- und PayPal-Beleg derselben Zahlung liegen so nah beieinander

# Buchungen, die zu Google gehören können (Gegenpartei oder Verwendungszweck)
GOOGLE_TEXT = re.compile(r"\bgoogle\b|\byoutube\b|google ?play|play ?store|\bandroid\b")

# Wörter, die über ein Abo nichts sagen („1 month subscription“, „Premium für 1 Jahr“) – dann zählt der App-Name
_GENERISCH = re.compile(
    r"^(?:\d+|month|months|monthly|year|years|yearly|annual|week|weekly|day|days|jahr|jahre|jahres|jaehrlich|jaehrliche"
    r"|monat|monate|monats|monatlich|monatliche|woche|wochen|woechentlich|tag|tage|abo|abonnement|subscription|plan"
    r"|premium|pro|plus|vip|gold|unlimited|unbegrenzt|unlock|lifetime|full|version|vollversion|upgrade|mitgliedschaft"
    r"|membership|member|access|zugang|paket|package|pack|bundle|key|license|lizenz|fuer|for|the|der|die|das|mit|with"
    r"|free|trial|kostenlos|testzeitraum|probe|und|and|of|im|in|ein|eine|einem|1x|x|ad|ads|\d+[a-z]{1,2})$")

_MONATE = {
    "jan": 1, "januar": 1, "january": 1, "feb": 2, "februar": 2, "february": 2, "mär": 3, "maerz": 3, "märz": 3,
    "mrz": 3, "mar": 3, "march": 3, "apr": 4, "april": 4, "mai": 5, "may": 5, "jun": 6, "juni": 6, "june": 6,
    "jul": 7, "juli": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "okt": 10,
    "oktober": 10, "oct": 10, "october": 10, "nov": 11, "november": 11, "dez": 12, "dezember": 12, "dec": 12,
    "december": 12,
}

_BETRAG = r"\d{1,3}(?:[., ]\d{3})*(?:[.,]\d{1,2})?"
_PREIS = re.compile(rf"€\s*(?P<v>{_BETRAG})|(?P<n>{_BETRAG})\s*€")
_ZYKLUS = re.compile(
    r"\s*/\s*(?:(?P<zahl>\d+)\s*)?(?P<einheit>Monate?|Jahre?|Wochen?|Tage?|Quartal|months?|years?|weeks?|days?)\b",
    re.I)
# Bestellnummer: GPA./SOP./GPM. 4-4-4-5 (ab 2015, Verlängerungen mit „..N“), ältere Belege (bis 2015) GPM.<16 Ziffern>
# oder die Nummer von Google Wallet (<20 Ziffern>.<16 Ziffern>, Stornierungen nur <16 Ziffern>)
_NR = re.compile(r"(?:Bestellnummer|Order number)\s*:?\s*([A-Z]{2,5}\.\d{4}-\d{4}-\d{4}-\d{4,6}(?:\.\.\d+)?"
                 r"|GPM\.\d{12,20}|\d{12,20}(?:\.[A-Za-z0-9]{2,20}){0,3}(?:\.\d{12,20})?)", re.I)
_CODE = re.compile(r"\b([0-9A-Z]{17})\b")
_EMAIL = re.compile(r"\S+@\S+")


# ---------------------------------------------------------------- kleine Hilfen

def _zahl(s: Any) -> float | None:
    """„1.234,56“, „9,49“, „4.99“, „1,234.56“ → Zahl."""
    t = str(s or "").replace(" ", "").replace(" ", "").strip()
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".") if len(t.rsplit(",", 1)[1]) <= 2 else t.replace(",", "")
    elif t.count(".") == 1 and len(t.rsplit(".", 1)[1]) == 3:
        t = t.replace(".", "")
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def _preise(s: str) -> list[tuple[float, int, int]]:
    aus = []
    for m in _PREIS.finditer(s or ""):
        z = _zahl(m.group("v") or m.group("n"))
        if z is not None:
            aus.append((z, m.start(), m.end()))
    return aus


def _zyklus_nach(s: str) -> str:
    """„/Monat“, „/ 3 Monate“, „/year“ direkt nach einem Preis → „Monat“, „3 Monate“, „Jahr“."""
    m = _ZYKLUS.match(s or "")
    if not m:
        return ""
    e = m.group("einheit").lower()
    einheit = ("Monat" if e.startswith(("monat", "month")) else "Jahr" if e.startswith(("jahr", "year"))
               else "Woche" if e.startswith(("woche", "week")) else "Quartal" if e == "quartal" else "Tag")
    zahl = int(m.group("zahl") or 1)
    if zahl <= 1:
        return einheit
    mehrzahl = {"Monat": "Monate", "Jahr": "Jahre", "Woche": "Wochen", "Tag": "Tage", "Quartal": "Quartale"}
    return f"{zahl} {mehrzahl[einheit]}"


def _zeilen(text: Any) -> list[str]:
    return [z for z in (" ".join(x.replace("\xa0", " ").split()) for x in str(text or "").splitlines()) if z]


def _iso(j: int, m: int, t: int) -> str | None:
    try:
        return dt.date(j, m, t).isoformat()
    except ValueError:
        return None


def datum_lesen(s: Any) -> str | None:
    """Erstes Datum im Text: 05.03.2026, 5. März 2026, Mar 5, 2026 oder 2026-03-05."""
    t = str(s or "")
    m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", t)
    if m:
        return _iso(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.search(r"\b(\d{1,2})\.\s*([A-Za-zÄäÖöÜü]{3,9})\.?\s+(\d{4})\b", t)
    if m and m.group(2).lower() in _MONATE:
        return _iso(int(m.group(3)), _MONATE[m.group(2).lower()], int(m.group(1)))
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),\s*(\d{4})\b", t)
    if m and m.group(1).lower() in _MONATE:
        return _iso(int(m.group(3)), _MONATE[m.group(1).lower()], int(m.group(2)))
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"\b(20\d{2})(\d{2})(\d{2})T\d{4,6}", t)  # PayPal-Rückzahlung: 20240102T101500.000
    if m:
        return _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def _zeitpunkt(mail: dict[str, Any]) -> str:
    """Zeit der Mail (ISO, wie der peBs Assistent sie liefert) – für den Abgleich Play ↔ PayPal."""
    return str(mail.get("datum") or "")[:25]


def _stunden(a: str, b: str) -> float:
    try:
        x, y = dt.datetime.fromisoformat(a), dt.datetime.fromisoformat(b)
        if (x.tzinfo is None) != (y.tzinfo is None):
            x, y = x.replace(tzinfo=None), y.replace(tzinfo=None)
        return abs((x - y).total_seconds()) / 3600
    except (TypeError, ValueError):
        return abs(tage(str(a)[:10], str(b)[:10])) * 24.0 if a and b else 9999.0


def _klammer_ende(s: str) -> tuple[str, str]:
    """„Titel (App)“ → („Titel“, „App“) – die letzte Klammer am Ende, auch mit Klammern darin."""
    s = s.strip()
    if not s.endswith(")"):
        return s, ""
    tiefe = 0
    for i in range(len(s) - 1, -1, -1):
        if s[i] == ")":
            tiefe += 1
        elif s[i] == "(":
            tiefe -= 1
            if tiefe == 0:
                vorne, innen = s[:i].strip(), s[i + 1:-1].strip()
                return (vorne, innen) if vorne else (innen, "")
    return s, ""


def _zahlungsart(zeile: str) -> tuple[str, str]:
    """Zahlungsmethode lesbar und ohne Mailadresse: („PayPal“, „paypal“), („Mastercard ··1234“, „karte“) …"""
    z = _EMAIL.sub("", zeile).strip(" :·-")
    low = z.lower()
    if "guthaben" in low or "balance" in low or "credit" in low and "card" not in low:
        return "Google Play-Guthaben" if "play" in low else "Guthaben", "guthaben"
    if "paypal" in low:
        return "PayPal", "paypal"
    if "familie" in low or "family" in low:
        return "Familienzahlungsmethode", "familie"
    m = re.search(r"(visa|master\s?card|maestro|american express|amex)[\s\-x]*(\d{4})?\b", z, re.I)
    if m:
        marke = {"visa": "Visa", "maestro": "Maestro", "amex": "American Express"}.get(
            m.group(1).lower(), "Mastercard" if "master" in m.group(1).lower() else m.group(1).title())
        vorne = z[:m.start()].strip(" -")
        name = f"{vorne} {marke}".strip() if vorne else marke
        return (f"{name} ··{m.group(2)}" if m.group(2) else name), "karte"
    return re.sub(r"\d{5,}", "", z).strip()[:60], "sonst"


# ---------------------------------------------------------------- Google-Play-Beleg

_ENDE_ARTIKEL = re.compile(r"^(?:Abo mit automatischer|Auto-renewing|Gesamt\b|Total\b|\(enthält|\(includes|"
                           r"Hier findest du eine Zusammenfassung|Zahlungsmethode|Zahlungsart|Payment method|"
                           r"Gesammelte|Widerrufsrecht)", re.I)
_ENDE_ZAHLUNG = re.compile(r"^(?:Gesammelte|Collected|Gesamtausgaben|Total spent|Google Commerce|Werbeaktion|"
                           r"Hier findest|Widerrufsrecht|Gesetzliche|Du brauchst|Need help|Ireland|Gordon House|"
                           r"Das von|Der von|Die von|Sie haben Fragen|Du hast Fragen|Da Ihr|Da dein|Bitte|Sehen Sie|"
                           r"Schau dir)", re.I)


def _block_nach(zeilen: list[str], kopf: re.Pattern[str], ende: re.Pattern[str], ab: int = 0, max_n: int = 8
                ) -> tuple[list[str], int]:
    """Zeilen nach der ersten Kopfzeile (ab Index ``ab``) bis vor eine Endzeile."""
    for i in range(ab, len(zeilen)):
        if kopf.match(zeilen[i]):
            rest = zeilen[i][kopf.match(zeilen[i]).end():].strip(" :")
            aus = [rest] if rest else []
            for z in zeilen[i + 1:i + 1 + max_n]:
                if ende.match(z):
                    break
                aus.append(z)
            return aus, i
    return [], -1


def _artikel_lesen(block: str) -> dict[str, Any]:
    """„Titel (App) (von Entwickler) 4,99 €/Monat“ → Teile."""
    preise = _preise(block)
    preis, zyklus, rest = None, "", block.strip()
    if preise:
        preis, start, ende = preise[-1]
        zyklus = _zyklus_nach(block[ende:])
        rest = block[:start].strip()
    entwickler = ""
    m = re.search(r"\((?:von|by)\s+((?:[^()]|\([^()]*\))*)\)\s*$", rest, re.I)
    if m:
        entwickler = m.group(1).strip()
        rest = rest[:m.start()].strip()
    artikel, app = _klammer_ende(rest)
    return {"artikel": artikel[:160], "app": app[:120], "entwickler": entwickler[:80], "preis": preis,
            "zyklus": zyklus}


def play_lesen(mail: dict[str, Any], probe: bool = False, guthaben: bool = False) -> dict[str, Any] | None:
    """Beleg von Google Play → Beleg mit Betrag vom Konto (ohne Play-Guthaben); None, wenn nichts bezahlt wurde
    (Probeabo, Play Points, nur Guthaben) oder es kein Beleg ist. Mit ``probe`` kommt die Anmeldung zu einem Probeabo
    als Beleg mit 0,00 € und Art „probe_start“ (Ende des Testzeitraums, Preis danach) – für die Abo-Übersicht. Mit
    ``guthaben`` kommt ein nur mit Play-Guthaben bezahlter Kauf als Beleg mit Betrag 0,00 € (keine Abbuchung) und
    dem Preis in „gesamt“ – für die Übersicht aller Käufe."""
    zeilen = _zeilen(mail.get("text"))
    voll = "\n".join(zeilen)
    m = _NR.search(voll)
    if not m:
        return None
    nr = m.group(1)
    if nr.upper().startswith("GPP."):  # Play Points gegen Guthaben eingelöst
        return None
    if re.match(r"Stornierungsbestätigung", str(mail.get("betreff") or "")):  # bis 2015: Erstattung, kein Kauf
        return None
    kopf = voll[:m.start()]
    d = re.search(r"(?:Bestelldatum|Order date)\s*:?\s*([^\n]+)", voll, re.I)
    datum = datum_lesen(d.group(1)) if d else None
    datum = datum or str(mail.get("datum") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum or ""):
        return None
    # Gesamtbetrag (mit Abo-Zeitraum)
    gesamt, zyklus = None, ""
    for i, z in enumerate(zeilen):
        if re.match(r"^(?:Gesamt|Total)\b", z, re.I):
            for kandidat in (z, *(zeilen[i + 1:i + 2])):
                p = _preise(kandidat)
                if p:
                    gesamt = p[0][0]
                    zyklus = _zyklus_nach(kandidat[p[0][2]:])
                    break
            break
    if gesamt is None:
        return None
    # Artikel
    _kopf, artikel_ab = _block_nach(zeilen, re.compile(r"^(?:Artikel\s+)?(?:Preis|Item\s+Price|Price)$", re.I),
                                    _ENDE_ARTIKEL, ab=0, max_n=6)
    teile = _artikel_lesen(" ".join(_kopf)) if _kopf else {"artikel": "", "app": "", "entwickler": "", "preis": None,
                                                           "zyklus": ""}
    zyklus = zyklus or teile["zyklus"]
    # Abo-Änderung: das neue Abo nennt Artikel und Zeitraum (der Artikel ist sonst „Ausstehender Betrag …“)
    neu, _ = _block_nach(zeilen, re.compile(r"^(?:Neues Abo|New subscription)\s*:?", re.I),
                         re.compile(r"^(?:Zahlungsmethode|Payment method|Jahresabo|Monatsabo|Annual|Monthly)", re.I))
    preis_abo = None  # regulärer Preis des Abos, wenn der Betrag nur anteilig ist (Abo-Änderung)
    if neu:
        preis_zeile = next((z for z in neu if _preise(z)), "")
        produkt_zeile = next((z for z in neu if not _preise(z) and "(" in z), "")
        if preis_zeile:
            p = _preise(preis_zeile)[0]
            preis_abo = p[0]
            zyklus = zyklus or _zyklus_nach(preis_zeile[p[2]:])
        allgemein = re.match(r"(?i)ausstehender|outstanding|betrag", teile["artikel"])
        if produkt_zeile and (not teile["artikel"] or allgemein):
            teile["artikel"], teile["app"] = _klammer_ende(produkt_zeile)
    # Zahlungsmethode(n) – mit Beträgen, wenn geteilt (Guthaben + PayPal)
    zahl_zeilen, _ = _block_nach(zeilen, re.compile(r"^(?:Zahlungsmethoden?|Zahlungsart|Payment methods?)\s*:?", re.I),
                                 _ENDE_ZAHLUNG, max_n=5)
    quellen: list[dict[str, Any]] = []
    for z in zahl_zeilen:
        p = _preise(z)
        name, art = _zahlungsart(z[:p[0][1]] if p else z)
        if name:
            quellen.append({"name": name, "art": art, "betrag": p[0][0] if p else None})
    extern = gesamt
    if quellen and any(q["betrag"] is not None for q in quellen):
        extern = round(sum(q["betrag"] or 0.0 for q in quellen if q["art"] != "guthaben"), 2)
    elif quellen and all(q["art"] == "guthaben" for q in quellen):
        extern = 0.0
    if extern <= 0:
        # Probeabo (0,00 €) oder nur mit Guthaben bezahlt – keine Abbuchung
        p = _probe(mail, nr, datum, kopf, teile, quellen) if probe else None
        if p or not guthaben or gesamt <= 0:
            return p
        extern = 0.0  # nur mit Play-Guthaben bezahlt: Kauf ohne Abbuchung
    # Art der Zahlung
    k = kopf.lower()
    kaeufer = ""
    fm = re.search(r"^(.{2,60}?) hat bei Google Play einen Artikel", kopf, re.M)
    if fm or "familienzahlungsmethode" in k:
        art = "familie"
        if fm:
            kaeufer = fm.group(1).split()[0]
    elif "probeabo" in k and "abgelaufen" in k or "trial" in k and "ended" in k:
        art = "probe_ende"
    elif "aktualisiert" in k or "aktualisiert" in str(mail.get("betreff") or "").lower() or "updated" in k:
        art = "aenderung"
    elif "verlängert" in k and ("wurde" in k or "rechnung gestellt" in k) or "renewed" in k:
        art = "verlaengerung"
    elif "abo" in k and "gekauft" in k or "subscri" in k and "purchas" in k:
        art = "abo"
    else:
        art = "kauf"
    abo = zyklus or ("" if art in ("kauf", "familie") else "")
    if not abo and art in ("abo", "verlaengerung", "probe_ende", "aenderung"):
        j = re.search(r"für (\d+) (Jahr|Monat)", kopf)
        abo = (j.group(2) if j.group(1) == "1" else f"{j.group(1)} {j.group(2)}e") if j else ""
    hinweise = []
    n = re.search(r"(?:wird am|verlängert sich am)\s+(\d{1,2}\.\d{1,2}\.\d{4})", kopf)
    naechste = datum_lesen(n.group(1)) if n else None
    # Abo geändert („Heute: 12,50 € – Ab dem 21.12.2026: 45,00 €/Monat“): nächste Zahlung und Zeitraum
    ab = re.search(r"Ab dem (\d{1,2}\.\d{1,2}\.\d{4})\s*:\s*([^\n]+)", kopf)
    if ab:
        naechste = naechste or datum_lesen(ab.group(1))
        p = _preise(ab.group(2))
        if p:
            preis_abo = preis_abo or p[0][0]
            abo = abo or _zyklus_nach(ab.group(2)[p[0][2]:])
    r = re.search(r"Ab dem (\d{1,2}\.\d{1,2}\.\d{4}) zahlst du den regulären Preis in Höhe von\s*([^\n.]*?€[^\n.]*?)"
                  r"(?:\s*\.|\n|$)", kopf)
    if r:
        hinweise.append(f"danach {r.group(2).strip()} ab {r.group(1)}")
    if art == "probe_ende":
        hinweise.append("erste Zahlung nach dem Probeabo")
    return {
        "quelle": "play", "uid": str(mail.get("uid") or ""), "zeit": _zeitpunkt(mail), "datum": datum,
        "betrag": extern, "gesamt": gesamt, "richtung": "aus", "nr": nr, "art": art,
        "artikel": teile["artikel"], "app": teile["app"], "entwickler": teile["entwickler"], "abo": abo,
        "zahlung": (", ".join(q["name"] for q in quellen if q["art"] != "guthaben")
                    or ("Google Play-Guthaben" if extern <= 0 else ""))[:80],
        "zahlart": next((q["art"] for q in quellen if q["art"] != "guthaben"), "guthaben" if extern <= 0 else ""),
        "guthaben": round(gesamt - extern, 2) if gesamt > extern else 0.0,
        "kaeufer": kaeufer, "naechste": naechste, "hinweis": "; ".join(hinweise), "preis": preis_abo,
    }



def _probe(mail: dict[str, Any], nr: str, datum: str, kopf: str, teile: dict[str, Any],
           quellen: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Anmeldung zu einem Probeabo (0,00 €): App, Artikel, Ende des Testzeitraums und Preis danach."""
    flach = " ".join(kopf.split())
    if not re.search(r"Probeabo|Testzeitraum|Probezeitraum|free trial", flach, re.I):
        return None
    e = (re.search(r"(?:Testzeitraum|Probezeitraum)\s+endet\s+am\s+(\d{1,2}\.\d{1,2}\.\d{4})", flach)
         or re.search(r"trial (?:period )?ends on ([A-Za-z]{3,9}\.? \d{1,2}, \d{4})", flach, re.I))
    ende = datum_lesen(e.group(1)) if e else None
    preis, zyklus = None, ""
    p = (re.search(r"(?:Abogebühren|Abopreis|Abokosten)\D{0,60}?\(\s*(?:derzeit\s*)?([^)]*?€[^)]*?)\)", flach)
         or re.search(r"(?:then|danach)\s+([^.]*?€[^.]*)", flach, re.I))
    if p:
        pr = _preise(p.group(1))
        if pr:
            rest = p.group(1)[pr[0][2]:]
            preis, zyklus = pr[0][0], _zyklus_nach(rest)
            f = re.match(r"\s*für (\d+) (Monat|Jahr)", rest)
            if f and not zyklus:  # „29,99 € für 12 Monate“
                monate = int(f.group(1)) * (12 if f.group(2) == "Jahr" else 1)
                zyklus = "Monat" if monate == 1 else "Jahr" if monate == 12 else f"{monate} Monate"
    return {
        "quelle": "play", "uid": str(mail.get("uid") or ""), "zeit": _zeitpunkt(mail), "datum": datum,
        "betrag": 0.0, "gesamt": 0.0, "richtung": "aus", "nr": nr, "art": "probe_start",
        "artikel": teile["artikel"], "app": teile["app"], "entwickler": teile["entwickler"],
        "abo": zyklus or teile["zyklus"], "preis": preis, "probe_ende": ende, "naechste": ende,
        "zahlung": ", ".join(q["name"] for q in quellen if q["art"] != "guthaben")[:80],
        "zahlart": next((q["art"] for q in quellen if q["art"] != "guthaben"), ""),
        "guthaben": 0.0, "kaeufer": "", "hinweis": "",
    }

# ---------------------------------------------------------------- PayPal-Beleg (Zahlung an Google)

_MASKE = re.compile(r"(?:\bx-?|[•·]+\s?|(?<=[A-Za-z])-)\d{3,6}\b")
_PP_ENDE = re.compile(r"^(?:Transaktionscode|Ihre Zahlung wurde|Sind Sie zufrieden|Zahlung anzeigen|Probleme mit|"
                      r"Sie sind sich nicht sicher|Feedback|Copyright|Zahlung gesendet)", re.I)


def _haendler_pp(name: str) -> str:
    n = " ".join(str(name or "").replace("...", " ").replace("…", " ").split())
    low = n.lower()
    if "youtube" in low:
        return "YouTube"
    if "play" in low or "ireland" in low or "irela" in low or "payment" in low:
        return "Google Play"
    return "Google"


def _pp_quellen(zeilen: list[str]) -> list[dict[str, Any]]:
    """Womit PayPal bezahlt hat („Musterbank … 8,99 €“, „PayPal-Guthaben 15,00 €“) – ohne Kontonummern."""
    for i, z in enumerate(zeilen):
        if re.search(r"bezahlt mit|Verwendete Zahlungsquellen|Rückzahlung auf", z, re.I):
            rest = re.split(r"bezahlt mit|Verwendete Zahlungsquellen(?: \(gesamt\))?|Rückzahlung auf", z, maxsplit=1,
                            flags=re.I)[-1]
            stuecke = [rest] + zeilen[i + 1:i + 9]
            text = []
            for s in stuecke:
                if _PP_ENDE.match(s.strip()):
                    break
                text.append(s)
            aus, puffer = [], ""
            for s in text:
                s = _MASKE.sub(" ", s)  # „x-9876“, „Visa-5678“, „••9876“ – sonst sieht „9876 €“ wie ein Betrag aus
                p = _preise(s)
                if p:
                    puffer = f"{puffer} {s[:p[0][1]]}".strip()
                    name = re.sub(r"(?:Girokonto|Konto|\(Bestätigt\))", " ", puffer)
                    name = re.sub(r"[x•·]+-?\s*\d{2,6}|\d{5,}", " ", name)
                    name = " ".join(name.split()).strip(" -·")
                    if name:
                        aus.append({"name": name[:60], "art": "guthaben" if "guthaben" in name.lower() else
                                    ("karte" if re.search(r"visa|master|card|karte", name, re.I) else "bank"),
                                    "betrag": p[0][0]})
                    puffer = ""
                else:
                    puffer = f"{puffer} {s}".strip()
            return aus
    return []


def paypal_lesen(mail: dict[str, Any]) -> dict[str, Any] | None:
    """Beleg von PayPal über eine Zahlung an Google (oder eine Rückzahlung von Google) → Beleg, sonst None."""
    betreff = str(mail.get("betreff") or "")
    zeilen = _zeilen(mail.get("text"))
    voll = "\n".join(zeilen)
    low = f"{betreff}\n{voll}".lower()
    if "google" not in low and "youtube" not in low:
        return None
    if re.search(r"autorisiert|einzugsverfahren|abbuchungsvereinbarung|verknüpft|login|möglichkeit hinzugefügt",
                 betreff, re.I):
        return None
    rueck = bool(re.search(r"rückzahlung|rueckzahlung|erstattung|refund|zurückgezahlt", f"{betreff} {voll[:300]}",
                           re.I))
    betrag, haendler, karte, bezug = None, "", False, None
    m = re.search(r"Sie haben (?:eine Zahlung über\s+)?(?P<p>(?:€\s*)?" + _BETRAG + r"(?:\s*€)?)\s*(?:EUR)?\s+an\s+"
                  r"(?P<h>.+?)(?:\s+\([^)]*@[^)]*\))?\s+(?:gezahlt|gesendet)", voll)
    if m:
        p = _preise(m.group("p")) or [(_zahl(re.sub(r"[^\d.,]", "", m.group("p"))), 0, 0)]
        betrag, haendler = p[0][0], m.group("h")
    else:
        c = re.search(r"PayPal Card bei (.+?) am .+? verwendet", voll)
        if c:
            karte, haendler = True, c.group(1)
            g = re.search(r"Gesamtbetrag\s*\n?\s*(" + _BETRAG + r")\s*€", voll)
            betrag = _zahl(g.group(1)) if g else None
        elif rueck and (r := re.search(r"^(?P<h>.+?) hat Ihnen (?P<p>(?:€\s*)?" + _BETRAG + r"(?:\s*€)?)\s*(?:EUR)?"
                                         r"(?:\s+für Ihren Einkauf vom (?P<d>\S+))?.*?zurückgezahlt", voll, re.M)):
            p = _preise(r.group("p"))
            betrag, haendler = (p[0][0] if p else None), r.group("h")
            bezug = datum_lesen(r.group("d") or "")
        elif rueck:
            r = re.search(r"(?:Rückzahlung|Erstattung)[^\n€\d]{0,80}?(?:über|von)?\s*((?:€\s*)?" + _BETRAG
                          + r"(?:\s*€)?)", voll)
            p = _preise(r.group(1)) if r else _preise(voll)
            betrag = p[0][0] if p else None
            h = re.search(r"(?:Rückzahlung|Erstattung) von (.+?)(?:\s+erhalten|$)", betreff, re.I)
            haendler = h.group(1) if h else "Google"
    if not betrag or not haendler or not re.search(r"google|youtube", haendler, re.I):
        return None
    # Datum der Transaktion
    datum = None
    i = voll.find("Transaktionsdatum")
    if i >= 0:
        datum = datum_lesen(voll[i:i + 160])
    datum = datum or datum_lesen(voll[:60]) or str(mail.get("datum") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum or ""):
        return None
    # Transaktionscode und Bestellnummer von Google
    code = ""
    i = voll.find("Transaktionscode")
    if i >= 0:
        c = _CODE.search(voll[i:i + 120])
        code = c.group(1) if c else ""
    nr = ""
    n = re.search(r"(?:Bestellnummer|Rechnungsnummer)\s*:?\s*\n?\s*(\d{10,22})", voll)
    if n:
        nr = n.group(1)
    # Beschreibung (je nach Jahr anders aufgebaut)
    beschreibung = ""
    b = re.search(r"BESCHREIBUNG\s+EINZELPREIS\s+MENGE\s+BETRAG\s*\n([^\n]+)", voll)
    if b:
        p = _preise(b.group(1))
        beschreibung = b.group(1)[:p[0][1]] if p else b.group(1)
    if not beschreibung:
        b = re.search(r"Beschreibung:\s*([^\n]+)", voll)
        if b:
            beschreibung = re.split(r"\s*Einzelpreis:", b.group(1))[0]  # leer, wenn nur „Einzelpreis: …“ folgt
    if not beschreibung:
        b = re.search(r"\n([^\n]*?\d,\d{2}\s*€)\s*\nMenge\s*:", voll)
        if b and not re.match(r"(?i)zahlungsdetails|zwischensumme|gesamt", b.group(1)):
            p = _preise(b.group(1))
            beschreibung = b.group(1)[:p[0][1]] if p else b.group(1)
    beschreibung = " ".join(beschreibung.split()).strip(" -")
    gekuerzt = beschreibung.endswith(("...", "…"))
    beschreibung = beschreibung.rstrip(".…").strip()
    deskriptor = ""
    d = re.search(r'als\s+"PAYPAL \*([^"]+)"\s+ausgewiesen', voll)
    if d:
        deskriptor = "YouTube" if "YOUTUBE" in d.group(1).upper() else ("Google Play" if "PLA" in d.group(1).upper()
                                                                         else "")
    quellen = _pp_quellen(zeilen)
    h = _haendler_pp(haendler)
    return {
        "quelle": "paypal", "uid": str(mail.get("uid") or ""), "zeit": _zeitpunkt(mail), "datum": datum,
        "betrag": round(float(betrag), 2), "richtung": "ein" if rueck else "aus",
        "haendler": "Google Play" if karte else h, "code": code, "nr": nr,
        "art": "rueckzahlung" if rueck else ("karte" if karte else "zahlung"),
        "artikel": beschreibung[:160], "gekuerzt": gekuerzt, "app": "", "entwickler": "",
        "abo": "", "deskriptor": deskriptor, "bezug": bezug,
        "zahlung": "PayPal Card" if karte else "PayPal", "zahlart": "paypal",
        "quellen": quellen,
        "bank_betrag": round(sum(q["betrag"] for q in quellen if q["art"] != "guthaben"), 2) if quellen else None,
    }


def mail_lesen(quelle: str, mail: dict[str, Any]) -> dict[str, Any] | None:
    """Mail aus dem Postfach (uid, datum, von, betreff, text) → Beleg mit Kennung, sonst None."""
    beleg = play_lesen(mail) if quelle == "play" else paypal_lesen(mail) if quelle == "paypal" else None
    if beleg:
        beleg["id"] = f"{quelle[:2]}{beleg['uid'] or kurz_id(beleg.get('nr'), beleg['datum'], beleg['betrag'])}"
    return beleg


# ---------------------------------------------------------------- Produkt (für Anzeige und Verträge)

def _app_kurz(app: str) -> str:
    """„Muster VPN: Schnell & Sicher“ → „Muster VPN“, „Musterapp - Notizen & Listen“ → „Musterapp“."""
    teile = re.split(r"\s+[-–—|]\s+|:\s+|\s+–\s*", app.strip(), maxsplit=1)
    kurz = teile[0].strip(" ®™") if teile and len(teile[0].strip()) >= 2 else app.strip()
    return kurz[:60]


def _generisch(titel: str) -> bool:
    woerter = re.findall(r"[a-z0-9]+", text_norm(titel))
    return bool(woerter) and all(_GENERISCH.match(w) for w in woerter)


def produkt(x: dict[str, Any]) -> tuple[str, str]:
    """(Anzeige, Schlüssel) eines Belegs: „Musterapp Plus“, „Muster VPN“, „Muster Cloud – 2 TB“, „Muster Video Premium“.
    Der Schlüssel fasst Abos derselben App zusammen (für die Verträge)."""
    artikel = " ".join(str(x.get("artikel") or "").split())
    app = " ".join(str(x.get("app") or "").split())
    if not app:
        name = artikel or (x.get("deskriptor") or "")
        name = name or ("Google Play" if x.get("haendler") == "Google Play" else "Google")
        return name[:80], "google:" + re.sub(r"[^a-z0-9]+", " ", text_norm(name)).strip()[:60]
    kurz = _app_kurz(app)
    erstes = re.findall(r"[a-z0-9]{3,}", text_norm(app))
    if artikel and not _generisch(artikel) and len(artikel) <= 40 and (
            text_norm(kurz) in text_norm(artikel) or erstes and erstes[0] in text_norm(artikel)):
        name = artikel  # „Musterapp Plus“, „Muster Rechner Premium 1 Jahr“
    elif not artikel or _generisch(artikel) or len(artikel) > 40:
        name = kurz  # „1 month subscription (Muster VPN: …)“ → „Muster VPN“, lange Werbetexte → App
    else:
        name = f"{kurz} – {artikel}"  # „Muster Cloud – 2 TB“, „Musterwelt – Möbelpaket“
    # Schlüssel nach dem Kurznamen: Entwickler ändern den Titel im Store gern („App“ → „App: Werbetext“)
    return name[:80], "google:" + re.sub(r"[^a-z0-9]+", " ", text_norm(kurz)).strip()[:60]


# ---------------------------------------------------------------- Belege zusammenführen und ergänzen

def _name_passt(play: dict[str, Any], pp: dict[str, Any]) -> bool:
    if not pp.get("artikel"):
        return True
    a = re.sub(r"[^a-z0-9]+", "", text_norm(pp["artikel"]))[:14]
    b = re.sub(r"[^a-z0-9]+", "", text_norm(f"{play.get('artikel') or ''} {play.get('app') or ''}"))
    return not a or a in b or b[:14] in a


def zusammenfuehren(belege: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Play- und PayPal-Beleg derselben Zahlung (gleicher Betrag, höchstens einen Tag auseinander) zu einem; die
    übrigen PayPal-Belege bleiben (Google-Abos ohne Play-Beleg, z. B. YouTube). Gibt Kopien zurück."""
    aus = [dict(b) for b in sorted(belege, key=lambda b: (b.get("zeit") or b["datum"], b["id"]))
           if b.get("quelle") == "play"]
    for p in sorted((b for b in belege if b.get("quelle") == "paypal"), key=lambda b: (b.get("zeit") or b["datum"])):
        if p.get("richtung") == "aus":
            kand = [q for q in aus if q.get("quelle") == "play" and not q.get("paypal_id")
                    and abs(q["betrag"] - p["betrag"]) < 0.005
                    and (q.get("zahlart") in ("paypal", "") or q.get("zahlart") == "karte" and p.get("art") == "karte")
                    and _stunden(q.get("zeit") or q["datum"], p.get("zeit") or p["datum"]) <= ZUSAMMEN_STUNDEN
                    and _name_passt(q, p)]
            if kand:
                q = min(kand, key=lambda q: _stunden(q.get("zeit") or q["datum"], p.get("zeit") or p["datum"]))
                q.update({"paypal_id": p["id"], "code": p.get("code") or "", "quellen": p.get("quellen") or [],
                          "bank_betrag": p.get("bank_betrag")})
                if p.get("art") == "karte":
                    q["zahlung"] = "PayPal Card"
                continue
        aus.append(dict(p))
    serien_ergaenzen(aus)
    # Rückzahlung: der Kauf vom genannten Tag mit gleichem Betrag sagt, wofür
    for r in aus:
        if r.get("richtung") != "ein" or r.get("app") or not r.get("bezug"):
            continue
        kauf = next((k for k in aus if k.get("richtung") == "aus" and abs(k["betrag"] - r["betrag"]) < 0.005
                     and abs(tage(r["bezug"], k["datum"])) <= 1), None)
        if kauf:
            for feld in ("artikel", "app", "entwickler", "abo"):
                r[feld] = kauf.get(feld) or r.get(feld) or ""
            r["hinweis"] = f"Erstattung des Kaufs vom {kauf['datum'][8:10]}.{kauf['datum'][5:7]}.{kauf['datum'][:4]}"
    return aus


def serien_ergaenzen(belege: list[dict[str, Any]]) -> None:
    """PayPal-Belege ohne (oder mit gekürzter) Beschreibung: Monatsserie an denselben Händler (gleicher Tag im Monat,
    Betrag höchstens 25 % anders) übernimmt die Beschreibung der übrigen. Ändert die Belege."""
    pp = sorted((b for b in belege if b.get("quelle") == "paypal" and b.get("richtung") == "aus"),
                key=lambda b: b["datum"])
    ketten: list[list[dict[str, Any]]] = []
    for b in pp:
        tag_b = int(b["datum"][8:10])
        for k in reversed(ketten):
            letzte = k[-1]
            abstand = tage(letzte["datum"], b["datum"])
            tag_l = int(letzte["datum"][8:10])
            gleicher_tag = abs(tag_b - tag_l) <= 4 or abs(tag_b - tag_l) >= 26
            if (letzte.get("haendler") == b.get("haendler") and 20 <= abstand <= 40 and gleicher_tag
                    and abs(b["betrag"] - letzte["betrag"]) <= max(0.10, letzte["betrag"] * 0.25)):
                k.append(b)
                break
        else:
            ketten.append([b])
    for k in ketten:
        if len(k) < 2:
            continue
        voll = [b["artikel"] for b in k if b.get("artikel") and not b.get("gekuerzt")]
        gekuerzt = [b["artikel"] for b in k if b.get("artikel") and b.get("gekuerzt")]
        namen = voll or gekuerzt or [b["deskriptor"] for b in k if b.get("deskriptor")]
        if not namen:
            continue
        name = max(set(namen), key=lambda n: (namen.count(n), len(n)))
        for b in k:
            if not b.get("artikel") or b.get("gekuerzt") and voll:
                b["artikel"], b["gekuerzt"] = name, False
                b["artikel_quelle"] = "serie"
            b["abo"] = b.get("abo") or "Monat"  # eine Monatsserie ist ein Abo


# ---------------------------------------------------------------- Zuordnung zu Buchungen

_NAME_LEER = {"google", "play", "store", "app", "apps", "gmbh", "limited", "ltd", "inc", "llc", "corp", "labs",
              "mobile", "studio", "studios", "games", "software", "media", "digital", "group", "company", "online"}


def ist_google(b: dict[str, Any]) -> bool:
    return bool(GOOGLE_TEXT.search(text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")))


def _namen(x: dict[str, Any]) -> set[str]:
    """Kennwörter eines Belegs (App, Entwickler, Artikel) – ohne allgemeine Wörter."""
    text = text_norm(f"{_app_kurz(str(x.get('app') or ''))} {x.get('entwickler') or ''} {x.get('artikel') or ''}")
    return {w for w in re.findall(r"[a-z0-9]{4,}", text) if w not in _NAME_LEER and not _GENERISCH.match(w)}


def _woerter(b: dict[str, Any]) -> set[str]:
    """Wörter einer Buchung (Gegenpartei, Zweck) – für Buchungen ohne „Google“ im Text, aber mit dem Namen der App
    (Finanzguru nennt manche Händler beim Namen)."""
    return set(re.findall(r"[a-z0-9]{4,}", text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")))


def _ist_paypal(b: dict[str, Any]) -> bool:
    return "paypal" in re.sub(r"[^a-z]", "", text_norm(b.get("konto")))


def _zahlart_passt(x: dict[str, Any], b: dict[str, Any]) -> bool:
    """Passt die Zahlungsart des Belegs zum Konto der Buchung (PayPal ↔ PayPal-Konto, Kartenname ↔ Kontoname)?"""
    konto = re.sub(r"[^a-z0-9]+", "", text_norm(b.get("konto")))
    if x.get("zahlart") == "paypal":
        return "paypal" in konto
    name = re.sub(r"[^a-z0-9]+", "", text_norm(re.sub(r"··\d+", "", str(x.get("zahlung") or ""))))
    marke = re.sub(r"visa|mastercard|maestro|card|karte", "", name)
    if marke and len(marke) >= 4 and marke in konto:
        return True
    karte = bool(re.search(r"kk|karte|card|visa|master", konto))
    return x.get("zahlart") == "karte" and "paypal" not in konto and karte


FELDER = ("quelle", "art", "artikel", "app", "entwickler", "nr", "datum", "betrag", "abo", "zahlung", "kaeufer",
          "code", "hinweis", "artikel_quelle", "haendler", "naechste", "guthaben")
ABO_TAGE = {"Woche": 7, "Monat": 30, "Quartal": 91, "Jahr": 365}


def info(x: dict[str, Any], zuordnung: str) -> dict[str, Any]:
    """Was an der Buchung steht: Felder des Belegs, Produkt (Anzeige, Schlüssel) und wie zugeordnet wurde."""
    anzeige, schluessel = produkt(x)
    aus = {k: x.get(k) for k in FELDER if x.get(k) not in (None, "", 0.0, False)}
    aus.update({"produkt": anzeige, "schluessel": schluessel, "zuordnung": zuordnung, "beleg": x["id"]})
    return aus


def zuordnen(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """uid → Beleg-Info für Buchungen, die zu Google gehören.

    ``buchungen``: vorbereitete Buchungen (uid, datum, betrag, konto, gegenpartei, zweck, _umbuchung);
    ``belege``: zusammengeführte Belege. Reihenfolge: echte Zahlungen ← Belege (Betrag, bei PayPal auch der Teil vom
    Bankkonto), einzelne fehlende Belege einer Abo-Serie, Umbuchungen bzw. Gegenbuchungen derselben Zahlung (PayPal:
    Abbuchung bei der Bank oder Karte), zuletzt Umbuchungen ohne echte Zahlung direkt."""
    if not belege:
        return {}
    google = [b for b in buchungen if b.get("betrag") and ist_google(b)]
    nach_uid = {b["uid"]: b for b in buchungen}
    beleg_von = {x["id"]: x for x in belege}
    aus: dict[str, dict[str, Any]] = {}
    belegt: set[int] = set()
    # Buchungen ohne „Google“ im Text nach Betrag (Cent): den Namen der App nur bei passendem Betrag und Datum prüfen –
    # nicht bei jeder Buchung für jeden Beleg (bei 10 000 Buchungen sonst eine Minute auf einem Raspberry Pi)
    ist = {b["uid"] for b in google}
    fremde: dict[int, list[dict[str, Any]]] = {}
    for b in buchungen:
        if b.get("betrag") and b["uid"] not in ist:
            fremde.setdefault(round(abs(b["betrag"]) * 100), []).append(b)
    woerter: dict[str, set[str]] = {}

    def mit_namen(x: dict[str, Any], betraege: list[tuple[float, int]]) -> list[dict[str, Any]]:
        namen = _namen(x)
        if not namen:
            return []
        treffer = []
        for v, _teil in betraege:
            for b in fremde.get(round(v * 100), ()):
                if not FENSTER[0] <= tage(x["datum"], b["datum"]) <= FENSTER[1]:
                    continue
                if b["uid"] not in woerter:
                    woerter[b["uid"]] = _woerter(b)
                if namen & woerter[b["uid"]]:
                    treffer.append(b)
        return treffer

    def paare_fuer(liste: list[dict[str, Any]], namen: bool) -> list[tuple[tuple[int, int, int], int, str]]:
        paare = []
        for i, x in enumerate(belege):
            if i in belegt or not x.get("betrag") or x["betrag"] <= 0:
                continue
            ein = x.get("richtung") == "ein"
            betraege = [(x["betrag"], 0)]
            if x.get("bank_betrag") and 0 < x["bank_betrag"] < x["betrag"] - 0.004:
                betraege.append((x["bank_betrag"], 1))  # Rest aus PayPal-Guthaben: von der Bank kam nur ein Teil
            for b in [*liste, *(mit_namen(x, betraege) if namen else [])]:
                if b["uid"] in aus or (b["betrag"] > 0) != ein:
                    continue
                teil = next((s for v, s in betraege if abs(abs(b["betrag"]) - v) < 0.005), None)
                if teil is None or teil and _ist_paypal(b):
                    continue
                d = tage(x["datum"], b["datum"])
                if not FENSTER[0] <= d <= FENSTER[1]:
                    continue
                paare.append(((abs(d) * 2 + (1 if d < 0 else 0), teil, 0 if _zahlart_passt(x, b) else 1), i, b["uid"]))
        paare.sort()
        return paare

    def vergeben(paare: list[tuple[tuple[int, int, int], int, str]]) -> None:
        for wert, i, uid in paare:
            if i in belegt or uid in aus:
                continue
            # Gleich gut passt ein anderer, noch freier Beleg mit anderem Produkt, der keine andere gleich gute Buchung
            # hat → mehrdeutig, lieber nichts. (Zwei gleiche Buchungen am selben Tag sind kein Problem.)
            rivalen = [j for w, j, u in paare if u == uid and w == wert and j != i and j not in belegt
                       and produkt(belege[j])[1] != produkt(belege[i])[1]
                       and not any(u2 != uid and u2 not in aus and w2 == wert for w2, j2, u2 in paare if j2 == j)]
            if rivalen:
                continue
            belegt.add(i)
            aus[uid] = info(belege[i], "betrag")

    # 1. echte Zahlungen
    vergeben(paare_fuer([b for b in google if not b.get("_umbuchung")], namen=True))

    # 2. einzelne fehlende Belege in einer Abo-Serie: direkt neben einer belegten Zahlung desselben Kontos
    belegt_echt = [(nach_uid[u], i) for u, i in aus.items() if i["zuordnung"] == "betrag"]
    for b in sorted((b for b in google if not b.get("_umbuchung") and b["uid"] not in aus), key=lambda b: b["datum"]):
        treffer = {}
        for x, i in belegt_echt:
            zyklus = ABO_TAGE.get(str(i.get("abo") or ""))
            if not zyklus or x["konto"] != b["konto"] or (x["betrag"] > 0) != (b["betrag"] > 0):
                continue
            abstand = abs(tage(x["datum"], b["datum"]))
            if abs(abstand - zyklus) > max(5, zyklus * 0.05) or abs(abs(b["betrag"]) - abs(x["betrag"])) > abs(
                    x["betrag"]) * 0.12 + 0.01:
                continue
            treffer.setdefault(i["schluessel"], (abstand, i))
        if len(treffer) == 1:
            i = next(iter(treffer.values()))[1]
            aus[b["uid"]] = {**i, "zuordnung": "serie"}

    # 3. Gegenbuchungen derselben Zahlung (Bank-Abbuchung oder Karte hinter einer PayPal-Zahlung)
    benutzt: set[str] = set()
    zugeordnet = [(nach_uid[u], i) for u, i in aus.items() if not nach_uid[u].get("_umbuchung")]
    for b in sorted((b for b in google if b["uid"] not in aus), key=lambda b: (not b.get("_umbuchung"), b["datum"])):
        passend = []
        for x, i in zugeordnet:
            if x["uid"] in benutzt or x["konto"] == b["konto"] or (x["betrag"] > 0) != (b["betrag"] > 0):
                continue
            if not b.get("_umbuchung") and not _ist_paypal(x):
                continue  # zwei echte Zahlungen sind nur dann dieselbe, wenn eine im PayPal-Konto steht
            beleg = beleg_von.get(i["beleg"], {})
            moeglich = {round(abs(x["betrag"]), 2), beleg.get("bank_betrag")}
            if not any(v is not None and abs(abs(b["betrag"]) - v) < 0.005 for v in moeglich):
                continue
            abstand = tage(x["datum"], b["datum"])
            if -2 <= abstand <= FENSTER_PAAR:
                passend.append((abs(abstand), x["datum"], x["uid"], i))
        if passend:
            passend.sort(key=lambda p: (p[0], p[1], p[2]))
            benutzt.add(passend[0][2])
            aus[b["uid"]] = {**passend[0][3], "zuordnung": "paar"}

    # 4. Umbuchungen, zu denen keine echte Zahlung da ist (z. B. PayPal-Konto nicht in Finanzguru)
    vergeben(paare_fuer([b for b in google if b.get("_umbuchung") and b["uid"] not in aus], namen=False))
    return aus


# ---------------------------------------------------------------- Übersicht für die Karte

def uebersicht(buchungen: list[dict[str, Any]], belege: list[dict[str, Any]], stand: str,
               abruf: dict[str, Any] | None = None) -> dict[str, Any]:
    """Wie viele Google-Buchungen einen Beleg haben, je Produkt Anzahl und Summe, Belege ohne Buchung."""
    google = [b for b in buchungen if b.get("_google_kandidat")]
    echt = [b for b in google if not b.get("_umbuchung")]
    mit = [b for b in echt if b.get("_google")]
    ohne = [b for b in echt if not b.get("_google")]
    seit = plus_tage(stand, -365)
    produkte: dict[str, dict[str, Any]] = {}
    namen: dict[str, set[str]] = {}
    for b in mit:
        g = b["_google"]
        p = produkte.setdefault(g["schluessel"], {"produkt": g["produkt"], "anzahl": 0, "summe": 0.0, "letzte": "",
                                                  "abo": "", "quelle": g.get("quelle"), "betrag": 0.0, "artikel": 1})
        namen.setdefault(g["schluessel"], set()).add(g["produkt"])
        p["anzahl"] += 1
        p["summe"] = round(p["summe"] - b["betrag"], 2)
        if b["datum"] >= p["letzte"]:
            p.update({"letzte": b["datum"], "abo": g.get("abo") or "", "produkt": g["produkt"],
                      "betrag": -b["betrag"], "_app": g.get("app") or ""})
    for s, p in produkte.items():
        # verschiedene Artikel derselben App (z. B. Käufe in einem Spiel): die App statt des letzten Artikels
        p["artikel"] = len(namen[s])
        app = p.pop("_app", "")
        if p["artikel"] > 1 and app:
            p["produkt"] = _app_kurz(app)
    zugeordnet = {b["_google"]["beleg"] for b in google if b.get("_google")}
    erste = min((b["datum"] for b in buchungen), default=stand)
    frei = [x for x in belege if x["id"] not in zugeordnet and x.get("betrag") and x["datum"] >= erste]
    frei.sort(key=lambda x: x["datum"], reverse=True)
    return {
        "buchungen": len(echt), "zugeordnet": len(mit), "ohne": len(ohne),
        "ohne_12m": sum(1 for b in ohne if b["datum"] >= seit),
        "umbuchungen": sum(1 for b in google if b.get("_umbuchung") and b.get("_google")),
        "belege": len(belege), "play": sum(1 for x in belege if x.get("quelle") == "play"),
        "paypal": sum(1 for x in belege if x.get("quelle") == "paypal"),
        "produkte": sorted(produkte.values(), key=lambda p: (-p["summe"], p["produkt"].lower()))[:60],
        "ohne_buchung": len(frei),
        "ohne_buchung_liste": [{k: x.get(k) for k in ("datum", "betrag", "zahlung", "nr", "code")}
                               | {"produkt": produkt(x)[0]} for x in frei[:12]],
        "abruf": abruf or {},
    }
