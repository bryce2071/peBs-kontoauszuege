"""Buchungen einordnen: Kategorie, Händler, Umbuchung, Sparen, Bargeld, Gebühren, Steuer-Bezug.

Reihenfolge der Kategorie: eigene Zuordnung der Buchung → eigene Regel → Finanzguru → eingebaute Stichwörter.
"""

from __future__ import annotations

import re
from typing import Any

from .finanzguru import KRYPTO
from .hilfen import name_norm, text_norm, zweck_norm

# (Muster auf Gegenpartei + Verwendungszweck, Hauptkategorie, Unterkategorie, Richtung „ein“/„aus“/None)
REGELN: tuple[tuple[str, str, str, str | None], ...] = (
    (r"gehalt|\blohn\b|bezuege|besoldung|entgeltabrechnung|verguetung", "Einnahmen", "Gehalt", "ein"),
    (r"kindergeld|familienkasse", "Einnahmen", "Kindergeld", "ein"),
    (r"\brente\b|rentenzahlung|rentenversicherung", "Einnahmen", "Rente", "ein"),
    (r"finanzamt|steuererstattung|einkommensteuer", "Einnahmen", "Steuererstattung", "ein"),
    (r"zinsen|dividende|ertragsgutschrift|ausschuettung|zinsgutschrift", "Einnahmen", "Zinsen & Erträge", "ein"),
    (r"erstattung|rueckerstattung|retoure|refund|rueckzahlung|gutschrift|storno", "Einnahmen", "Erstattungen", "ein"),
    (r"einspeis|netzbetreiber.*verguetung", "Einnahmen", "Einspeisung", "ein"),
    (r"miete|mieteinnahme", "Einnahmen", "Miete", "ein"),
    (r"strom|stadtwerke|enbw|e\.on|\beon\b|vattenfall|octopus|ostrom|tibber|naturstrom|lichtblick|yello|"
     r"eprimo|energieversorg", "Wohnen", "Strom & Gas", "aus"),
    (r"\bgas\b|erdgas|fluessiggas|heizoel|pellets", "Wohnen", "Strom & Gas", "aus"),
    (r"wasser|abwasser|gemeindewerke|zweckverband", "Wohnen", "Wasser", "aus"),
    (r"grundsteuer", "Wohnen", "Grundsteuer", "aus"),
    (r"abfall|muell|entsorgung", "Wohnen", "Abfall", "aus"),
    (r"rundfunk|ard zdf|beitragsservice", "Wohnen", "Rundfunkbeitrag", "aus"),
    (r"telekom|vodafone|\b1&1\b|1und1|\bo2\b|telefonica|congstar|freenet|unitymedia|\bdsl\b|glasfaser|"
     r"internet|mobilfunk|klarmobil|aldi talk|fraenk|blau\.de|netcologne|m-net|ewe tel", "Wohnen",
     "Internet & Telefon", "aus"),
    (r"miete\b|hausverwaltung|wohnungsbau|nebenkosten", "Wohnen", "Miete & Nebenkosten", "aus"),
    (r"darlehen|kredit|tilgung|annuitaet|baufinanz", "Wohnen", "Kredit & Darlehen", "aus"),
    (r"bauspar|\bbhw\b|schwaebisch hall|\blbs\b|wuestenrot|debeka bausparkasse", "Sparen", "Bausparen", None),
    (r"schornsteinfeger|kaminfeger|handwerk|sanitaer|heizungsbau|elektriker|elektrotechnik|dachdecker|maler|"
     r"schreiner|tischler|installateur|fliesen|zimmerei|glaserei|rolllaeden|klempner|heizungswartung|kundendienst",
     "Wohnen", "Handwerker", "aus"),
    (r"ikea|moebel|hornbach|\bobi\b|bauhaus|toom|hagebau|globus baumarkt|porta|xxxlutz|roller|poco|jysk",
     "Wohnen", "Haus & Garten", "aus"),
    (r"versicherung|allianz|\baxa\b|\bhuk\b|\bergo\b|debeka|generali|r\+v|signal iduna|\bdevk\b|gothaer|zurich|"
     r"\blvm\b|\bwgv\b|provinzial|barmenia|hansemerkur|hanse merkur|\barag\b|roland rechtsschutz|cosmos direkt|"
     r"wuerttembergische|continentale|alte leipziger|nuernberger|stuttgarter|\bvhv\b|adcuram|check24 versicherung",
     "Versicherungen", "Versicherungen", "aus"),
    (r"krankenkasse|\baok\b|\btk\b|techniker krankenkasse|barmer|\bdak\b|\bikk\b|\bbkk\b|knappschaft",
     "Versicherungen", "Krankenkasse", "aus"),
    (r"\baral\b|\bshell\b|\besso\b|\bjet\b|totalenergies|\btotal\b|tankstelle|\bagip\b|\bavia\b|star tank|\bomv\b|"
     r"\beni\b|hem tankstelle|raiffeisen tank", "Mobilität", "Tanken", "aus"),
    (r"ladestrom|ionity|enbw mobility|ladepark|chargepoint|plugsurfing|\belli\b|maingau|tesla supercharger|"
     r"ladeso|ewe go|allego|fastned|aral pulse", "Mobilität", "Laden", "aus"),
    (r"deutsche bahn|db vertrieb|\bbahn\b|\bkvv\b|\bvvs\b|\bvrn\b|deutschlandticket|flixbus|nahverkehr",
     "Mobilität", "Bahn & Bus", "aus"),
    (r"kraftfahrzeugsteuer|kfz-steuer|kfz steuer", "Mobilität", "Kfz-Steuer", "aus"),
    (r"leasing|mobility.*financ|bank.*leasing|santander consumer|ald automotive|leaseplan|ayvens", "Mobilität",
     "Leasing", "aus"),
    (r"werkstatt|\batu\b|reifen|\btuev\b|\bdekra\b|\bgtue\b|autohaus|kfz-service", "Mobilität", "Werkstatt & TÜV",
     "aus"),
    (r"parken|parkhaus|easypark|parkster|paybyphone|apcoa|contipark", "Mobilität", "Parken", "aus"),
    (r"\brewe\b|edeka|\baldi\b|\blidl\b|netto|\bpenny\b|kaufland|\bnorma\b|globus|tegut|metzgerei|baeckerei|"
     r"backhaus|\bdenns\b|alnatura|hit markt|marktkauf|e center|wasgau|backshop|feneberg", "Lebensmittel",
     "Supermarkt", "aus"),
    (r"dm-drogerie|dm drogerie|\bdm\b|rossmann|mueller drogerie|budni", "Gesundheit & Drogerie", "Drogerie", "aus"),
    (r"apotheke|arzt|zahnarzt|praxis|klinik|krankenhaus|physiotherap|heilpraktiker|optik|fielmann|apollo optik|"
     r"hoergeraet|labor", "Gesundheit & Drogerie", "Gesundheit", "aus"),
    (r"netflix|spotify|disney|\bdazn\b|\bsky\b|prime video|amazon prime|youtube|audible|deezer|rtl\+|\bjoyn\b|"
     r"waipu|apple music|paramount|wow tv|magenta tv", "Freizeit", "Streaming & Medien", "aus"),
    (r"restaurant|pizzeria|mcdonald|burger king|lieferando|wolt|\bcafe\b|gaststaette|imbiss|kfc|subway|"
     r"starbucks|vapiano|biergarten", "Freizeit", "Essen gehen", "aus"),
    (r"fitness|mcfit|clever fit|urban sports|sportverein|turnverein|\btsv\b|\bsv\b|schwimmbad|therme",
     "Freizeit", "Sport", "aus"),
    (r"booking\.com|airbnb|hotel|lufthansa|ryanair|eurowings|condor|\btui\b|expedia|ferienwohnung|check24 reise",
     "Freizeit", "Reisen", "aus"),
    (r"amazon|zalando|\botto\b|ebay|mediamarkt|media markt|saturn|about you|h&m|c&a|decathlon|tchibo|temu|"
     r"shein|galeria|thalia|kaufhof|bonprix|lidl online|cyberport|alternate|notebooksbilliger|conrad",
     "Shopping", "Online & Handel", "aus"),
    (r"kita|kindertagesstaette|kindergarten|krippe|\bhort\b|tagesmutter|tagesvater|kinderbetreuung|elternbeitrag|"
     r"kernzeit|ganztagsbetreuung", "Kinder & Bildung", "Kinderbetreuung", "aus"),
    (r"schule|musikschule|nachhilfe|volkshochschule|\bvhs\b|universitaet|hochschule|studien", "Kinder & Bildung",
     "Bildung", "aus"),
    (r"taschengeld", "Kinder & Bildung", "Taschengeld", "aus"),
    (r"sparplan|depot|wertpapier|\betf\b|tagesgeld|festgeld|trade republic|scalable|comdirect|consorsbank|"
     r"flatex|smartbroker|onvista|union investment|deka|fondsdepot", "Sparen", "Geldanlage", None),
    (r"finanzamt|bundeskasse|steuerverwaltung|landeshauptkasse", "Steuern & Abgaben", "Steuern", "aus"),
    (r"stadtkasse|gemeindekasse|gemeinde |stadtverwaltung|landratsamt|buergerbuero", "Steuern & Abgaben",
     "Gemeinde & Ämter", "aus"),
    (r"spende|zuwendung|unicef|rotes kreuz|\bdrk\b|caritas|diakonie|misereor|brot fuer die welt|"
     r"aerzte ohne grenzen|greenpeace|\bwwf\b|\bnabu\b|sos-kinderdorf|welthungerhilfe|bethel|kollekte",
     "Spenden & Mitgliedschaften", "Spenden", "aus"),
    (r"\badac\b|gewerkschaft|mitgliedsbeitrag|vereinsbeitrag|jahresbeitrag verein", "Spenden & Mitgliedschaften",
     "Mitgliedschaften", "aus"),
    (r"google storage|google one|google \*|microsoft|office 365|apple\.com|icloud|dropbox|adobe|github|openai|"
     r"anthropic|claude\.ai|chatgpt|nabu casa|home assistant|1password|enpass|proton|ionos|strato|hetzner|"
     r"all-inkl|netcup|synology", "Freizeit", "Software & Cloud", "aus"),
)
_REGELN = tuple((re.compile(m), h, u, r) for m, h, u, r in REGELN)

UMBUCHUNG = re.compile(r"umbuchung|uebertrag|kontouebertrag|eigene[sn]? konto|eigenueberweisung|"
                       r"kreditkartenabrechnung|abrechnung kreditkarte|ausgleich kreditkarte", re.I)
BARGELD = re.compile(r"geldautomat|bargeldauszahlung|bargeld|auszahlung atm|\batm\b|cash", re.I)
GEBUEHR = re.compile(r"entgelt|kontofuehrung|kontofuhrung|gebuehr|sollzins|dispozins|ueberziehungszins|"
                     r"auslandseinsatz|kartenpreis|jahrespreis karte|abschluss.*zins|rechnungsabschluss|preis fuer",
                     re.I)
RUECKLASTSCHRIFT = re.compile(r"ruecklastschrift|rueckbelastung|rueckgabe|lastschriftrueckgabe|retoure lastschrift|"
                              r"widerspruch|storno lastschrift|ruecklast|nicht eingeloest|mangels deckung", re.I)
PAYPAL = re.compile(r"paypal", re.I)
PAYPAL_HAENDLER = re.compile(r"(?:ihr einkauf bei|einkauf bei|zahlung an)\s+([^,/]+)", re.I)

# Steuerlich interessant (Stichwörter; das Finanzamt entscheidet im Einzelfall)
STEUER: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("kinderbetreuung", re.compile(r"kita|kindertagesstaette|kindergarten|krippe|\bhort\b|tagesmutter|tagesvater|"
                                   r"kinderbetreuung|elternbeitrag|kernzeit|ganztagsbetreuung|betreuungsgebuehr")),
    ("handwerker", re.compile(r"schornsteinfeger|kaminfeger|handwerk|sanitaer|heizungsbau|elektriker|elektrotechnik|"
                              r"dachdecker|maler|schreiner|tischler|installateur|fliesen|zimmerei|glaserei|rolllaeden|"
                              r"klempner|heizungswartung|wartung heizung|kundendienst|garagentor|reparatur")),
    ("haushaltsnah", re.compile(r"reinigung|putzhilfe|gebaeudereinigung|fensterputz|gaertner|gartenpflege|"
                                r"gartenbau|hausmeister|winterdienst|treppenhaus|pflegedienst|haushaltshilfe|"
                                r"umzugsunternehmen|schaedlingsbekaempfung")),
    ("spende", re.compile(r"spende|zuwendung|unicef|rotes kreuz|\bdrk\b|caritas|diakonie|misereor|brot fuer die welt|"
                          r"aerzte ohne grenzen|greenpeace|\bwwf\b|\bnabu\b|sos-kinderdorf|welthungerhilfe|bethel|"
                          r"kollekte")),
    ("krankheit", re.compile(r"apotheke|zahnarzt|arztpraxis|\barzt\b|klinik|krankenhaus|physiotherap|heilpraktiker|"
                             r"optik|fielmann|brille|hoergeraet|zuzahlung|kieferorthop")),
    ("kirchensteuer", re.compile(r"kirchensteuer|kirchgeld")),
)


def suchtext(b: dict[str, Any]) -> str:
    return text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")


def haendler(b: dict[str, Any]) -> str:
    """Gegenpartei für Vergleiche; bei PayPal der Händler aus dem Verwendungszweck."""
    gp = b.get("gegenpartei") or ""
    if PAYPAL.search(gp):
        m = PAYPAL_HAENDLER.search(b.get("zweck") or "")
        if m and name_norm(m.group(1)):
            return name_norm(m.group(1))
    n = name_norm(gp)
    if n and len(n) >= 3:
        return n
    return zweck_norm(b.get("zweck"), 3)


def anzeigename(b: dict[str, Any]) -> str:
    gp = (b.get("gegenpartei") or "").strip()
    if PAYPAL.search(gp):
        m = PAYPAL_HAENDLER.search(b.get("zweck") or "")
        if m:
            return f"{m.group(1).strip()[:50]} (PayPal)"
    if gp:
        return gp[:60]
    z = re.sub(r"\S*\d\S*", " ", str(b.get("zweck") or ""))
    z = re.sub(r"\s+", " ", z).strip(" ,.;:-/")
    return " ".join(z.split()[:5])[:50] or "Unbekannt"


def ist_bargeld(b: dict[str, Any]) -> bool:
    art = text_norm(b.get("umsatzart"))
    return "bar" in art or bool(BARGELD.search(suchtext(b)) and b["betrag"] < 0 and "karte" not in art)


def ist_gebuehr(b: dict[str, Any]) -> bool:
    if b["betrag"] >= 0:
        return False
    t = suchtext(b)
    return bool(GEBUEHR.search(t)) and not re.search(r"versicherung|rundfunk|kita|schule|verein|elternbeitrag", t)


def ist_ruecklastschrift(b: dict[str, Any]) -> bool:
    return bool(RUECKLASTSCHRIFT.search(suchtext(b) + " " + text_norm(b.get("umsatzart"))))


def ist_umbuchung(b: dict[str, Any], eigene: set[str]) -> bool:
    if b.get("umbuchung"):
        return True
    if b.get("gegen_kennung") and b["gegen_kennung"] in eigene:
        return True
    return bool(UMBUCHUNG.search(suchtext(b)))


def steuer_art(b: dict[str, Any]) -> str | None:
    t = suchtext(b)
    for name, muster in STEUER:
        if muster.search(t):
            return name
    return None


def _passt(regel: dict[str, Any], b: dict[str, Any], t: str) -> bool:
    text = text_norm(regel.get("text"))
    if not text or text not in t:
        return False
    richtung = regel.get("richtung")
    return not richtung or (richtung == "ein") == (b["betrag"] > 0)


def einordnen(b: dict[str, Any], eigene_regeln: list[dict[str, Any]] | None = None,
              anpassung: dict[str, Any] | None = None) -> dict[str, str]:
    """Kategorie einer Buchung mit Quelle: eigen, regel, finanzguru, peBs."""
    if anpassung and anpassung.get("kategorie"):
        haupt, _, unter = str(anpassung["kategorie"]).partition("/")
        return {"haupt": haupt.strip(), "unter": unter.strip() or haupt.strip(), "quelle": "eigen"}
    t = suchtext(b)
    for r in eigene_regeln or []:
        if _passt(r, b, t):
            haupt, _, unter = str(r.get("kategorie") or "Sonstiges").partition("/")
            return {"haupt": haupt.strip(), "unter": unter.strip() or haupt.strip(), "quelle": "regel"}
    if b.get("haupt") and text_norm(b["haupt"]) not in ("sonstiges", "unkategorisiert", "keine kategorie"):
        return {"haupt": b["haupt"], "unter": b.get("unter") or b["haupt"], "quelle": "finanzguru"}
    richtung = "ein" if b["betrag"] > 0 else "aus"
    if ist_bargeld(b):
        return {"haupt": "Bargeld", "unter": "Bargeld", "quelle": "peBs"}
    if ist_gebuehr(b):
        return {"haupt": "Bankgebühren", "unter": "Entgelte & Zinsen", "quelle": "peBs"}
    if KRYPTO.search(t):
        return {"haupt": "Sparen", "unter": "Krypto", "quelle": "peBs"}
    for muster, haupt, unter, r in _REGELN:
        if (r is None or r == richtung) and muster.search(t):
            return {"haupt": haupt, "unter": unter, "quelle": "peBs"}
    if b.get("haupt"):
        return {"haupt": b["haupt"], "unter": b.get("unter") or b["haupt"], "quelle": "finanzguru"}
    return {"haupt": "Sonstige Einnahmen" if richtung == "ein" else "Sonstiges", "unter": "Sonstiges", "quelle": "peBs"}


def ist_sparen(kat: dict[str, str], b: dict[str, Any]) -> bool:
    k = text_norm(f"{kat.get('haupt')} {kat.get('unter')}")
    if re.search(r"spar|anlage|invest|depot|wertpapier|krypto|vermoegen|altersvorsorge|bauspar", k):
        return True
    return bool(KRYPTO.search(suchtext(b))) and b["betrag"] < 0


def konto_typ(name: str) -> str:
    n = text_norm(name)
    if re.search(r"paypal", n):
        return "PayPal"
    if re.search(r"kredit ?karte|visa|mastercard|amex|american express", n):
        return "Kreditkarte"
    if re.search(r"tagesgeld|sparkonto|spar|festgeld|geldmarkt|extra konto|extrakonto", n):
        return "Tagesgeld"
    if re.search(r"depot|wertpapier|broker", n):
        return "Depot"
    if re.search(r"bauspar", n):
        return "Bausparen"
    if re.search(r"darlehen|kredit|finanzierung", n):
        return "Kredit"
    return "Girokonto"
