"""Buchungen einordnen: Kategorie, Händler, Umbuchung, Sparen, Bargeld, Gebühren, Steuer-Bezug.

Reihenfolge der Kategorie: eigene Zuordnung der Buchung → Bestellung aus peBs Bestellliste (Amazon & Co., setzt
gesamt.bestellungen_anwenden) → eigene Regel → Finanzguru → eingebaute Stichwörter.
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
# Bankentgelte: nur mit Bank als Gegenpartei (oder ohne) und typischem Text – „Entgelt“ steht auch auf Rechnungen
GEBUEHR = re.compile(r"kontofuehrung|kontofuhrung|kontogebuehr|sollzins|dispozins|ueberziehungszins|auslandseinsatz|"
                     r"kartenpreis|jahrespreis|jahresgebuehr|rechnungsabschluss|abschluss.*zins|entgelt fuer|"
                     r"entgelt kontof|preis fuer (?:buchung|konto|karte)|buchungspreis|postenentgelt|kartengebuehr|"
                     r"fremdwaehrung", re.I)
BANK = re.compile(r"bank|sparkasse|spk|volksbank|voba|vrb|raiffeisen|sparda|easybank|barclays|\bdkb\b|\bing\b|"
                  r"comdirect|postbank|commerzbank|targo|santander|consors|\bn26\b|revolut|\blbb\b|hypovereins|"
                  r"unicredit|bw-bank|bw bank|psd|\bgls\b", re.I)
# Gewinnsparen (Los = Sparanteil + Spieleinsatz) bucht die eigene Bank ab – ist aber Sparen, kein Entgelt
GEWINNSPAREN = re.compile(r"gewinnspar|gewinn-spar|sparlotterie|lotteriesparen|\bpsd sparen\b", re.I)
GEBUEHR_KAT = re.compile(r"bankgeb|kontof|kontogeb|bankentgelt|zinsen und geb|geb(?:ue|ü)hren", re.I)
ENTGELT_TEIL = re.compile(r"entgelt\s+([\d.]+,\d{2})\s*eur", re.I)
RUECKLASTSCHRIFT = re.compile(r"ruecklastschrift|rueckbelastung|rueckgabe|lastschriftrueckgabe|retoure lastschrift|"
                              r"widerspruch|storno lastschrift|ruecklast|nicht eingeloest|mangels deckung", re.I)
PAYPAL = re.compile(r"paypal", re.I)
PAYPAL_HAENDLER = re.compile(r"(?:ihr einkauf bei|einkauf bei|zahlung an)\s+([^,/]+)", re.I)
PAYPAL_PRAEFIX = re.compile(r"^paypal\s*[-:*]?\s+(?!\(?europe)(.{3,})$", re.I)
GENERISCH = re.compile(r"^(?:gutschrift|abbuchung|lastschrift|ueberweisung|überweisung|zahlung|einzahlung|"
                       r"auszahlung|dauerauftrag|buchung|sonstige)\b", re.I)
# Maskierte IBAN am Ende der Gegenpartei, z. B. „Erika Muster DE…1234“
IBAN_ENDE = re.compile(r"\s+[A-Z]{2}…\d{4}$")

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


def _paypal_haendler(b: dict[str, Any]) -> str | None:
    """Händler hinter einer PayPal-Zahlung: „PayPal Shopname“ (Finanzguru) oder „Ihr Einkauf bei …“ im Zweck."""
    gp = (b.get("gegenpartei") or "").strip()
    if not PAYPAL.search(gp):
        return None
    m = PAYPAL_PRAEFIX.match(gp)
    if m and not PAYPAL.search(m.group(1)):
        return m.group(1).strip()
    m = PAYPAL_HAENDLER.search(b.get("zweck") or "")
    if m and not PAYPAL.search(m.group(1)) and name_norm(m.group(1)):
        return m.group(1).strip()
    return None


def haendler(b: dict[str, Any]) -> str:
    """Gegenpartei für Vergleiche; bei PayPal der Händler."""
    pp = _paypal_haendler(b)
    if pp:
        return name_norm(pp)
    gp = b.get("gegenpartei") or ""
    n = name_norm(gp)
    if n and len(n) >= 3 and not GENERISCH.match(n):
        return n
    return zweck_norm(b.get("zweck"), 3) or n


def gegenpartei_schluessel(text: Any) -> str:
    """Gegenpartei für eigene Namen („für alle Buchungen von …“): ohne maskierte IBAN, klein, ohne Umlaute.

    Bewusst genau statt ähnlich: „Stadtwerke Musterstadt Strom“ und „Stadtwerke Musterstadt Gas“ bleiben getrennt.
    """
    t = IBAN_ENDE.sub("", str(text or "").strip())
    return re.sub(r"\s+", " ", text_norm(t)).strip()


def namen_setzen(namen: list[dict[str, Any]], gegenpartei: Any, name: Any) -> list[dict[str, Any]]:
    """Eigenen Namen für alle Buchungen einer Gegenpartei setzen; ohne Namen wird er entfernt. Gibt die neue Liste."""
    schluessel = gegenpartei_schluessel(gegenpartei)
    neu = [r for r in namen if gegenpartei_schluessel(r.get("gegenpartei")) != schluessel]
    name = str(name or "").strip()
    if schluessel and name:
        neu.append({"gegenpartei": IBAN_ENDE.sub("", str(gegenpartei).strip()), "name": name})
    return neu


def anzeigename(b: dict[str, Any]) -> str:
    gp = IBAN_ENDE.sub("", (b.get("gegenpartei") or "").strip())
    pp = _paypal_haendler(b)
    if pp:
        return f"{pp[:50]} (PayPal)"
    if gp and not GENERISCH.match(gp):
        return gp[:60]
    z = re.sub(r"\S*\d\S*", " ", str(b.get("zweck") or ""))
    z = re.sub(r"\s+", " ", z).strip(" ,.;:-/")
    return " ".join(z.split()[:5])[:50] or "Unbekannt"


def ist_bargeld(b: dict[str, Any]) -> bool:
    art = text_norm(b.get("umsatzart"))
    return "barentnahme" in art or "bargeld" in art or "auszahlung" in art or bool(
        BARGELD.search(suchtext(b)) and b["betrag"] < 0 and "karte" not in art)


def ist_gebuehr(b: dict[str, Any]) -> bool:
    """Bankentgelt: Abbuchung der eigenen Bank (oder ohne Gegenpartei) mit typischem Text oder Kategorie."""
    if b["betrag"] >= 0 or ist_bargeld(b) or GEWINNSPAREN.search(suchtext(b)):
        return False
    gp = text_norm(b.get("gegenpartei"))
    if gp and not BANK.search(gp):
        return False
    kat = text_norm(f"{b.get('haupt')} {b.get('unter')}")
    if GEBUEHR_KAT.search(kat) and "versicher" not in kat:
        return True
    art = text_norm(b.get("umsatzart"))
    return bool(GEBUEHR.search(suchtext(b))) or "entgelt" in art or "abschluss" in art


def gebuehr_betrag(b: dict[str, Any]) -> float:
    """Gebührenanteil einer Buchung: ganze Abbuchung bei Bankentgelt, sonst „Entgelt x,xx EUR“ im Text (Automat)."""
    if b["betrag"] >= 0:
        return 0.0
    if ist_gebuehr(b):
        return round(-b["betrag"], 2)
    m = ENTGELT_TEIL.search(b.get("zweck") or "")
    if m:
        try:
            wert = float(m.group(1).replace(".", "").replace(",", "."))
        except ValueError:
            return 0.0
        return wert if 0 < wert < -b["betrag"] else 0.0
    return 0.0


def ist_ruecklastschrift(b: dict[str, Any]) -> bool:
    return bool(RUECKLASTSCHRIFT.search(suchtext(b) + " " + text_norm(b.get("umsatzart"))))


def ist_umbuchung(b: dict[str, Any], eigene: set[str], eigene_namen: set[str] | None = None) -> bool:
    """Zwischen eigenen Konten: Finanzguru-Markierung, gleiche IBAN-Kennung, eigener Kontoname als Gegenpartei."""
    if b.get("umbuchung"):
        return True
    if b.get("gegen_kennung") and b["gegen_kennung"] in eigene:
        return True
    if eigene_namen:
        gp = name_norm(konto_name_rein(b.get("gegenpartei")), 6)
        if gp and len(gp) >= 6 and gp in eigene_namen:
            return True
    return bool(UMBUCHUNG.search(suchtext(b)))


def konto_name_rein(s: Any) -> str:
    """Gegenpartei ohne Kontonummer und verdeckte IBAN („Giro Peter DE…1234“ → „Giro Peter“)."""
    t = re.sub(r"\b[A-Z]{2}…\d{4}\b", " ", str(s or ""))
    t = re.sub(r"\d[\d ]{3,}\d", " ", t)
    return re.sub(r"\s+", " ", t).strip()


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
    """Kategorie einer Buchung mit Quelle: eigen, regel, finanzguru, peBs (Quelle „bestellung“ setzt danach
    gesamt.bestellungen_anwenden für Buchungen, die zu einer Bestellung aus peBs Bestellliste passen)."""
    if anpassung and anpassung.get("kategorie"):
        haupt, _, unter = str(anpassung["kategorie"]).partition("/")
        return {"haupt": haupt.strip(), "unter": unter.strip() or haupt.strip(), "quelle": "eigen"}
    t = suchtext(b)
    for r in eigene_regeln or []:
        if _passt(r, b, t):
            haupt, _, unter = str(r.get("kategorie") or "Sonstiges").partition("/")
            return {"haupt": haupt.strip(), "unter": unter.strip() or haupt.strip(), "quelle": "regel"}
    if GEWINNSPAREN.search(t):
        return {"haupt": "Sparen", "unter": "Gewinnsparen", "quelle": "peBs"}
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
    if re.search(r"bargeld|\bcash\b|geldboerse|portemonnaie|portmonee|haushaltskasse|kasse\b", n):
        return "Bargeld"
    if re.search(r"wallet|\bbtc\b|bitcoin|\beth\b|ethereum|\beurc\b|\busdc\b|krypto|crypto|coinbase", n):
        return "Krypto"
    if re.search(r"kredit ?karte|visa|mastercard|amex|american express|\bkk\b|\bcc\b", n):
        return "Kreditkarte"
    if re.search(r"geschaeftsanteil|genossenschaftsanteil|anteile", n):
        return "Anteile"
    if re.search(r"tagesgeld|sparkonto|\bspar\b|sparbuch|festgeld|termineinlage|termingeld|geldmarkt|extra ?konto", n):
        return "Tagesgeld"
    if re.search(r"depot|wertpapier|broker", n):
        return "Depot"
    if re.search(r"bauspar", n):
        return "Bausparen"
    if re.search(r"darlehen|kredit|finanzierung", n):
        return "Kredit"
    return "Girokonto"
