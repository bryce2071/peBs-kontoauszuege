"""Buchungen von Sammelhändlern (Amazon & Co.) den Bestellungen aus peBs Bestellliste zuordnen.

Finanzguru kennt bei Amazon nur den Händler – also landen alle Käufe in derselben Kategorie. Lernt Finanzguru aus
einer einzigen Änderung „Amazon → Aquarium“, sind es sogar alle in einer falschen. Die Bestellliste weiß je Artikel,
was gekauft wurde (Warengruppe). Hier werden Abbuchungen und Erstattungen den Bestellungen zugeordnet und bekommen die
Kategorie dessen, was wirklich drin war:

1. Bestellnummer im Verwendungszweck (Amazon-Lastschrift: „302-1234567-1234567 AMZN Mktp DE …“) – die Bestellung
   steht fest; welche Artikel diese Abbuchung bezahlt, zeigt die Summe (Amazon bucht je Sendung ab).
2. Betrag und Datum (Kreditkarte, PayPal): Artikel einer Bestellung desselben Händlers, die zusammen genau den Betrag
   ergeben, bis 45 Tage nach der Bestellung (Erstattungen bis 150 Tage, nur zurückgeschickte, reklamierte, stornierte
   oder erstattete Artikel). Mehrdeutig mit verschiedenen Kategorien → keine Zuordnung.
3. Umbuchungen derselben Zahlung (PayPal: Abbuchung bei der Bank, Aufladung im PayPal-Konto) bekommen die Zuordnung
   der echten Zahlung mit gleichem Betrag (bis 6 Tage auseinander).

Kategorie: Warengruppe → Kategorie – zuerst eigene Zuordnungen mit Stichwörtern im Artikel, dann die eigene
Zuordnung der Warengruppe, sonst der Standard. Bei mehreren Artikeln gilt die Kategorie mit dem größten Betrag.

Ohne Home Assistant testbar. Die Zeilen kommen über den Dienst ``bestellliste.bestellungen`` (Felder wie in der
Karte der Bestellliste: s Shop, o Bestellnummer, d Datum, a Artikel, p Zeilenpreis, g Warengruppe, x storniert,
r zurückgesendet, k reklamiert, e erstattet, eb Erstattungsbetrag, i Zeilen-ID).
"""

from __future__ import annotations

import itertools
import re
from typing import Any

from .hilfen import tage, text_norm

# Händler, bei denen der Name nichts über den Inhalt sagt (nur reine Online-Marktplätze; „Otto“ oder „Kaufland“
# wären auch Namen bzw. Läden vor Ort): Schlüssel, Anzeige, Muster auf Gegenpartei + Zweck bzw. den Shop der Zeile
SAMMELHAENDLER: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("amazon", "Amazon", re.compile(r"\bamazon\b|\bamzn\b")),
    ("ebay", "eBay", re.compile(r"\bebay\b")),
    ("temu", "Temu", re.compile(r"\btemu\b")),
    ("aliexpress", "AliExpress", re.compile(r"\baliexpress\b")),
    ("shein", "Shein", re.compile(r"\bshein\b")),
)
# Kein Einkauf, obwohl der Händlername vorkommt: Abrechnung der Amazon-Kreditkarte, Auszahlungen an Verkäufer
NICHT_EINKAUF = re.compile(r"visa|kreditkart|mastercard|\blbb\b|auszahlung|seller central|verkaeufer")
# Bestellnummer im Verwendungszweck: Artikel „302-…“, digitale Bestellungen und Beiträge „D01-…“ (ab 1.32.0)
AMAZON_NR = re.compile(r"\b((?:\d{3}|[Dd]\d{2})-\d{7}-\d{7})\b")
# Mitgliedsbeitrag statt Einkauf (Lastschrift „… AMZNPrime DE …“, Kreditkarte „Amazon Prim* …“): nie über den Betrag
# einem Artikel zuordnen – sonst bekam ein Beitrag über 8,99 € einen Artikel, der zufällig 8,99 € kostete (ab 1.32.0)
MITGLIEDSBEITRAG = re.compile(r"amznprime|amazon prim(?:e)?\s*\*")
AUFLADUNG = re.compile(r"aufladung|top.?up|guthaben ?aufladung")

FENSTER_ABBUCHUNG = (-3, 45)  # Tage nach dem Bestelldatum (Amazon bucht beim Versand ab)
FENSTER_ERSTATTUNG = (0, 150)
FENSTER_PAAR = 6  # PayPal: Abbuchung bei der Bank bzw. Aufladung kommen oft erst nach dem Wochenende
MAX_KOMBI = 14  # mehr Zeilen in einer Bestellung: nur ganze Bestellung, einzelne Zeilen und Paare
MAX_ARTIKEL = 8
MINDEST_GEPRUEFT = 5  # so viele zugeordnete Buchungen braucht die Prüfung, ob Finanzguru beim Händler danebenliegt

# Standard: Warengruppe der Bestellliste → Kategorie (Haupt/Unter). None = keine Kategorie aus der Bestellung
# (Versandkosten zählen nur zum Betrag; Abos erkennt die Vertragserkennung).
WARENGRUPPEN_STANDARD: dict[str, str | None] = {
    "Smart Home": "Wohnen/Smart Home",
    "Elektronik & Computer": "Shopping/Elektronik & Computer",
    "Haushalt & Wohnen": "Wohnen/Haushalt & Einrichtung",
    "Werkzeug & Baumarkt": "Wohnen/Haus & Garten",
    "Garten": "Wohnen/Haus & Garten",
    "Pool": "Freizeit/Pool",
    "Auto & Mobilität": "Mobilität/Auto",
    "Kleidung & Schuhe": "Shopping/Kleidung & Schuhe",
    "Drogerie & Gesundheit": "Gesundheit & Drogerie/Drogerie",
    "Lebensmittel & Getränke": "Lebensmittel/Lebensmittel & Getränke",
    "Medien & Software": "Freizeit/Medien & Software",
    "Freizeit, Sport & Spiel": "Freizeit/Sport & Spiel",
    "Büro & Schreibwaren": "Wohnen/Büro & Schreibwaren",
    "Aquaristik & Tierbedarf": "Haustiere/Tierbedarf",
    "Sonstiges": "Shopping/Online & Handel",
    "Abos & Verträge": None,
    "Versand & Gebühren": None,
}
UNBEKANNT = "Shopping/Online & Handel"  # Warengruppe, die es in der Liste oben nicht gibt


# ---------------------------------------------------------------- kleine Hilfen

def _zahl(v: Any) -> float | None:
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None


def _datum(v: Any) -> str | None:
    s = str(v or "")[:10]
    return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else None


def wg_norm(s: Any) -> str:
    """Warengruppe vergleichbar machen (Groß-/Kleinschreibung, Umlaute, Leerzeichen egal)."""
    return re.sub(r"\s+", " ", text_norm(s)).strip()


def kat_norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9/&]+", "", text_norm(s))


def stichwoerter(s: Any) -> list[str]:
    """„Nager, Meerschwein“ → ["nager", "meerschwein"] (getrennt durch Komma, Semikolon, | oder Zeilenumbruch)."""
    if isinstance(s, (list, tuple)):
        s = ",".join(str(x) for x in s)
    return [w for w in (" ".join(text_norm(x).split()) for x in re.split(r"[,;|\n]+", str(s or ""))) if w]


def _kat_sauber(s: Any) -> str | None:
    t = " ".join(str(s or "").split())
    if not t:
        return None
    haupt, _, unter = t.partition("/")
    haupt, unter = haupt.strip(), unter.strip()
    return f"{haupt}/{unter or haupt}" if haupt else None


def haendler_von(text: Any) -> str | None:
    """Schlüssel des Sammelhändlers in einem Text (Shop-Name oder Gegenpartei + Zweck), sonst None."""
    t = text_norm(text)
    for schluessel, _name, muster in SAMMELHAENDLER:
        if muster.search(t):
            return schluessel
    return None


def haendler_name(schluessel: str | None) -> str:
    return next((n for s, n, _m in SAMMELHAENDLER if s == schluessel), schluessel or "")


def haendler_buchung(b: dict[str, Any]) -> str | None:
    """Sammelhändler einer Buchung (Einkauf oder Erstattung), sonst None – ohne Kreditkarten-Abrechnungen u. ä."""
    text = text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")
    if NICHT_EINKAUF.search(text):
        return None
    return haendler_von(text)


# ---------------------------------------------------------------- Warengruppe → Kategorie

def standard_kategorie(warengruppe: Any) -> str | None:
    g = wg_norm(warengruppe)
    if not g:
        return None
    for name, kat in WARENGRUPPEN_STANDARD.items():
        if wg_norm(name) == g:
            return kat
    return UNBEKANNT


def kategorie_fuer(artikel: Any, warengruppe: Any, eigene: list[dict[str, Any]] | None) -> str | None:
    """Kategorie eines Artikels: eigene Zuordnung mit passendem Stichwort → eigene der Warengruppe → Standard."""
    g = wg_norm(warengruppe)
    a = " ".join(text_norm(artikel).split())
    passend = [e for e in eigene or [] if isinstance(e, dict) and wg_norm(e.get("warengruppe")) == g]
    for e in passend:
        woerter = stichwoerter(e.get("stichwoerter"))
        if woerter and any(w in a for w in woerter):
            return _kat_sauber(e.get("kategorie"))
    for e in passend:
        if not stichwoerter(e.get("stichwoerter")):
            return _kat_sauber(e.get("kategorie"))
    return standard_kategorie(warengruppe)


def kategorie_info(info: dict[str, Any], eigene: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Kategorie einer zugeordneten Buchung aus ihren Artikeln (posten: [{a, g, w}]): die mit dem größten Betrag."""
    gewicht: dict[str, float] = {}
    gruppe: dict[str, dict[str, float]] = {}
    for p in info.get("posten") or []:
        kat = kategorie_fuer(p.get("a"), p.get("g"), eigene)
        if not kat:
            continue
        w = max(abs(_zahl(p.get("w")) or 0.0), 0.01)
        gewicht[kat] = gewicht.get(kat, 0.0) + w
        g = str(p.get("g") or "")
        gruppe.setdefault(kat, {})[g] = gruppe.setdefault(kat, {}).get(g, 0.0) + w
    if not gewicht:
        gruppen = [str(p.get("g") or "") for p in info.get("posten") or [] if p.get("g")]
        return {"kategorie": None, "warengruppe": gruppen[0] if gruppen else "", "anteil": None}
    kat = max(gewicht, key=lambda k: gewicht[k])  # bei Gleichstand der erste Artikel (dict behält die Reihenfolge)
    summe = sum(gewicht.values())
    wg = max(gruppe[kat], key=lambda g: gruppe[kat][g])
    return {"kategorie": kat, "warengruppe": wg, "anteil": round(gewicht[kat] / summe, 2) if summe else None,
            "kategorien": len(gewicht)}


# ---------------------------------------------------------------- Zeilen der Bestellliste

def zeilen_lesen(zeilen: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Zeilen der Bestellliste für die Zuordnung: nur Sammelhändler, mit Preis und Datum."""
    aus: list[dict[str, Any]] = []
    for n, r in enumerate(zeilen or []):
        if not isinstance(r, dict):
            continue
        schluessel = haendler_von(r.get("s"))
        preis = _zahl(r.get("p"))
        datum = _datum(r.get("d"))
        if not schluessel or preis is None or not datum:
            continue
        nr = " ".join(str(r.get("o") or "").split())
        if re.match(r"(?i)^(abo|vertrag)\b", nr):
            nr = ""
        eb = _zahl(r.get("eb"))
        storniert = bool(r.get("x"))
        erstattung = 0.0 if storniert else (eb if eb is not None else (preis if r.get("e") else 0.0))
        rid = r.get("i")
        aus.append({
            "id": str(rid) if rid not in (None, "") else f"z{n}", "haendler": schluessel,
            "shop": " ".join(str(r.get("s") or "").split())[:60], "nr": nr, "datum": datum,
            "artikel": " ".join(str(r.get("a") or "").split())[:160], "preis": round(preis, 2),
            "g": " ".join(str(r.get("g") or "").split())[:60], "storniert": storniert,
            "ruecklaeufig": bool(storniert or r.get("r") or r.get("k") or r.get("e") or eb is not None),
            "erstattung": round(erstattung, 2),
        })
    return aus


def _kombis(zeilen: list[dict[str, Any]], ziel: float, wert: Any) -> list[tuple[dict[str, Any], ...]]:
    """Teilmengen der Zeilen, deren Summe genau den Betrag ergibt (auf den Cent) – die mit den wenigsten Zeilen."""
    if not zeilen or ziel <= 0:
        return []
    cent = round(ziel * 100)
    werte = [round(wert(z) * 100) for z in zeilen]
    n = len(zeilen)
    groessen = range(1, n + 1) if n <= MAX_KOMBI else (1, 2)
    for k in groessen:
        treffer = [tuple(zeilen[i] for i in c) for c in itertools.combinations(range(n), k)
                   if abs(sum(werte[i] for i in c) - cent) <= 1]
        if treffer:
            return treffer
    if n > MAX_KOMBI and abs(sum(werte) - cent) <= 1:
        return [tuple(zeilen)]
    return []


def _preis(z: dict[str, Any]) -> float:
    return z["preis"]


def _erstattung(z: dict[str, Any]) -> float:
    return z["erstattung"] or z["preis"]


def _info(zeilen: list[dict[str, Any]] | tuple[dict[str, Any], ...], art: str, erstattung: bool) -> dict[str, Any]:
    erste = zeilen[0]
    artikel: list[str] = []
    for z in zeilen:
        if z["artikel"] and z["artikel"] not in artikel and z["g"] != "Versand & Gebühren":
            artikel.append(z["artikel"])
    nummern = sorted({z["nr"] for z in zeilen if z["nr"]})
    return {
        "haendler": erste["haendler"], "shop": erste["shop"], "nr": nummern[0] if len(nummern) == 1 else
        (", ".join(nummern[:3]) if nummern else ""), "datum": min(z["datum"] for z in zeilen),
        "artikel": artikel[:MAX_ARTIKEL], "mehr": max(0, len(artikel) - MAX_ARTIKEL), "art": art,
        "zeilen": [z["id"] for z in zeilen],
        # Artikel mit Warengruppe und Betrag – daraus wird die Kategorie bestimmt (auch später mit geänderter
        # Zuordnung der Warengruppen, wenn die Bestellliste gerade nicht erreichbar ist)
        "posten": [{"a": z["artikel"][:120], "g": z["g"], "w": _erstattung(z) if erstattung else z["preis"]}
                   for z in zeilen],
    }


# ---------------------------------------------------------------- Zuordnung

def nummern_im_text(b: dict[str, Any]) -> list[str]:
    """Bestellnummern (Amazon) im Verwendungszweck bzw. in der Gegenpartei einer Buchung, D01-… groß geschrieben."""
    return [nr.upper() for nr in AMAZON_NR.findall(b.get("zweck") or "") + AMAZON_NR.findall(b.get("gegenpartei") or "")]


def ist_beitrag(b: dict[str, Any]) -> bool:
    """Mitgliedsbeitrag laut Buchungstext (kein Einkauf)."""
    return bool(MITGLIEDSBEITRAG.search(text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")))


def zuordnen(buchungen: list[dict[str, Any]], zeilen: list[dict[str, Any]] | None,
             eigene: list[dict[str, Any]] | None = None,
             unbekannt: dict[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """uid → Zuordnung {haendler, shop, nr, datum, artikel, mehr, art, zeilen, posten} für Buchungen von
    Sammelhändlern und ihre Umbuchungen. ``buchungen`` sind vorbereitete Buchungen (uid, datum, betrag, konto,
    gegenpartei, zweck, _umbuchung); ``eigene`` die eigene Zuordnung der Warengruppen (für mehrdeutige Fälle).

    Ab 1.32.0: Steht eine Bestellnummer im Verwendungszweck, gilt nur sie – fehlt sie in der Bestellliste (z. B. eine
    Bestellung aus einem anderen Amazon-Konto), wird die Buchung nicht über Betrag und Datum einem fremden Artikel
    zugeordnet; ``unbekannt`` (falls übergeben) bekommt dann uid → Nummer. Mitgliedsbeiträge (``ist_beitrag``) bekommen
    nie einen Artikel."""
    liste = zeilen_lesen(zeilen)
    if not liste:
        return {}
    bestellungen: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for z in liste:
        bestellungen.setdefault((z["haendler"], z["nr"] or f"{z['datum']}|ohne Nummer|{z['shop']}"), []).append(z)
    nach_nr = {k: v for k, v in bestellungen.items() if v[0]["nr"]}
    je_haendler: dict[str, list[tuple[str, list[dict[str, Any]]]]] = {}
    for (h, _k), zs in bestellungen.items():
        je_haendler.setdefault(h, []).append((min(z["datum"] for z in zs), zs))
    nummern_je_haendler: dict[str, list[str]] = {}
    for (h, nr) in nach_nr:
        if h != "amazon" and len(nr) >= 5:
            nummern_je_haendler.setdefault(h, []).append(nr)

    kandidaten: list[tuple[dict[str, Any], str, str]] = []
    for b in buchungen:
        if not b.get("betrag"):
            continue
        schluessel = haendler_buchung(b)
        if schluessel and schluessel in je_haendler:
            kandidaten.append((b, schluessel, text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")))
    kandidaten.sort(key=lambda k: (k[0]["datum"], k[0].get("uid") or ""))

    aus: dict[str, dict[str, Any]] = {}
    benutzt_ab: set[str] = set()  # Zeilen, die schon eine Abbuchung bezahlt hat
    benutzt_er: set[str] = set()  # Zeilen, die schon eine Erstattung zurückgezahlt hat

    def merken(b: dict[str, Any], gewaehlt: tuple[dict[str, Any], ...] | list[dict[str, Any]]) -> None:
        if b.get("_umbuchung"):
            return  # Umbuchungen derselben Zahlung dürfen dieselben Artikel tragen
        (benutzt_ab if b["betrag"] < 0 else benutzt_er).update(z["id"] for z in gewaehlt)

    # 1. Bestellnummer im Verwendungszweck
    nur_nummer: set[str] = set()  # Buchungen mit Nummer oder Beitrag: nicht über den Betrag zuordnen (ab 1.32.0)
    for b, h, text in kandidaten:
        if h == "amazon":
            nummern = nummern_im_text(b)
            if nummern or ist_beitrag(b):
                nur_nummer.add(b["uid"])
            if nummern and not any(nach_nr.get((h, nr)) for nr in nummern) and unbekannt is not None:
                unbekannt[b["uid"]] = nummern[0]
        else:
            nummern = [nr for nr in nummern_je_haendler.get(h, []) if text_norm(nr) in text]
        for nr in nummern:
            zs = nach_nr.get((h, nr))
            if not zs:
                continue
            if b["betrag"] < 0:
                frei = [z for z in zs if not z["storniert"] and z["id"] not in benutzt_ab]
                treffer = _kombis(frei, -b["betrag"], _preis)
                gewaehlt = list(treffer[0]) if treffer else ([z for z in zs if not z["storniert"]] or zs)
            else:
                frei = [z for z in zs if z["ruecklaeufig"] and z["id"] not in benutzt_er]
                treffer = _kombis(frei, b["betrag"], _erstattung)
                gewaehlt = list(treffer[0]) if treffer else ([z for z in zs if z["ruecklaeufig"]] or zs)
            if treffer:
                merken(b, gewaehlt)
            aus[b["uid"]] = _info(gewaehlt, "nummer", b["betrag"] > 0)
            break

    # 2. Betrag und Datum (Kreditkarte, PayPal, Lastschrift ohne Nummer) – nur echte Zahlungen
    for b, h, _text in kandidaten:
        if b["uid"] in aus or b.get("_umbuchung") or b["uid"] in nur_nummer:
            continue
        abbuchung = b["betrag"] < 0
        von, bis = FENSTER_ABBUCHUNG if abbuchung else FENSTER_ERSTATTUNG
        treffer: list[tuple[int, str, tuple[dict[str, Any], ...]]] = []
        for datum, zs in je_haendler.get(h, []):
            abstand = tage(datum, b["datum"])
            if not von <= abstand <= bis:
                continue
            if abbuchung:
                frei = [z for z in zs if not z["storniert"] and z["id"] not in benutzt_ab]
                kombis = _kombis(frei, -b["betrag"], _preis)
            else:
                frei = [z for z in zs if z["ruecklaeufig"] and z["id"] not in benutzt_er]
                kombis = _kombis(frei, b["betrag"], _erstattung)
            treffer.extend((abs(abstand), datum, k) for k in kombis)
        if not treffer:
            continue
        treffer.sort(key=lambda t: (t[0], t[1]))
        naechste = [t for t in treffer if t[0] == treffer[0][0]]
        kategorien = {kategorie_info(_info(t[2], "betrag", not abbuchung), eigene)["kategorie"] for t in naechste}
        if len(kategorien) > 1:
            continue  # mehrdeutig: gleich nah, aber unterschiedliche Artikel – lieber keine Zuordnung
        gewaehlt = naechste[0][2]
        merken(b, gewaehlt)
        aus[b["uid"]] = _info(gewaehlt, "betrag", not abbuchung)

    # 3. Umbuchungen derselben Zahlung (PayPal: Abbuchung bei der Bank, Aufladung im PayPal-Konto)
    echte = [(b, aus[b["uid"]]) for b in buchungen if b["uid"] in aus and not b.get("_umbuchung")]
    for b in buchungen:
        if b["uid"] in aus or not b.get("_umbuchung") or not b.get("betrag"):
            continue
        text = text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")
        h = haendler_buchung(b)
        aufladung = not h and bool(AUFLADUNG.search(text))
        if not h and not aufladung:
            continue
        betrag = abs(b["betrag"])
        passend = []
        for x, info in echte:
            if abs(abs(x["betrag"]) - betrag) >= 0.005 or (h and info["haendler"] != h):
                continue
            if aufladung and x.get("konto") != b.get("konto"):
                continue  # die Aufladung gehört zur Zahlung im selben PayPal-Konto
            abstand = abs(tage(x["datum"], b["datum"]))
            if abstand <= FENSTER_PAAR:
                passend.append((abstand, x["datum"], info))
        if passend:
            passend.sort(key=lambda t: (t[0], t[1]))
            aus[b["uid"]] = {**passend[0][2], "art": "paar"}
    return aus


def fg_kategorie(b: dict[str, Any]) -> str | None:
    """Kategorie, die Finanzguru der Buchung gegeben hat (Haupt/Unter), sonst None."""
    haupt = str(b.get("haupt") or "").strip()
    if not haupt:
        return None
    return f"{haupt}/{str(b.get('unter') or '').strip() or haupt}"


def unzuverlaessig(buchungen: list[dict[str, Any]], kategorien: dict[str, str | None]
                   ) -> dict[tuple[str, str], dict[str, int]]:
    """(Händler, Finanzguru-Kategorie) → {passend, geprueft}, wo Finanzguru bei den zugeordneten Buchungen meist nicht
    zur Bestellung passt (mindestens 5 geprüft, weniger als die Hälfte passend) – dann gilt die Finanzguru-Kategorie
    bei den übrigen Buchungen dieses Händlers nicht (z. B. alles „Haustiere/Aquarium“ bei Amazon).
    ``kategorien``: uid → Kategorie aus der Bestellung."""
    zaehler: dict[tuple[str, str], list[int]] = {}
    for b in buchungen:
        kat = kategorien.get(b["uid"])
        fg = fg_kategorie(b)
        h = b.get("_shop")
        if not kat or not fg or not h or b.get("_umbuchung"):
            continue
        z = zaehler.setdefault((h, fg), [0, 0])
        z[1] += 1
        if kat_norm(fg) == kat_norm(kat):
            z[0] += 1
    return {k: {"passend": p, "geprueft": n} for k, (p, n) in zaehler.items()
            if n >= MINDEST_GEPRUEFT and p / n < 0.5}


# ---------------------------------------------------------------- Zuordnung der Warengruppen (eigene Angaben)

def warengruppe_setzen(eigene: list[dict[str, Any]], warengruppe: str, kategorie: str | None,
                       stichwoerter_text: str | None, loeschen: bool) -> list[dict[str, Any]]:
    """Eigene Zuordnung ändern: ohne Stichwörter die Kategorie der ganzen Warengruppe, mit Stichwörtern eine Regel
    für Artikel mit diesen Wörtern. ``loeschen`` entfernt den Eintrag (die Warengruppe gilt dann wieder wie
    vorgegeben). Eine leere Kategorie heißt: keine Kategorie aus der Bestellung (Finanzguru bleibt)."""
    g = wg_norm(warengruppe)
    woerter = stichwoerter(stichwoerter_text)
    schluessel = (g, tuple(sorted(woerter)))
    neu = [e for e in eigene or [] if isinstance(e, dict)
           and (wg_norm(e.get("warengruppe")), tuple(sorted(stichwoerter(e.get("stichwoerter"))))) != schluessel]
    if not loeschen:
        eintrag: dict[str, Any] = {"warengruppe": " ".join(str(warengruppe).split()),
                                   "kategorie": _kat_sauber(kategorie) or ""}
        if woerter:
            eintrag["stichwoerter"] = ", ".join(woerter)
        neu.append(eintrag)
    return neu


def warengruppen_tabelle(eigene: list[dict[str, Any]] | None, vorhanden: dict[str, dict[str, Any]]
                         ) -> list[dict[str, Any]]:
    """Für die Karte: jede Warengruppe (Standard und aus der Bestellliste) mit Kategorie, Standard, eigenen Regeln
    mit Stichwörtern und Anzahl bzw. Summe der zugeordneten Buchungen (``vorhanden``: Warengruppe → {anzahl, summe})."""
    namen: list[str] = []
    for name in [*WARENGRUPPEN_STANDARD, *vorhanden, *[str(e.get("warengruppe") or "") for e in eigene or []]]:
        if name and wg_norm(name) not in {wg_norm(n) for n in namen}:
            namen.append(name)
    aus = []
    for name in namen:
        g = wg_norm(name)
        eintraege = [e for e in eigene or [] if isinstance(e, dict) and wg_norm(e.get("warengruppe")) == g]
        ganz = next((e for e in eintraege if not stichwoerter(e.get("stichwoerter"))), None)
        standard = standard_kategorie(name)
        zahlen = next((v for k, v in vorhanden.items() if wg_norm(k) == g), {})
        aus.append({
            "warengruppe": name, "standard": standard,
            "kategorie": (_kat_sauber(ganz.get("kategorie")) if ganz else standard),
            "eigen": ganz is not None,
            "regeln": [{"stichwoerter": e.get("stichwoerter") or "", "kategorie": _kat_sauber(e.get("kategorie"))}
                       for e in eintraege if stichwoerter(e.get("stichwoerter"))],
            "anzahl": int(zahlen.get("anzahl") or 0), "summe": round(float(zahlen.get("summe") or 0.0), 2),
        })
    aus.sort(key=lambda x: (-x["anzahl"], x["warengruppe"].lower()))
    return aus
