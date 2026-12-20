"""Mitgliedsbeitrag beim Sammelhändler, Kontowechsel und Bestellnummern (ab 1.32.0) – erfundene Daten.

Ein Monatsbeitrag läuft über dasselbe Mandat wie Bestellungen mit ähnlichen Beträgen und wechselt mittendrin das Konto
(neues Mandat). Erwartet: ein Vertrag über beide Konten mit Kontowechsel statt „Neu erkannt“, keine Bestellungen im
Vertrag, und der Beitrag bekommt keinen Artikel, der zufällig gleich viel kostet.
"""

import copy

from beispiel import GIRO, _b

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, vertraege

ZWEIT = "Musterbank Gemeinschaftskonto"
GL = "DE00ZZZ00000000001"
STAND = "2026-12-01"
KONTEXT = {"heute": "2026-12-02", "stand": STAND, "puffer": 300, "ablage": "Drive › export"}
BEITRAG_ALT = ["2025-11-18", "2025-12-18", "2026-01-20", "2026-02-18", "2026-03-18", "2026-04-20", "2026-05-19",
               "2026-06-18", "2026-07-20"]
BEITRAG_NEU = ["2026-08-18", "2026-09-18", "2026-10-20", "2026-11-18"]


def _roh():
    aus = []
    for i, d in enumerate(BEITRAG_ALT):
        aus.append(_b(d, -8.99, "Amazon", f"D01-00000{i:02d}-0000000 AMZNPrime DE CODEA{i}X", mandat="MANDAT-ALT",
                      gl=GL, bid=f"PA{i}"))
    for i, d in enumerate(BEITRAG_NEU):
        aus.append(_b(d, -8.99, "Amazon", f"D01-00001{i:02d}-0000000 AMZNPrime DE CODEN{i}Y", konto=ZWEIT,
                      mandat="MANDAT-NEU", gl=GL, bid=f"PN{i}"))
    # Bestellungen über dieselben Mandate mit ähnlichen Beträgen
    aus += [
        _b("2026-04-15", -8.79, "Amazon", "306-0000013-0000013 AMZN Mktp DE BESTA", mandat="MANDAT-ALT", gl=GL,
           bid="BA1"),
        _b("2026-05-06", -8.50, "Amazon", "306-0000014-0000014 Amazon.de BESTB", mandat="MANDAT-ALT", gl=GL,
           bid="BA2"),
        _b("2026-09-04", -9.44, "Amazon", "303-0000010-0000010 AMZN Mktp DE BESTC", konto=ZWEIT,
           mandat="MANDAT-NEU", gl=GL, bid="BN1"),
        _b("2026-11-17", -10.99, "Amazon", "302-0000011-0000011 AMZN Mktp DE BESTD", konto=ZWEIT,
           mandat="MANDAT-NEU", gl=GL, bid="BN2"),
        _b("2026-11-18", -9.33, "Amazon", "302-0000012-0000012 Amazon.de BESTE", konto=ZWEIT, mandat="MANDAT-NEU",
           gl=GL, bid="BN3"),
    ]
    return aus


# Bestellliste (eigenes Amazon-Konto): Artikel, die zufällig so viel kosten wie Beitrag bzw. eine fremde Bestellung
ZEILEN = [
    {"i": 1, "s": "Amazon", "o": "305-0000020-0000020", "d": "2026-11-17", "a": "Muster Socken", "q": 1, "p": 8.99,
     "g": "Kleidung & Schuhe"},
    {"i": 2, "s": "Amazon", "o": "305-0000021-0000021", "d": "2026-11-16", "a": "Muster Band", "q": 1, "p": 9.33,
     "g": "Büro & Schreibwaren"},
]


def _lauf(bestell=True):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, _roh(), STAND)
    kontext = dict(KONTEXT)
    if bestell:
        kontext["bestellungen"] = {"zeilen": copy.deepcopy(ZEILEN), "alt": {}}
    return gesamt.berechnen(bestand, kontext)


def _uid(erg, bid):
    return next(b["uid"] for b in erg["_buchungen"] if b["id"] == bid)


def test_zweck_art_ohne_nummern_und_codes():
    assert vertraege.zweck_art("D01-1234567-1234567 AMZNPrime DE 2AB3CD4EF") == "amznprime de"
    assert vertraege.zweck_art("302-1234567-1234567 AMZN Mktp DE 9XY8Z") == "amzn mktp de"
    assert vertraege.zweck_art("302-1234567-1234567 Amazon.de 7QW6E") == "amazon de"


def test_ein_vertrag_ueber_beide_konten_mit_kontowechsel():
    erg = _lauf()
    beitraege = [v for v in erg["vertraege"] if v["betrag"] == 8.99]
    assert len(beitraege) == 1
    v = beitraege[0]
    assert (v["zyklus"], v["status"], v["erste"], v["letzte"], v["anzahl"]) == (
        "monatlich", "aktiv", "2025-11-18", "2026-11-18", len(BEITRAG_ALT) + len(BEITRAG_NEU))
    assert v["kontowechsel"] == [{"datum": "2026-08-18", "bis": "2026-07-20", "von": GIRO, "nach": ZWEIT,
                                  "mandat": True}]
    assert v["konto"] == ZWEIT and v["preisaenderungen"] == []
    # keine Bestellung im Vertrag
    im_vertrag = {b["id"] for b in erg["_buchungen"] if b.get("_vertrag") == v["id"]}
    assert im_vertrag == {f"PA{i}" for i in range(len(BEITRAG_ALT))} | {f"PN{i}" for i in range(len(BEITRAG_NEU))}
    # Hinweis „Anderes Konto“ statt „Neu erkannt“
    arten = {h["art"] for h in erg["hinweise"] if h.get("vertrag") == v["id"]}
    assert "kontowechsel" in arten and "neu" not in arten and "weg" not in arten
    h = next(h for h in erg["hinweise"] if h["art"] == "kontowechsel")
    assert h["titel"] == "Anderes Konto: Amazon" and ZWEIT in h["text"] and GIRO in h["text"]


def test_beitrag_und_fremde_bestellung_ohne_artikel():
    erg = _lauf()
    b = {x["id"]: x for x in erg["_buchungen"]}
    # Beitrag über 8,99 € bekommt nicht die Socken für 8,99 €
    assert "_bestellung" not in b["PN3"] and b["PN3"].get("_beitrag")
    # Bestellnummer im Buchungstext, aber nicht in der Bestellliste: kein Artikel über den Betrag
    assert "_bestellung" not in b["BN3"]
    assert b["BN3"]["_bestellnr_fremd"] == "302-0000012-0000012" and b["BN3"]["_bestellnr"] == "302-0000012-0000012"
    assert b["PN3"]["_bestellnr"] == "D01-0000103-0000000"


def test_ohne_bestellliste_derselbe_vertrag():
    mit, ohne = _lauf(), _lauf(bestell=False)
    v1 = next(v for v in mit["vertraege"] if v["betrag"] == 8.99)
    v2 = next(v for v in ohne["vertraege"] if v["betrag"] == 8.99)
    assert (v1["erste"], v1["anzahl"], v1["kontowechsel"]) == (v2["erste"], v2["anzahl"], v2["kontowechsel"])


# ---------------------------------------------------------------- peBs-Verbund (verbund.py)

from custom_components.pebs_kontoauszuege import verbund  # noqa: E402


def test_deutung_und_bestellkonto_am_vertrag():
    erg = _lauf()
    v = next(v for v in erg["vertraege"] if v["betrag"] == 8.99)
    assert v["deutung"] == "Amazon-Prime-Mitgliedsbeitrag"
    assert "AMZNPrime" in v["zweck_letzter"]
    # die Bestellungen über das neue Mandat stehen nicht in der Bestellliste → vermutlich ein anderes Konto; gezählt
    # erst ab der ersten Bestellung der Bestellliste (16.11.) – davor fehlen Nummern zwangsläufig
    assert v["bestellkonto"]["eigen"] is False and v["bestellkonto"]["unbekannt"] == 2
    assert "anderes Konto" in v["bestellkonto"]["text"] and "seit 16.11.2026" in v["bestellkonto"]["text"]
    kurz = bu.kurz(next(b for b in erg["_buchungen"] if b["id"] == "BN3"))
    assert kurz["bestellnr_fremd"] and kurz["deutung"].startswith("Amazon-Bestellung")


def test_bestellkonto_eigen_wenn_bestellung_bekannt():
    zeilen = [*ZEILEN, {"i": 3, "s": "Amazon", "o": "302-0000011-0000011", "d": "2026-11-15", "a": "Muster Kabel",
                        "q": 1, "p": 10.99, "g": "Elektronik & Computer"}]
    bestand: dict = {}
    bu.zusammenfuehren(bestand, _roh(), STAND)
    erg = gesamt.berechnen(bestand, {**KONTEXT, "bestellungen": {"zeilen": zeilen, "alt": {}}})
    v = next(v for v in erg["vertraege"] if v["betrag"] == 8.99)
    assert v["bestellkonto"]["eigen"] is True and v["bestellkonto"]["bekannt"] == 1


def test_bezuege_und_eintraege_der_hinweise():
    erg = _lauf()
    h = next(h for h in erg["hinweise"] if h["art"] == "kontowechsel")
    assert f"vertrag:{h['vertrag']}" in h["bezuege"]
    assert any(x.startswith("buchung:") for x in h["bezuege"])
    assert any(x == "bestellnr:D01-0000103-0000000" for x in h["bezuege"])
    assert h["schluessel"] == verbund.wg_schluessel("peBs Kontoauszüge", f"hinweis:{h['id']}")
    e = next(e for e in verbund.eintraege(erg["hinweise"]) if e["id"] == h["id"])
    assert e["status"] == "offen" and e["thema"] == "kontowechsel"
    assert e["link"] == {"karte": verbund.KARTE, "parameter": {"pebs_hinweis": h["id"]}}


def test_schluessel_wie_in_der_karte():
    # Werte aus PebsWeitergeben.schluessel (FNV-1a über UTF-16) in der Karte
    assert verbund.wg_schluessel("peBs Kontoauszüge", "hinweis:neu:777e94a5") == "w1hgpxyn"


def test_status_aus_antwort():
    assert verbund.status({"offen": True}) == "offen"
    assert verbund.status({"offen": False, "antwort": {"art": "erledigt"}}) == "erledigt"
    assert verbund.status({"offen": False, "antwort": {"art": "ignorieren"}}) == "ignoriert"
    assert verbund.status({"offen": False, "antwort": {"art": "spaeter"}}) == "spaeter"


def test_suchen_nach_bezuegen():
    erg = _lauf()
    uid = _uid(erg, "BN2")
    t = verbund.suchen(erg["_buchungen"], erg["vertraege"], [f"buchung:{uid}", "bestellnr:302-0000012-0000012",
                                                             "haendler:Amazon", "kaputt"])
    ids = [x["id"] for x in t]
    assert ids[0] == uid and _uid(erg, "BN3") in ids
    assert t[0]["stark"] and t[0]["link"]["parameter"] == {"pebs_suche": uid}
    schwach = [x for x in t if x["bezug"] == "haendler:Amazon"]
    assert schwach and not any(x["stark"] for x in schwach)
    assert verbund.suchen(erg["_buchungen"], erg["vertraege"], []) == []



def test_suchen_findet_zugeordnete_bestellung_ohne_nummer_im_text():
    """ab 1.34.0: Eine PayPal-Zahlung ohne Bestellnummer im Text, die peBs Bestellliste einer Bestellung zuordnet, findet
    die Zentrale über die Bestellnummer."""
    b = {"uid": "p1", "datum": "2026-09-21", "konto": "Musterkonto PayPal", "betrag": -16.99, "gegenpartei": "Amazon",
         "zweck": "", "_bestellung": {"nr": "302-0000000-0000005", "artikel": ["Muster Gehäuse"]}}
    t = verbund.suchen([b], [], ["bestellnr:302-0000000-0000005"])
    assert [x["id"] for x in t] == ["p1"] and t[0]["bezug"] == "bestellnr:302-0000000-0000005"
    assert not verbund.suchen([b], [], ["bestellnr:302-0000000-0000006"])



def test_vertragsnummern_als_bezug():
    """ab 1.35.0: Eine Nummer, die in den letzten Zahlungen eines Vertrags immer wieder steht, wird ``vertragsnr:``."""
    reihe = [{"zweck": f"Beitrag KV 4900000001 Monat {m}/2026 EREF+X{m}"} for m in range(1, 7)]
    reihe[2]["zweck"] = "Beitrag KV 4900000001 und Zusatz 7700000002"
    assert verbund.vertragsnummern_bezuege(reihe) == ["vertragsnr:4900000001"]
    assert verbund.vertragsnummern_bezuege([{"zweck": "Einkauf ohne Nummer"}]) == []


def test_google_bestellnummer_als_bezug():
    """ab 1.36.0: Bestellnummer des Google-Belegs ohne „..N“ – Bezug am Hinweis und in der Suche."""
    b = {"uid": "g1", "datum": "2026-10-01", "konto": "Musterkarte", "betrag": -9.99, "gegenpartei": "Google",
         "zweck": "Google Play", "_google": {"nr": "GPA.0000-1111-2222-33333..4", "produkt": "Muster Cloud"}}
    assert verbund.google_nr(b) == "GPA.0000-1111-2222-33333"
    t = verbund.suchen([b], [], ["bestellnr:GPA.0000-1111-2222-33333"])
    assert [x["id"] for x in t] == ["g1"]
    h = [{"id": "x", "buchungen": ["g1"]}]
    verbund.hinweis_bezuege(h, [], [b])
    assert "bestellnr:GPA.0000-1111-2222-33333" in h[0]["bezuege"]
