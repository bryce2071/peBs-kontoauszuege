"""Kassenzettel aus peBs Einkäufe (ab 1.26.0): Bon ↔ Kartenzahlung, Buchung nach Kategorien aufteilen – am erfundenen
Haushalt (Musterstadt), keine echten Daten."""

import copy

from beispiel import GIRO, _b

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import einkaeufe as ek
from custom_components.pebs_kontoauszuege import gesamt

STAND = "2026-12-15"
KONTEXT = {"heute": "2026-12-16", "stand": STAND, "puffer": 300, "ablage": "Drive › export"}


def _karte(datum, betrag, gegen, bid, haupt="Lebensmittel", unter="Supermarkt"):
    return _b(datum, betrag, gegen, "Kartenzahlung girocard", haupt, unter, umsatzart="Kartenzahlung", bid=bid)


BUCHUNGEN = [
    _karte("2026-12-11", -23.45, "MUSTERMARKT SAGT DANKE", "K1"),
    _karte("2026-12-12", -23.45, "BAECKEREI BEISPIEL", "K2", "Essen & Trinken", "Lebensmittel"),
    _karte("2026-12-08", -7.10, "DROGERIE MUSTER", "K3", "Drogerie", "Drogerie"),
    _karte("2026-12-09", -12.00, "KIOSK AM ECK", "K4"),
    _karte("2026-12-10", -12.00, "TANKSTELLE BEISPIEL", "K5", "Mobilitaet", "Tanken"),
    _karte("2026-11-30", -5.00, "MUSTERMARKT", "K6"),
]
BONS = [
    # Supermarkt: Lebensmittel, Drogerie und ein unlesbarer Rest (bleibt in der Kategorie der Buchung)
    {"id": "d1", "haendler": "Mustermarkt", "woerter": ["mustermarkt"], "datum": "2026-12-10", "summe": 23.45,
     "karte": 23.45, "anzahl": 5, "artikel": ["Muster H-Milch 3,5 %", "Bananen", "Muster Shampoo"],
     "aufteilung": [{"kategorie": "Lebensmittel/Milch, Käse & Eier", "betrag": 11.0},
                    {"kategorie": "Lebensmittel/Obst & Gemüse", "betrag": 6.0},
                    {"kategorie": "Drogerie/Haarshampoo", "betrag": 5.45},
                    {"kategorie": "", "betrag": 1.0}], "dok": "d1", "stimmt": True},
    # Drogerie: alles eine Kategorie, aber genauer als die der Buchung → ein Teil
    {"id": "d2", "haendler": "Drogerie Muster", "woerter": ["drogerie muster"], "datum": "2026-12-07", "summe": 7.10,
     "karte": 7.10, "anzahl": 1, "artikel": ["Muster Zahnpasta"],
     "aufteilung": [{"kategorie": "Drogerie/Koerperpflege", "betrag": 7.10}]},
    # derselbe Betrag zweimal ohne passenden Laden: nicht eindeutig → keine Zuordnung
    {"id": "d3", "haendler": "Unbekannt", "woerter": ["unbekannt"], "datum": "2026-12-09", "summe": 12.00,
     "karte": 12.00, "anzahl": 1, "artikel": ["Etwas"], "aufteilung": [{"kategorie": "Lebensmittel/Getränke",
                                                                        "betrag": 12.0}]},
    # bar bezahlt: keine Buchung, aber in der Übersicht unter Bargeld
    {"id": "d4", "haendler": "Bäckerei Beispiel", "woerter": ["beispiel"], "datum": "2026-12-12", "summe": 4.20,
     "karte": 0, "bar": 4.20, "anzahl": 2, "artikel": ["Brötchen"],
     "aufteilung": [{"kategorie": "Lebensmittel/Brot & Backwaren", "betrag": 4.20}]},
    # Kartenzahlung ohne Buchung (z. B. anderes Konto)
    {"id": "d5", "haendler": "Mustermarkt", "woerter": ["mustermarkt"], "datum": "2026-11-20", "summe": 9.99,
     "karte": 9.99, "anzahl": 1, "artikel": ["X"], "aufteilung": [{"kategorie": "Lebensmittel/Tiefkühl",
                                                                   "betrag": 9.99}]},
]


def _bestand():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, copy.deepcopy(BUCHUNGEN), STAND)
    return bestand


def _uid(bestand, bid):
    return next(u for u, x in bestand.items() if x["id"] == bid)


def test_teile_centgenau():
    teile = ek.teile_berechnen(-10.00, [{"kategorie": "A/a", "betrag": 3.33}, {"kategorie": "B/b", "betrag": 3.33},
                                        {"kategorie": "C/c", "betrag": 3.34}], 10.0, "X/x")
    assert sum(t["betrag"] for t in teile) == -10.0 and len(teile) == 3
    # nach Teilzahlung mit Gutschein: Anteile auf den Kartenbetrag umgerechnet
    teile = ek.teile_berechnen(-5.00, [{"kategorie": "A/a", "betrag": 6.0}, {"kategorie": "", "betrag": 4.0}], 10.0,
                               "X/x")
    assert teile == [{"kategorie": "A/a", "betrag": -3.0}, {"kategorie": "X/x", "betrag": -2.0}]
    assert ek.teile_berechnen(-5.0, [{"kategorie": "", "betrag": 5.0}], 5.0, "X/x") == []


def test_zuordnen_und_aufteilen():
    bestand = _bestand()
    erg = gesamt.berechnen(bestand, {**KONTEXT, "einkaeufe": {"bons": copy.deepcopy(BONS), "alt": {}}})
    liste = erg["_buchungen"]
    nach = {b["uid"]: b for b in liste}
    k1, k3 = nach[_uid(bestand, "K1")], nach[_uid(bestand, "K3")]
    # K2 hat denselben Betrag, aber einen anderen Laden – K1 nennt den Markt
    assert k1["_einkauf"]["id"] == "d1" and k1["_einkauf"]["grund"] == "laden"
    assert not nach[_uid(bestand, "K2")].get("_einkauf")
    assert k3["_einkauf"]["id"] == "d2"
    assert not any(b.get("_einkauf", {}) and b["_einkauf"]["id"] == "d3" for b in liste)  # mehrdeutig
    teile = [b for b in liste if (b.get("_bon_teil") or {}).get("von") == k1["uid"]]
    assert sorted((t["_haupt"], t["_unter"], t["betrag"]) for t in teile) == [
        ("Drogerie", "Haarshampoo", -5.45), ("Lebensmittel", "Milch, Käse & Eier", -11.0),
        ("Lebensmittel", "Obst & Gemüse", -6.0), ("Lebensmittel", "Supermarkt", -1.0)]
    assert not k1["_analyse"] and k1["_bon_aufgeteilt"] and all(not t["_echt"] for t in teile)
    # die Kategorien der Auswertung zählen die Teile statt der Buchung – die Summe bleibt gleich
    monat = erg["kategorien"]["12m"]
    kat = {k["name"]: k for k in monat["kategorien"]}
    assert dict(kat["Lebensmittel"]["unter"])["Milch, Käse & Eier"] == 11.0
    assert dict(kat["Drogerie"]["unter"])["Haarshampoo"] == 5.45
    ohne = gesamt.berechnen(bestand, KONTEXT)
    assert ohne["kategorien"]["12m"]["summe"] == monat["summe"]
    assert erg["kennzahlen"]["buchungen"] == ohne["kennzahlen"]["buchungen"]
    # Für peBs Einkäufe: Bon → Buchung; Übersicht mit Bargeld und Kartenzahlungen ohne Buchung
    z = erg["einkaeufe"]["zuordnung"]
    assert z["d1"]["uid"] == k1["uid"] and z["d1"]["aufgeteilt"] and set(z) == {"d1", "d2"}
    u = erg["einkaeufe"]
    assert u["bons"] == 5 and u["zugeordnet"] == 2 and u["bar_bons"] == 1
    assert u["bar"] == [["Lebensmittel/Brot & Backwaren", 4.2]]
    assert [x["id"] for x in u["ohne_buchung"]] == ["d5"]  # d3 ist erst 6 Tage alt
    assert erg["_einkauf_zuordnung"][k1["uid"]]["id"] == "d1"


def test_liste_suche_und_summen():
    bestand = _bestand()
    erg = gesamt.berechnen(bestand, {**KONTEXT, "einkaeufe": {"bons": copy.deepcopy(BONS), "alt": {}}})
    liste = erg["_buchungen"]
    # die Liste zeigt die Buchung (mit Bon), die Teile nur in der Sicht der Auswertung
    alle = bu.suchen(liste, {})
    assert alle["anzahl"] == len(BUCHUNGEN)
    k1 = next(b for b in alle["buchungen"] if b["einkauf"])
    assert k1["einkauf"]["artikel"][0] == "Muster H-Milch 3,5 %" and len(k1["einkauf"]["teile"]) == 4
    aw = bu.suchen(liste, {"auswertung": True})
    assert aw["anzahl"] == len(BUCHUNGEN) - 2 + 5  # K1 und K3 durch ihre Teile ersetzt
    assert aw["summe_aus"] == alle["summe_aus"]
    teile = bu.suchen(liste, {"auswertung": True, "kategorie": "Drogerie/Haarshampoo"})
    assert teile["anzahl"] == 1 and teile["buchungen"][0]["bon_teil"]["haendler"] == "Mustermarkt"
    # Filter nach Kategorie: die Teile statt der aufgeteilten Buchung
    kat = bu.suchen(liste, {"kategorie": "Lebensmittel"})
    assert all(not x["einkauf"] for x in kat["buchungen"])
    assert {x["unterkategorie"] for x in kat["buchungen"] if x["bon_teil"]} == {"Milch, Käse & Eier",
                                                                                 "Obst & Gemüse", "Supermarkt"}
    assert bu.suchen(liste, {"kategorie": "Drogerie/Haarshampoo"})["anzahl"] == 1
    # Artikel vom Bon sind suchbar
    milch = bu.suchen(liste, {"suche": "h-milch"})
    assert milch["anzahl"] == 1 and milch["buchungen"][0]["einkauf"]["id"] == "d1"
    assert bu.suchen(liste, {"einkauf": "mit"})["anzahl"] == 2


def test_eigene_kategorie_und_letzte_zuordnung():
    bestand = _bestand()
    uid = _uid(bestand, "K1")
    anp = {"buchungen": {uid: {"kategorie": "Lebensmittel/Feiern"}}}
    erg = gesamt.berechnen(bestand, {**KONTEXT, "anpassungen": anp,
                                     "einkaeufe": {"bons": copy.deepcopy(BONS), "alt": {}}})
    k1 = next(b for b in erg["_buchungen"] if b["uid"] == uid)
    assert k1["_einkauf"]["eigen"] and k1["_analyse"] and not k1.get("_bon_aufgeteilt")
    # peBs Einkäufe antwortet gerade nicht: die letzte Zuordnung gilt weiter
    zuordnung = gesamt.berechnen(bestand, {**KONTEXT, "einkaeufe": {"bons": copy.deepcopy(BONS), "alt": {}}})[
        "_einkauf_zuordnung"]
    erg = gesamt.berechnen(bestand, {**KONTEXT, "einkaeufe": {"bons": None, "alt": zuordnung}})
    assert any(b.get("_bon_teil") for b in erg["_buchungen"])
    assert not erg["einkaeufe"]["frisch"]
