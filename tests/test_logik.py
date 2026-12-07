"""Erkennung, Auswertung und Prüfungen am erfundenen Haushalt aus beispiel.py."""

import copy

import beispiel
import pytest

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, vertraege
from custom_components.pebs_kontoauszuege.hilfen import name_norm, plus_monate

KONTEXT = {"heute": "2026-12-07", "stand": beispiel.STAND, "puffer": 300, "ablage": "Drive › finanzguru export"}


@pytest.fixture(scope="module")
def ergebnis():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt(), beispiel.STAND)
    return gesamt.berechnen(bestand, KONTEXT), bestand


def vertrag(erg, name):
    return next(v for v in erg["vertraege"] if v["name"].startswith(name))


def test_hilfen():
    assert name_norm("Telekom Deutschland GmbH") == "telekom"
    assert plus_monate("2026-01-31", 1) == "2026-02-28"
    assert plus_monate("2026-01-15", 1, 31) == "2026-02-28"


def test_zyklen():
    assert vertraege.zyklus_erkennen(["2026-01-01", "2026-02-01", "2026-03-02", "2026-04-01"])["name"] == "monatlich"
    assert vertraege.zyklus_erkennen(["2025-02-15", "2025-05-15", "2025-08-15"])["name"] == "vierteljährlich"
    assert vertraege.zyklus_erkennen(["2025-01-15", "2026-01-15"])["name"] == "jährlich"
    # ein ausgelassener Monat ist erlaubt
    assert vertraege.zyklus_erkennen(["2026-01-05", "2026-02-05", "2026-04-05", "2026-05-05"])["name"] == "monatlich"
    assert vertraege.zyklus_erkennen(["2026-01-05", "2026-01-20", "2026-03-30"]) is None


def test_vertraege_erkannt(ergebnis):
    erg, _ = ergebnis
    strom = vertrag(erg, "Stadtwerke")
    assert (strom["zyklus"], strom["betrag"], strom["status"]) == ("monatlich", 150.0, "aktiv")
    assert strom["preisaenderungen"][-1]["alt"] == 120.0 and strom["preisaenderungen"][-1]["neu"] == 150.0
    assert strom["naechste"] == "2026-12-03"
    assert strom["jahresbetrag"] == 1800.0
    netflix = vertrag(erg, "NETFLIX")
    assert netflix["betrag"] == 17.99 and netflix["anzahl"] == 23  # Preissprung > 12 % als Fortsetzung erkannt
    wasser = vertrag(erg, "Gemeindewerke")
    assert wasser["zyklus"] == "vierteljährlich" and wasser["naechste"] == "2027-02-15"
    mobil = vertrag(erg, "Mustermobil")
    assert mobil["variabel"] and mobil["zyklus"] == "monatlich"
    gehalt = vertrag(erg, "Muster GmbH")
    assert gehalt["richtung"] == "einnahme" and gehalt["betrag"] == 3350.0
    assert vertrag(erg, "Spotify")["konto"] == beispiel.PAYPAL
    assert vertrag(erg, "Coinbase")["sparen"]
    assert vertrag(erg, "Entgelt Kontoführung")["zyklus"] == "monatlich"
    unfall = vertrag(erg, "Beispiel Unfall")
    assert unfall["status"] == "beendet" and unfall["letzte"] == "2026-09-01"
    kfz = vertrag(erg, "Muster Kfz")
    assert kfz["quelle"] == "finanzguru" and kfz["naechste"] == "2027-03-01" and kfz["status"] == "aktiv"
    # Alltag ist kein Vertrag
    assert not any(v["name"].startswith(("REWE", "ARAL", "Amazon")) for v in erg["vertraege"])


def test_zusammenfassung(ergebnis):
    erg, _ = ergebnis
    kz = erg["kennzahlen"]
    assert kz["fixe_einnahmen_monat"] == 3605.0
    assert kz["sparraten_monat"] == 100.0
    assert 1200 < kz["fixkosten_monat"] < 1500
    assert kz["naechste_abbuchung"]["name"] != "PayPal Europe"  # Umbuchung zählt nicht
    assert kz["naechste_gutschrift"]["name"] == "Muster GmbH"


def test_hinweise(ergebnis):
    erg, _ = ergebnis
    arten = {h["art"] for h in erg["hinweise"]}
    assert {"ruecklastschrift", "preiserhoehung", "luecke", "doppelt", "weg", "doppelt_vertrag", "gebuehren"} <= arten
    rueck = next(h for h in erg["hinweise"] if h["art"] == "ruecklastschrift")
    assert rueck["schwere"] == "hoch" and "18.11.2026" in rueck["text"]
    doppelt = next(h for h in erg["hinweise"] if h["art"] == "doppelt_vertrag")
    assert doppelt["titel"] == "Mehrfach: Privathaftpflicht"
    luecke = erg["pruefungen"]["luecken"][0]
    assert luecke["bis"] == "2026-07-17" and luecke["differenz"] < 0
    # Hinweise sind sortiert: hoch zuerst
    assert erg["hinweise"][0]["schwere"] == "hoch"


def test_antworten(ergebnis):
    _, bestand = ergebnis
    erg = gesamt.berechnen(bestand, KONTEXT)
    hid = next(h["id"] for h in erg["hinweise"] if h["art"] == "doppelt")
    erg2 = gesamt.berechnen(bestand, {**KONTEXT, "antworten": {hid: {"art": "erledigt"}}})
    h = next(h for h in erg2["hinweise"] if h["id"] == hid)
    assert not h["offen"]
    assert erg2["kennzahlen"]["hinweise_offen"] == erg["kennzahlen"]["hinweise_offen"] - 1


def test_monate_und_kategorien(ergebnis):
    erg, _ = ergebnis
    nov = next(m for m in erg["monate"] if m["monat"] == "2026-11")
    assert nov["einnahmen"] == 3605.0  # Gehalt + Kindergeld, Umbuchungen zählen nicht
    assert nov["sparen"] == 100.0
    assert nov["fix"] > 1000
    assert erg["monate"][-1]["laufend"]
    namen = [k["name"] for k in erg["kategorien"]["12m"]["kategorien"]]
    assert "Wohnen" in namen and "Lebensmittel" in namen
    assert erg["kategorien"]["verlauf"]["monate"][-1] == "2026-12"


def test_konten_und_prognose(ergebnis):
    erg, _ = ergebnis
    giro = next(k for k in erg["konten"] if k["name"] == beispiel.GIRO)
    assert giro["typ"] == "Girokonto" and giro["kontostand"] is not None and giro["verlauf"]
    paypal = next(k for k in erg["konten"] if k["name"] == beispiel.PAYPAL)
    assert paypal["kontostand"] is None and paypal["typ"] == "PayPal"
    prog = erg["prognose"]
    assert prog["konten"] == [beispiel.GIRO]
    assert any(e["name"] == "Muster GmbH" and e["betrag"] > 0 for e in prog["ereignisse"])


def test_steuer_und_erstattungen(ergebnis):
    erg, _ = ergebnis
    j2026 = next(s for s in erg["steuer"] if s["jahr"] == "2026")
    hw = next(a for a in j2026["arten"] if a["art"] == "handwerker")
    assert hw["summe"] == 1250.0 and hw["max_ermaessigung"] == 250.0
    kita = next(a for a in j2026["arten"] if a["art"] == "kinderbetreuung")
    assert kita["summe"] == 180.0 * 11
    j2025 = next(s for s in erg["steuer"] if s["jahr"] == "2025")
    assert next(a for a in j2025["arten"] if a["art"] == "spende")["bis_300"] == 1
    amazon = next(e for e in erg["erstattungen"] if e["name"].startswith("Amazon"))
    assert amazon["kauf"]["datum"] == "2026-10-24"
    assert not any(e["name"].startswith("Gemeindewerke") for e in erg["erstattungen"])  # Rücklastschrift


def test_ids_stabil(ergebnis):
    erg, bestand = ergebnis
    bekannt = erg["_bekannte_vertraege"]
    erg2 = gesamt.berechnen(bestand, {**KONTEXT, "bekannte_vertraege": bekannt})
    assert {v["id"] for v in erg["vertraege"]} == {v["id"] for v in erg2["vertraege"]}


def test_anpassungen(ergebnis):
    erg, bestand = ergebnis
    netflix = vertrag(erg, "NETFLIX")
    anp = {"vertraege": {netflix["id"]: {"name": "Netflix Familie", "kategorie": "Freizeit/Video"}},
           "regeln": [{"text": "aral", "kategorie": "Auto/Tanken"}]}
    erg2 = gesamt.berechnen(bestand, {**KONTEXT, "anpassungen": anp,
                                      "bekannte_vertraege": erg["_bekannte_vertraege"]})
    v = next(v for v in erg2["vertraege"] if v["id"] == netflix["id"])
    assert v["name"] == "Netflix Familie" and v["unterkategorie"] == "Video"
    assert any(k["name"] == "Auto" for k in erg2["kategorien"]["12m"]["kategorien"])


def test_zusammenfuehren_ohne_doppelte():
    bestand: dict = {}
    daten = beispiel.haushalt()
    erst = bu.zusammenfuehren(bestand, daten[:300], "2026-06-01")
    assert erst["neu"] == 300
    zweit = bu.zusammenfuehren(bestand, daten, beispiel.STAND)
    assert zweit["neu"] == len(daten) - 300 and len(bestand) == len(daten)
    # Finanzguru ändert eine Kategorie → Buchung wird aktualisiert, nicht verdoppelt
    neu = copy.deepcopy(daten)
    neu[5]["haupt"] = "Anders"
    dritt = bu.zusammenfuehren(bestand, neu, beispiel.STAND)
    assert dritt["neu"] == 0 and dritt["geaendert"] == 1
    # fehlt eine Buchung im Zeitraum des neuen Exports, gilt sie als entfernt
    weg = neu.pop(10)
    viert = bu.zusammenfuehren(bestand, neu, beispiel.STAND)
    assert viert["entfernt"] == 1 and bestand[f"fg:{weg['id']}"]["entfernt"] == beispiel.STAND
    assert len(bu.aktiv(bestand)) == len(neu)


def test_zusammenfuehren_ohne_id():
    bestand: dict = {}
    daten = beispiel.haushalt()
    for b in daten:
        b["id"] = ""
    daten.append(dict(daten[-1]))  # zwei gleiche Buchungen am selben Tag bleiben zwei
    z = bu.zusammenfuehren(bestand, daten, beispiel.STAND)
    assert z["neu"] == len(daten)
    assert bu.zusammenfuehren(bestand, daten, beispiel.STAND)["neu"] == 0


def test_suche_und_auszug(ergebnis):
    erg, _ = ergebnis
    liste = erg["_buchungen"]
    treffer = bu.suchen(liste, {"suche": "netflix", "pro_seite": 5})
    assert treffer["anzahl"] == 23 and len(treffer["buchungen"]) == 5 and treffer["seiten"] == 5
    assert treffer["buchungen"][0]["vertrag"]
    minus = bu.suchen(liste, {"suche": "amazon -erstattung", "richtung": "ein"})
    assert minus["anzahl"] == 0
    kat = bu.suchen(liste, {"kategorie": "Lebensmittel", "von": "2026-11-01", "bis": "2026-11-30"})
    assert kat["anzahl"] == 4 and kat["summe_ein"] == 0
    a = bu.auszug(liste, beispiel.GIRO, "2026-11")
    assert a["anfang"] is not None and a["ende"] is not None
    assert round(a["anfang"] + a["ein"] - a["aus"], 2) == a["ende"]
    assert all(z["stand"] is not None for z in a["buchungen"])
