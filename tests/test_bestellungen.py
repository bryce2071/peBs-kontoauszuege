"""Abgleich mit peBs Bestellliste (Amazon & Co.) am erfundenen Haushalt – keine echten Daten."""

import copy

import beispiel
from beispiel import GIRO, PAYPAL, _b

from custom_components.pebs_kontoauszuege import bestellungen as be
from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt

KARTE = "Musterkarte Kreditkarte"
STAND = "2026-11-30"
KONTEXT = {"heute": "2026-12-01", "stand": STAND, "puffer": 300, "ablage": "Drive › export"}


def zeile(i, o, d, a, p, g, s="Amazon", **mehr):
    return {"i": i, "s": s, "o": o, "d": d, "a": a, "q": 1, "p": p, "g": g, **mehr}


ZEILEN = [
    # Bestellung 1: zwei Artikel, Amazon bucht je Sendung ab (Lastschrift mit Bestellnummer)
    zeile(1, "302-0000001-0000001", "2026-10-02", "Muster Zahnpasta 4 x 75 ml", 12.99, "Drogerie & Gesundheit"),
    zeile(2, "302-0000001-0000001", "2026-10-02", "Muster Fischfutter Granulat", 7.49, "Aquaristik & Tierbedarf"),
    # Bestellung 2: Kreditkarte ohne Nummer, beide Artikel in einer Abbuchung
    zeile(3, "302-0000002-0000002", "2026-10-10", "Muster Zigbee-Sensor", 19.99, "Smart Home"),
    zeile(4, "302-0000002-0000002", "2026-10-10", "Muster Batterien AA", 9.01, "Haushalt & Wohnen"),
    # Bestellung 3: zurückgeschickt und erstattet
    zeile(5, "302-0000003-0000003", "2026-10-20", "Muster Laufschuhe", 59.95, "Kleidung & Schuhe",
          r="2026-10-28", e="2026-11-02"),
    # Bestellung 4: über PayPal bezahlt
    zeile(6, "302-0000004-0000004", "2026-11-05", "Muster Buch „Gärtnern für alle“", 24.0, "Medien & Software"),
    # Bestellung 5 und 6: gleicher Betrag, gleicher Abstand, verschiedene Warengruppen → mehrdeutig
    zeile(7, "302-0000005-0000005", "2026-11-10", "Muster Kabel", 15.0, "Elektronik & Computer"),
    zeile(8, "302-0000006-0000006", "2026-11-10", "Muster Pflanzerde", 15.0, "Garten"),
    # Abo und anderer Shop: zählen nicht
    zeile(9, "Abo 2026", "2026-11-01", "Muster Prime (Monatsabo)", 8.99, "Abos & Verträge"),
    zeile(10, "A-1", "2026-11-01", "Muster Lampe", 30.0, "Haushalt & Wohnen", s="Musterladen"),
]


def buchungen_roh():
    aq = {"haupt": "Haustiere", "unter": "Aquarium"}
    return [
        _b("2026-10-05", -12.99, "Amazon", "302-0000001-0000001 AMZN Mktp DE 1ABC", bid="A1", **aq),
        _b("2026-10-07", -7.49, "Amazon", "302-0000001-0000001 AMZN Mktp DE 2DEF", bid="A2", **aq),
        _b("2026-10-13", -29.0, "Amazon", "Amazon", konto=KARTE, umsatzart="Sonstige", bid="A3", **aq),
        _b("2026-10-22", -59.95, "Amazon", "302-0000003-0000003 Amazon.de 3GHI", bid="A4", **aq),
        _b("2026-11-03", 59.95, "Amazon", "302-0000003-0000003 Amazon.de 4JKL", umsatzart="Gutschrift", bid="A5",
           **aq),
        # PayPal: Kauf im PayPal-Konto, Abbuchung bei der Bank (Umbuchung) und Aufladung im PayPal-Konto
        _b("2026-11-07", -24.0, "Amazon", "", konto=PAYPAL, umsatzart="Zahlung", bid="P1", **aq),
        _b("2026-11-07", -24.0, "PayPal Amazon", "1049 PP.0000.PP . AMAZON , Ihr Einkauf bei AMAZON",
           umbuchung=True, bid="P2", **aq),
        _b("2026-11-07", 24.0, "Musterbank Giro", "Automatische Aufladung", konto=PAYPAL, umbuchung=True,
           umsatzart="Gutschrift", bid="P3", **aq),
        _b("2026-11-12", -15.0, "Amazon", "Amazon", konto=KARTE, umsatzart="Sonstige", bid="A6", **aq),
        # Zwei Käufe ohne passende Bestellung (Konto eines anderen Amazon-Kontos)
        _b("2026-11-20", -42.5, "Amazon", "302-9999999-9999999 AMZN Mktp DE 5MNO", bid="A7", **aq),
        _b("2026-11-21", -13.37, "Amazon", "302-9999998-9999998 AMZN Mktp DE 6PQR", bid="A8", **aq),
        # Abrechnung der Amazon-Kreditkarte ist kein Einkauf
        _b("2026-11-25", -120.0, "Musterbank Amazon Visa", "Kreditkartenabrechnung", bid="V1"),
    ]


def vorbereitet(zeilen=ZEILEN, eigene=None, alt=None):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, buchungen_roh(), STAND)
    anp = {"warengruppen": eigene or []}
    bestell = {"zeilen": copy.deepcopy(zeilen) if zeilen is not None else None, "alt": alt or {}}
    liste = gesamt.vorbereiten(bu.aktiv(bestand), anp, bestell)
    return {b["id"]: b for b in liste}, bestell


def test_bestellnummer_und_sendungen():
    b, _ = vorbereitet()
    assert b["A1"]["_bestellung"]["art"] == "nummer"
    assert b["A1"]["_bestellung"]["artikel"] == ["Muster Zahnpasta 4 x 75 ml"]
    assert (b["A1"]["_haupt"], b["A1"]["_unter"], b["A1"]["_kat_quelle"]) == (
        "Gesundheit & Drogerie", "Drogerie", "bestellung")
    # die zweite Sendung derselben Bestellung trägt den anderen Artikel
    assert b["A2"]["_bestellung"]["artikel"] == ["Muster Fischfutter Granulat"]
    assert (b["A2"]["_haupt"], b["A2"]["_unter"]) == ("Haustiere", "Tierbedarf")


def test_betrag_und_datum_mit_mehreren_artikeln():
    b, _ = vorbereitet()
    best = b["A3"]["_bestellung"]
    assert best["art"] == "betrag" and len(best["artikel"]) == 2
    # Kategorie mit dem größten Betrag: Sensor 19,99 € (Smart Home) vor Batterien 9,01 €
    assert (b["A3"]["_haupt"], b["A3"]["_unter"]) == ("Wohnen", "Smart Home")
    assert best["anteil"] == 0.69 and best["kategorien"] == 2


def test_erstattung_gehoert_zum_artikel():
    b, _ = vorbereitet()
    assert b["A4"]["_haupt"] == "Shopping" and b["A4"]["_unter"] == "Kleidung & Schuhe"
    assert b["A5"]["_bestellung"]["artikel"] == ["Muster Laufschuhe"]
    assert (b["A5"]["_haupt"], b["A5"]["_unter"]) == ("Shopping", "Kleidung & Schuhe")


def test_paypal_kette():
    b, _ = vorbereitet()
    assert b["P1"]["_bestellung"]["art"] == "betrag"
    assert b["P1"]["_unter"] == "Medien & Software"
    # Abbuchung bei der Bank und Aufladung im PayPal-Konto bekommen dieselbe Bestellung
    assert b["P2"]["_bestellung"]["art"] == "paar" and b["P2"]["_unter"] == "Medien & Software"
    assert b["P3"]["_bestellung"]["art"] == "paar" and b["P3"]["_unter"] == "Medien & Software"


def test_mehrdeutig_bleibt_ohne_zuordnung():
    b, _ = vorbereitet()
    assert "_bestellung" not in b["A6"]


def test_eigene_zuordnung_mit_stichwoertern():
    eigene = be.warengruppe_setzen([], "Aquaristik & Tierbedarf", "Haustiere/Aquarium", None, False)
    eigene = be.warengruppe_setzen(eigene, "Aquaristik & Tierbedarf", "Haustiere/Kleintiere", "Nager, Kleintier",
                                   False)
    eigene = be.warengruppe_setzen(eigene, "Drogerie & Gesundheit", "Drogerie/Zahnpflege", "zahnpasta", False)
    assert be.kategorie_fuer("Muster Nagerfutter 1 kg", "Aquaristik & Tierbedarf", eigene) == "Haustiere/Kleintiere"
    assert be.kategorie_fuer("Muster Fischfutter", "aquaristik & tierbedarf", eigene) == "Haustiere/Aquarium"
    assert be.kategorie_fuer("Versandkosten", "Versand & Gebühren", eigene) is None
    assert be.kategorie_fuer("Neu", "Unbekannte Gruppe", eigene) == be.UNBEKANNT
    b, _ = vorbereitet(eigene=eigene)
    assert (b["A1"]["_haupt"], b["A1"]["_unter"]) == ("Drogerie", "Zahnpflege")
    assert (b["A2"]["_haupt"], b["A2"]["_unter"]) == ("Haustiere", "Aquarium")
    # löschen: wieder die Vorgabe
    eigene = be.warengruppe_setzen(eigene, "Drogerie & Gesundheit", None, "Zahnpasta", True)
    assert be.kategorie_fuer("Muster Zahnpasta", "Drogerie & Gesundheit", eigene) == "Gesundheit & Drogerie/Drogerie"
    # leere Kategorie: keine Kategorie aus der Bestellung
    eigene = be.warengruppe_setzen(eigene, "Smart Home", "", None, False)
    assert be.kategorie_fuer("Muster Zigbee-Sensor", "Smart Home", eigene) is None


def test_finanzguru_unzuverlaessig_allgemeine_kategorie():
    b, bestell = vorbereitet()
    # alle zugeordneten Amazon-Käufe hatten bei Finanzguru „Haustiere/Aquarium“, passend war keiner
    assert ("amazon", "Haustiere/Aquarium") in bestell["unzuverlaessig"]
    for uid in ("A7", "A8"):
        assert "_bestellung" not in b[uid]
        assert (b[uid]["_haupt"], b[uid]["_unter"], b[uid]["_kat_quelle"]) == ("Shopping", "Online & Handel", "peBs")
        assert "Finanzguru" in b[uid]["_kat_hinweis"]
    assert "_shop" not in b["V1"]


def test_eigene_kategorie_geht_vor():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, buchungen_roh(), STAND)
    uid = next(u for u, x in bestand.items() if x["id"] == "A1")
    anp = {"buchungen": {uid: {"kategorie": "Gesundheit/Zahnarzt"}}}
    liste = gesamt.vorbereiten(bu.aktiv(bestand), anp, {"zeilen": copy.deepcopy(ZEILEN), "alt": {}})
    b = next(x for x in liste if x["uid"] == uid)
    assert (b["_haupt"], b["_unter"], b["_kat_quelle"]) == ("Gesundheit", "Zahnarzt", "eigen")
    assert b["_bestellung"]["artikel"] == ["Muster Zahnpasta 4 x 75 ml"]


def test_letzte_zuordnung_ohne_bestellliste():
    _b1, bestell = vorbereitet()
    b, zweites = vorbereitet(zeilen=None, alt=bestell["neu"])
    assert b["A3"]["_bestellung"]["artikel"] == bestell["neu"][b["A3"]["uid"]]["artikel"]
    assert (b["A3"]["_haupt"], b["A3"]["_unter"]) == ("Wohnen", "Smart Home")
    # die Kategorie richtet sich auch dann nach der aktuellen Zuordnung der Warengruppen
    eigene = be.warengruppe_setzen([], "Smart Home", "Wohnen/Smarthome", None, False)
    b, _ = vorbereitet(zeilen=None, alt=bestell["neu"], eigene=eigene)
    assert b["A3"]["_unter"] == "Smarthome"
    assert zweites["neu"] == {u: i for u, i in bestell["neu"].items()}


def test_suche_filter_und_uebersicht():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, buchungen_roh(), STAND)
    kontext = {**KONTEXT, "bestellungen": {"zeilen": copy.deepcopy(ZEILEN), "alt": {}}}
    erg = gesamt.berechnen(bestand, kontext)
    liste = erg["_buchungen"]
    treffer = bu.suchen(liste, {"suche": "laufschuhe"})
    assert treffer["anzahl"] == 2
    assert treffer["buchungen"][0]["bestellung"]["artikel"] == ["Muster Laufschuhe"]
    mit = bu.suchen(liste, {"bestellung": "mit"})
    ohne = bu.suchen(liste, {"bestellung": "ohne"})
    assert ohne["anzahl"] == 3  # A6 (mehrdeutig), A7, A8
    assert mit["anzahl"] == 8
    ueb = erg["bestellungen"]
    assert ueb["frisch"] and ueb["zugeordnet"] == 6 and ueb["umbuchungen"] == 2 and ueb["ohne"] == 3
    assert ueb["allgemein"] == 3 and ueb["haendler"] == ["Amazon"]  # A6 (mehrdeutig), A7, A8
    assert ueb["unzuverlaessig"][0]["kategorie"] == "Haustiere/Aquarium"
    wg = {w["warengruppe"]: w for w in ueb["warengruppen"]}
    assert wg["Smart Home"]["anzahl"] == 1 and wg["Smart Home"]["kategorie"] == "Wohnen/Smart Home"
    assert wg["Versand & Gebühren"]["kategorie"] is None
    assert erg["pruefungen"]["kategorie_quellen"]["bestellung"] >= 6
    assert erg["_bestell_zuordnung"]
    kurz = bu.kurz(next(b for b in liste if b["id"] == "A7"))
    assert kurz["bestellung"] is None and kurz["kategorie_hinweis"]


def test_ohne_bestellliste_unveraendert():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt(), beispiel.STAND)
    ohne = gesamt.berechnen(bestand, {**KONTEXT, "stand": beispiel.STAND})
    mit = gesamt.berechnen(bestand, {**KONTEXT, "stand": beispiel.STAND,
                                     "bestellungen": {"zeilen": [], "alt": {}}})
    assert ohne["bestellungen"] is None
    assert [(b["uid"], b["_haupt"], b["_unter"]) for b in ohne["_buchungen"]] == [
        (b["uid"], b["_haupt"], b["_unter"]) for b in mit["_buchungen"]]
    assert ohne["kategorien"] == mit["kategorien"]


def test_zeilen_lesen_und_kombis():
    zs = be.zeilen_lesen([*ZEILEN, {"s": "Amazon", "d": "kaputt", "p": 1}, "kein dict"])
    assert {z["id"] for z in zs} == {str(i) for i in range(1, 10)}  # ohne fremden Shop und kaputte Zeilen
    abo = next(z for z in zs if z["id"] == "9")
    assert abo["nr"] == ""
    erstattet = next(z for z in zs if z["id"] == "5")
    assert erstattet["ruecklaeufig"] and erstattet["erstattung"] == 59.95
    kombis = be._kombis([z for z in zs if z["id"] in ("3", "4")], 29.0, lambda z: z["preis"])
    assert len(kombis) == 1 and len(kombis[0]) == 2
    assert be.haendler_buchung({"gegenpartei": "Musterbank Amazon Visa", "zweck": "Abrechnung"}) is None
    assert be.haendler_buchung({"gegenpartei": "", "zweck": "AMZN Mktp DE*12345"}) == "amazon"
    _ = GIRO


def test_aufladung_und_erstattung_ohne_bestellung():
    aq = {"haupt": "Haustiere", "unter": "Aquarium"}
    roh = buchungen_roh() + [
        _b("2026-11-22", -33.33, "Amazon", "", konto=PAYPAL, umsatzart="Zahlung", bid="P4", **aq),
        _b("2026-11-26", 33.33, "Musterbank Giro", "Automatische Aufladung", konto=PAYPAL, umbuchung=True,
           umsatzart="Gutschrift", bid="P5", **aq),
        _b("2026-11-27", 13.37, "Amazon", "302-9999998-9999998 AMZN Mktp DE 7STU", umsatzart="Gutschrift",
           bid="A9", **aq),
    ]
    bestand: dict = {}
    bu.zusammenfuehren(bestand, roh, STAND)
    liste = gesamt.vorbereiten(bu.aktiv(bestand), {}, {"zeilen": copy.deepcopy(ZEILEN), "alt": {}})
    b = {x["id"]: x for x in liste}
    for uid in ("P4", "P5", "A9"):
        assert (b[uid]["_haupt"], b[uid]["_unter"]) == ("Shopping", "Online & Handel"), uid
        assert b[uid]["_kat_hinweis"]
    # die Aufladung zu einer zugeordneten Zahlung trägt die Bestellung (bis 6 Tage später)
    assert b["P3"]["_bestellung"]["art"] == "paar"
