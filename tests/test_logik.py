"""Erkennung, Auswertung und Prüfungen am erfundenen Haushalt aus beispiel.py."""

import copy

import beispiel
import pytest

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, kategorien, vertraege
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


@pytest.mark.parametrize("mit_zuletzt", [True, False])
def test_ids_bleiben_bei_mehreren_frueheren_kennungen(ergebnis, mit_zuletzt):
    """Hat ein Vertrag mehrere frühere Kennungen mit denselben Buchungen (z. B. aus älteren Versionen), bleibt er bei
    der zuletzt vergebenen – auch ohne „zuletzt“ (gemerkt vor 1.28.2: dann die vorn gemerkte). Bis 1.28.1 bekam er die
    zuletzt eingetragene und wechselte je nach Reihenfolge, von Lauf zu Lauf."""
    erg, bestand = ergebnis
    netflix = vertrag(erg, "NETFLIX")
    bekannt = {k: {kk: vv for kk, vv in v.items() if mit_zuletzt or kk != "zuletzt"}
               for k, v in erg["_bekannte_vertraege"].items()}
    # frühere Kennungen mit denselben Buchungen, hinten gemerkt (wie nicht mehr gefundene Verträge)
    for alt in ("vfrueher0001", "vfrueher0002"):
        bekannt[alt] = {"erstmals": "2026-01-01", "uids": list(bekannt[netflix["id"]]["uids"]), "name": "früher"}
    for _ in range(3):
        erg2 = gesamt.berechnen(bestand, {**KONTEXT, "bekannte_vertraege": bekannt})
        assert vertrag(erg2, "NETFLIX")["id"] == netflix["id"]
        assert {v["id"] for v in erg2["vertraege"]} == {v["id"] for v in erg["vertraege"]}
        bekannt = erg2["_bekannte_vertraege"]
        assert bekannt[netflix["id"]]["zuletzt"] == beispiel.STAND and "vfrueher0001" in bekannt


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


def test_eigene_namen(ergebnis):
    """Eigene Namen je Buchung oder für alle einer Gegenpartei; Verträge und Händler bleiben beim Original."""
    erg, bestand = ergebnis
    netflix = sorted((b for b in erg["_buchungen"] if b["gegenpartei"] == "NETFLIX.COM"), key=lambda b: b["datum"])
    einzeln = netflix[-1]["uid"]
    namen = kategorien.namen_setzen([], "netflix.com DE…1234", "Streaming Familie")  # Schreibweise, IBAN egal
    namen = kategorien.namen_setzen(namen, "Amazon EU S.a.r.l.", "Versandhändler")
    namen = kategorien.namen_setzen(namen, "AMAZON EU S.A.R.L.", "Online-Händler")  # ersetzt statt doppelt
    assert [(n["gegenpartei"], n["name"]) for n in namen] == [("netflix.com", "Streaming Familie"),
                                                               ("AMAZON EU S.A.R.L.", "Online-Händler")]
    assert [n["name"] for n in kategorien.namen_setzen(namen, "Netflix.com", "")] == ["Online-Händler"]
    assert kategorien.namen_setzen(namen, "", "Ohne Gegenpartei") == namen

    anp = {"buchungen": {einzeln: {"name": "Netflix Geschenk"}}, "namen": namen}
    erg2 = gesamt.berechnen(bestand, {**KONTEXT, "anpassungen": anp,
                                      "bekannte_vertraege": erg["_bekannte_vertraege"]})
    liste = erg2["_buchungen"]
    alle = bu.suchen(liste, {"suche": "streaming familie", "pro_seite": 100})
    assert alle["anzahl"] == len(netflix) - 1  # der eigene Name einer Buchung geht vor
    assert {(b["name_eigen"], b["name_quelle"], b["gegenpartei"]) for b in alle["buchungen"]} == {
        ("Streaming Familie", "alle", "NETFLIX.COM")}
    geschenk = bu.suchen(liste, {"suche": "geschenk"})["buchungen"]
    assert [(b["id"], b["name_eigen"], b["name_quelle"]) for b in geschenk] == [(einzeln, "Netflix Geschenk",
                                                                                  "buchung")]
    assert bu.suchen(liste, {"suche": "netflix.com"})["anzahl"] == len(netflix)  # das Original bleibt auffindbar
    ohne = bu.suchen(liste, {"suche": "rewe", "pro_seite": 1})["buchungen"][0]
    assert (ohne["name_eigen"], ohne["name_quelle"]) == ("", "")
    assert any(z["name_eigen"] == "Netflix Geschenk" for z in bu.auszug(liste, beispiel.GIRO, "2026-11")["buchungen"])
    assert any(z["name_eigen"] == "Streaming Familie" for z in bu.auszug(liste, beispiel.GIRO, "2026-10")["buchungen"])
    # Buchungsnahe Listen zeigen den eigenen Namen, Verträge und Händler-Auswertung das Original
    assert any(e["name"] == "Online-Händler" for e in erg2["erstattungen"])
    assert not any(h["name"] == "Online-Händler" for h in erg2["haendler"])
    assert vertrag(erg2, "NETFLIX")["id"] == vertrag(erg, "NETFLIX")["id"]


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


def test_auszug_alle_konten(ergebnis):
    erg, _ = ergebnis
    liste = erg["_buchungen"]
    a = bu.auszug_alle(liste, "2026-11")
    konten = {b["konto"] for b in liste}
    einzeln = {k: bu.auszug(liste, k, "2026-11") for k in konten}
    assert a["konto"] == "" and a["anzahl"] == sum(e["anzahl"] for e in einzeln.values()) == len(a["buchungen"])
    assert a["konten"] > 1 and [z["datum"] for z in a["buchungen"]] == sorted(z["datum"] for z in a["buchungen"])
    # je Konto dieselben Buchungen in derselben Folge mit demselben Stand wie im einzelnen Auszug
    for k, e in einzeln.items():
        assert [z for z in a["buchungen"] if z["konto"] == k] == e["buchungen"]
    # Summen ohne Umbuchungen; mit ihnen ergeben sie die Summen der einzelnen Auszüge
    umb = a["umbuchungen"]
    assert umb["aus"]["anzahl"] > 0
    assert round(a["ein"] + umb["ein"]["summe"], 2) == round(sum(e["ein"] for e in einzeln.values()), 2)
    assert round(a["aus"] + umb["aus"]["summe"], 2) == round(sum(e["aus"] for e in einzeln.values()), 2)
    s = bu.suchen(liste, {"von": "2026-11-01", "bis": "2026-11-30"})
    assert (a["ein"], a["aus"], a["saldo"]) == (s["summe_ein"], s["summe_aus"], s["saldo"])
    monate = sum(m["anzahl"] for e in bu.auszuege_liste(liste) for m in e["monate"] if m["monat"] == "2026-11")
    assert monate == a["anzahl"]


def test_neue_buchungs_ids_und_umbenanntes_konto():
    """Vergibt Finanzguru neue Buchungs-IDs (und heißt ein Konto anders), bleibt jede Buchung einmal da."""
    bestand: dict = {}
    daten = beispiel.haushalt()
    for b in daten:
        b["konto_kennung"] = "k-" + b["konto"][:5]
    bu.zusammenfuehren(bestand, daten, beispiel.STAND)
    anp_uid = next(iter(bestand))
    neu = copy.deepcopy(daten)
    for b in neu:
        b["id"] = "neu-" + b["id"]
        b["konto"] = b["konto"].replace("Musterbank", "Muster Bank")
    z = bu.zusammenfuehren(bestand, neu, beispiel.STAND)
    assert z["neu"] == 0 and z["entfernt"] == 0
    assert len(bu.aktiv(bestand)) == len(daten) and anp_uid in bestand
    assert bestand[anp_uid]["konto"].startswith("Muster Bank")


def test_bargeldkonten_und_gebuehren():
    """Mit Bargeld-Konto ist die Abhebung ein Übertrag; das Automatenentgelt zählt als Gebühr."""
    from custom_components.pebs_kontoauszuege import auswertung

    daten = beispiel.haushalt()
    daten.append({**daten[0], "id": "B1", "datum": "2026-11-20", "betrag": -301.0, "gegenpartei": "Bargeld Abhebung",
                  "zweck": "GA Musterstadt Auszahlung 300,00 EUR Entgelt 1,00 EUR", "umsatzart": "Barentnahme",
                  "haupt": "Sparen", "unter": "Sparen", "kontostand": None, "konto": beispiel.GIRO})
    daten.append({**daten[0], "id": "B2", "datum": "2026-11-20", "betrag": 300.0, "gegenpartei": "",
                  "zweck": "Abhebung", "umsatzart": "Sonstige", "haupt": "", "unter": "", "kontostand": None,
                  "konto": "Bargeld Erika"})
    daten.append({**daten[0], "id": "B3", "datum": "2026-11-21", "betrag": -45.0, "gegenpartei": "Wochenmarkt",
                  "zweck": "", "umsatzart": "Sonstige", "haupt": "Lebensmittel", "unter": "Markt", "kontostand": None,
                  "konto": "Bargeld Erika"})
    bestand: dict = {}
    bu.zusammenfuehren(bestand, daten, beispiel.STAND)
    erg = gesamt.berechnen(bestand, KONTEXT)
    nov = next(m for m in erg["monate"] if m["monat"] == "2026-11")
    nov_ohne = next(m for m in ergebnis_ohne_bargeld()["monate"] if m["monat"] == "2026-11")
    assert round(nov["ausgaben"] - nov_ohne["ausgaben"], 2) == 45.0  # nur der Einkauf, nicht die Abhebung
    assert nov["sparen"] == nov_ohne["sparen"]
    assert round(nov["gebuehren"] - nov_ohne["gebuehren"], 2) == 1.0 and nov["bargeld"] >= 301.0
    assert any(k["typ"] == "Bargeld" for k in erg["konten"])
    assert auswertung.LIQUIDE and "Bargeld" not in auswertung.LIQUIDE


def ergebnis_ohne_bargeld():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt(), beispiel.STAND)
    return gesamt.berechnen(bestand, KONTEXT)


def test_zufaellige_gleiche_kaeufe_sind_kein_vertrag():
    daten = beispiel.haushalt()
    for i, d in enumerate(["2024-03-10", "2025-03-11", "2026-03-09"]):
        daten.append({**daten[0], "id": f"Z{i}", "datum": d, "betrag": -19.99, "gegenpartei": "Modehaus Muster",
                      "zweck": "Kartenzahlung", "umsatzart": "Kartenzahlung", "haupt": "Shopping",
                      "unter": "Kleidung", "kontostand": None, "mandat": "", "glaeubiger": ""})
    bestand: dict = {}
    bu.zusammenfuehren(bestand, daten, beispiel.STAND)
    erg = gesamt.berechnen(bestand, KONTEXT)
    assert not any(v["name"].startswith("Modehaus") for v in erg["vertraege"])


def test_gewinnsparen_ist_sparen_und_suche_ueber_wortgrenzen():
    """Gewinnsparen der eigenen Bank ist keine Gebühr; „mediamarkt“ findet auch „Media Markt“."""
    from custom_components.pebs_kontoauszuege import kategorien

    los = beispiel._b("2026-11-02", -30.0, "Musterbank Gewinnsparen", "Los 12345", haupt="Bankgebühren",
                      unter="Kontoführung")
    abschluss = beispiel._b("2026-11-30", -9.5, "Musterbank", "Rechnungsabschluss per 30.11.2026",
                            umsatzart="Abschluss")
    assert not kategorien.ist_gebuehr(los) and kategorien.gebuehr_betrag(los) == 0
    assert kategorien.einordnen(los)["unter"] == "Gewinnsparen"
    assert kategorien.ist_gebuehr(abschluss)
    daten = beispiel.haushalt() + [los, abschluss,
                                   beispiel._b("2026-11-12", 24.99, "Media Markt E-Business GmbH", "Gutschrift Retoure",
                                               umsatzart="Gutschrift")]
    bestand: dict = {}
    bu.zusammenfuehren(bestand, daten, beispiel.STAND)
    erg = gesamt.berechnen(bestand, KONTEXT)
    nov = next(m for m in erg["monate"] if m["monat"] == "2026-11")
    nov_ohne = next(m for m in ergebnis_ohne_bargeld()["monate"] if m["monat"] == "2026-11")
    assert round(nov["gebuehren"] - nov_ohne["gebuehren"], 2) == 9.5
    assert round(nov["sparen"] - nov_ohne["sparen"], 2) == 30.0
    treffer = bu.suchen(erg["_buchungen"], {"suche": "mediamarkt", "richtung": "ein"})
    assert treffer["anzahl"] == 1 and treffer["buchungen"][0]["betrag"] == 24.99


def _leasing(doppelt_zurueck: bool = False) -> dict:
    daten = [("2025-08-11", 325.65), ("2025-09-05", 325.65), ("2025-10-15", 325.65), ("2025-12-05", 363.24),
             ("2026-01-14", 363.24), ("2026-02-06", 363.24), ("2026-03-06", 363.24), ("2026-04-10", 363.24),
             ("2026-05-08", 363.24), ("2026-06-11", 363.24), ("2026-07-10", 363.24), ("2026-08-07", 363.24),
             ("2026-09-07", 363.24), ("2026-10-13", 363.24), ("2026-11-09", 363.24), ("2026-11-13", 363.24),
             ("2026-12-04", 363.24)]
    extra = [beispiel._b(d, -b, "Leasing Muster", f"Rechnung {4000000 + (14 if i == 15 else i)}", haupt="Mobilität",
                         unter="Leasing", umsatzart="SEPA-Lastschrift", mandat="M-1", gl="DE00ZZZ0001", bid=f"L{i}")
             for i, (d, b) in enumerate(daten)]
    if doppelt_zurueck:
        extra.append(beispiel._b("2026-11-20", 363.24, "Leasing Muster", "Erstattung", umsatzart="Gutschrift",
                                 bid="L99"))
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt() + extra, beispiel.STAND)
    return gesamt.berechnen(bestand, KONTEXT)


def test_doppelte_abbuchung_mit_gleicher_rechnungsnummer():
    """Eine doppelte Abbuchung verhindert den Vertrag nicht und wird gemeldet – bis die Erstattung kommt."""
    erg = _leasing()
    v = vertrag(erg, "Leasing Muster")
    assert v["zyklus"] == "monatlich" and v["status"] == "aktiv" and v["zusatz"] == [["2026-11-13", 363.24]]
    assert sum(1 for b in erg["_buchungen"] if b.get("_vertrag") == v["id"]) == 17
    h = next(h for h in erg["hinweise"] if h["art"] == "doppelt" and "Leasing" in h["titel"])
    assert h["schwere"] == "hoch" and h["frist"] == "2027-01-08" and "Rechnungsnummer" in h["text"]
    zurueck = _leasing(doppelt_zurueck=True)["hinweise"]
    assert not [h for h in zurueck if h["art"] == "doppelt" and "Leasing" in h["titel"]]


def test_belege_an_buchungen(ergebnis):
    """Rechnungen aus dem peBs Assistenten an Buchungen: setzen, finden, filtern, wieder lösen."""
    erg, bestand = ergebnis
    strom = sorted((b for b in erg["_buchungen"] if b["gegenpartei"] == "Stadtwerke Musterstadt"),
                   key=lambda b: b["datum"])[-1]
    uid = strom["uid"]
    anp: dict = {"andere": {"notiz": "bleibt"}}
    beleg = {"buchung": uid, "quelle": "pebs_assistent", "id": "d1a2b3c4d5e", "titel": "Stromrechnung Musterstadt",
             "art": "Rechnung", "datum": "2026-11-01", "betrag": "150", "hinweis": "5,00 € mehr bezahlt"}
    aus = bu.belege_setzen(anp, [beleg, {**beleg, "buchung": "fg:gibt-es-nicht"},
                                 {**beleg, "quelle": "Böse Quelle"}], set(bestand))
    assert aus == {"gesetzt": [uid], "entfernt": [], "fehlend": ["fg:gibt-es-nicht"]}
    assert anp[uid]["belege"] == [{"quelle": "pebs_assistent", "id": "d1a2b3c4d5e",
                                   "titel": "Stromrechnung Musterstadt", "art": "Rechnung", "datum": "2026-11-01",
                                   "betrag": 150.0, "hinweis": "5,00 € mehr bezahlt"}]
    assert bu.belege_setzen(anp, [beleg], set(bestand))["gesetzt"] == []  # unverändert → nichts zu speichern

    erg2 = gesamt.berechnen(bestand, {**KONTEXT, "anpassungen": {"buchungen": anp},
                                      "bekannte_vertraege": erg["_bekannte_vertraege"]})
    liste = erg2["_buchungen"]
    mit = bu.suchen(liste, {"beleg": "mit"})
    assert mit["anzahl"] == 1 and mit["buchungen"][0]["belege"][0]["titel"] == "Stromrechnung Musterstadt"
    assert bu.suchen(liste, {"beleg": "ohne"})["anzahl"] == len(liste) - 1
    assert [b["id"] for b in bu.suchen(liste, {"suche": "stromrechnung"})["buchungen"]] == [uid]
    assert bu.suchen(liste, {"suche": "musterstadt", "pro_seite": 1})["buchungen"][0]["belege"] in ([], mit[
        "buchungen"][0]["belege"])
    assert any(z["belege"] for z in bu.auszug(liste, strom["konto"], strom["datum"][:7])["buchungen"])
    # dieselbe Kennung ein zweites Mal ersetzt; höchstens fünf je Buchung
    for nr in range(6):
        bu.belege_setzen(anp, [{**beleg, "id": f"d{nr}", "titel": f"Rechnung {nr}"}], set(bestand))
    assert [x["id"] for x in anp[uid]["belege"]] == ["d1", "d2", "d3", "d4", "d5"]
    # lösen: ohne Buchung bei allen Buchungen; leere Einträge verschwinden, andere Angaben bleiben
    for nr in range(1, 6):
        assert bu.belege_setzen(anp, [{"quelle": "pebs_assistent", "id": f"d{nr}", "entfernen": True}],
                                set(bestand))["entfernt"] == [uid]
    assert uid not in anp and anp == {"andere": {"notiz": "bleibt"}}


def test_ablage_texte():
    from custom_components.pebs_kontoauszuege import hilfen

    assert hilfen.drive_text("/home/Drive/00 Eingang") == "Synology Drive › Meine Dateien › 00 Eingang"
    assert hilfen.drive_text("/Gemeinsam/Finanzen/finanzguru export/") == \
        "Synology Drive › Gemeinsam › Finanzen › finanzguru export"
    assert hilfen.drive_text("") == "Synology Drive"
    # Eingang des peBs Assistenten: nur, wenn er seinen Import-Ordner beobachtet
    assert hilfen.assistent_eingang({"import_ordner": "/home/Drive/00 Eingang/"}) == "/home/Drive/00 Eingang"
    assert hilfen.assistent_eingang({}) == "/home/Drive/HA Dokumentenimport"
    assert hilfen.assistent_eingang({"import_ordner": "/home/Drive/00 Eingang", "ordner_beobachten": False}) is None
    assert hilfen.assistent_eingang(None) is None



# ---------------------------------------------------------------- „Buchungen“ unter einem Hinweis

KARTE = "Muster Kreditkarte"


def _mehr_als_sonst() -> dict:
    """Mode im November viel teurer als sonst – mit PayPal-Aufladung (Umbuchung in derselben Kategorie), Erstattung,
    aufgeteilter Buchung und einer großen Ausgabe."""
    import random

    r = random.Random(11)
    extra = [beispiel._b(f"2025-{m:02d}-08" if m == 12 else f"2026-{m:02d}-08", -round(r.uniform(30, 55), 2),
                         "Modehaus Muster", "Kartenzahlung", "Lifestyle", "Bekleidung", konto=KARTE,
                         umsatzart="Kartenzahlung", bid=f"M{m}") for m in (12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)]
    extra += [
        beispiel._b("2026-11-06", -250.0, "Schuhhaus Muster", "Einkauf", "Lifestyle", "Bekleidung",
                    konto=beispiel.PAYPAL, umsatzart="Zahlung", bid="N1"),
        # PayPal lädt von der Karte auf: zwei Umbuchungen, die Finanzguru auch „Lifestyle“ nennt
        beispiel._b("2026-11-06", -250.0, "PayPal Europe", "PayPal Aufladung", "Lifestyle", "Bekleidung", konto=KARTE,
                    umbuchung=True, bid="N2"),
        beispiel._b("2026-11-06", 250.0, KARTE, "Automatische Aufladung", "Lifestyle", "Bekleidung",
                    konto=beispiel.PAYPAL, umbuchung=True, umsatzart="", bid="N3"),
        beispiel._b("2026-11-09", -95.5, "Modehaus Muster", "Kartenzahlung", "Lifestyle", "Bekleidung", konto=KARTE,
                    umsatzart="Kartenzahlung", bid="N4"),
        # aufgeteilt: das Original zählt nicht, die Teile mit eigener Kategorie
        beispiel._b("2026-11-14", -120.0, "Kaufhaus Muster", "Einkauf", "Lifestyle", "Bekleidung", konto=KARTE,
                    umsatzart="Kartenzahlung", split="Original", bid="N5"),
        beispiel._b("2026-11-14", -80.0, "Kaufhaus Muster", "Einkauf", "Lifestyle", "Bekleidung", konto=KARTE,
                    umsatzart="Kartenzahlung", split="Teilbuchung", bid="N6"),
        beispiel._b("2026-11-14", -40.0, "Kaufhaus Muster", "Einkauf", "Lebensmittel", "Supermarkt", konto=KARTE,
                    umsatzart="Kartenzahlung", split="Restbetrag", bid="N7"),
        beispiel._b("2026-11-20", 30.0, "Schuhhaus Muster", "Erstattung", "Lifestyle", "Bekleidung",
                    konto=beispiel.PAYPAL, umsatzart="Gutschrift", bid="N8"),
        beispiel._b("2026-11-25", -1800.0, "Möbelhaus Muster", "Einkauf Sofa", "Wohnen", "Möbel", konto=KARTE,
                    umsatzart="Kartenzahlung", bid="N9"),
    ]
    # Abhebung am Automaten mit Entgelt im Text: zählt bei „Bankgebühren“ nur mit dem Entgelt
    extra.append(beispiel._b("2026-10-15", -201.0, "Geldautomat Musterstadt", "Auszahlung 200,00 EUR Entgelt 1,00 EUR",
                             konto=KARTE, umsatzart="Barentnahme", bid="B1"))
    # ein drittes kleines Abo (mit Netflix und Spotify: Hinweis „kleine Abos“)
    extra += [beispiel._b(f"{j}-{m:02d}-20", -2.99, "Musterwolke GmbH", "Speicher-Abo", "Software", "Cloud",
                          konto=KARTE, umsatzart="SEPA-Lastschrift", mandat="MD-WOLKE", gl="DE00ZZZ00000000099",
                          bid=f"W{j}{m:02d}")
              for j, m in [(2025, 12)] + [(2026, m) for m in range(1, 12)]]
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt() + extra, beispiel.STAND)
    return gesamt.berechnen(bestand, KONTEXT)


def test_mehr_als_sonst_zeigt_die_buchungen_des_monats():
    erg = _mehr_als_sonst()
    liste = erg["_buchungen"]
    h = next(h for h in erg["hinweise"] if h["art"] == "ausreisser" and "Lifestyle" in h["titel"])
    assert h["titel"] == "Mehr als sonst: Lifestyle im November 2026"
    assert h["betrag"] == 395.5  # 250 + 95,50 + 80 (Teil) − 30 Erstattung
    assert h["filter"] == {"kategorie": "Lifestyle", "von": "2026-11-01", "bis": "2026-11-30", "auswertung": True}
    r = bu.suchen(liste, h["filter"])
    # genau die Buchungen des Hinweises: Abbuchungen minus Gutschriften = Betrag des Hinweises
    assert round(r["summe_aus"] - r["summe_ein"], 2) == h["betrag"]
    assert sorted(b["id"] for b in r["buchungen"]) == ["fg:N1", "fg:N4", "fg:N6", "fg:N8"]
    # ohne „auswertung“ kämen Umbuchungen und das aufgeteilte Original dazu – die Summe passte nicht
    alle = bu.suchen(liste, {k: v for k, v in h["filter"].items() if k != "auswertung"})
    assert alle["anzahl"] == 7 and round(alle["summe_aus"] - alle["summe_ein"], 2) != h["betrag"]


def test_hinweise_mit_genau_ihren_buchungen():
    erg = _mehr_als_sonst()
    liste = erg["_buchungen"]
    gross = next(h for h in erg["hinweise"] if h["art"] == "gross")
    assert gross["filter"] == {"ids": ["fg:N9"]}
    assert [b["id"] for b in bu.suchen(liste, gross["filter"])["buchungen"]] == ["fg:N9"]
    doppelt = next(h for h in erg["hinweise"] if h["art"] == "doppelt")
    treffer = bu.suchen(liste, doppelt["filter"])
    assert treffer["anzahl"] == 2 and {b["id"] for b in treffer["buchungen"]} == set(doppelt["buchungen"])
    assert all(b["betrag"] == -49.9 for b in treffer["buchungen"])
    # Rücklastschrift: alle Zahlungen der Gegenpartei, die Rücklastschrift selbst dabei
    rueck = next(h for h in erg["hinweise"] if h["art"] == "ruecklastschrift")
    assert rueck["filter"] == {"suche": "Gemeindewerke Musterdorf"}
    ids = {b["id"] for b in bu.suchen(liste, {**rueck["filter"], "pro_seite": 100})["buchungen"]}
    assert set(rueck["buchungen"]) < ids
    # Hinweise zu Verträgen behalten „vertrag“ und brauchen keinen filter
    assert all("filter" not in h for h in erg["hinweise"] if h.get("vertrag"))
    # leere Liste: keine Buchung (nicht alle)
    assert bu.suchen(liste, {"ids": []})["anzahl"] == 0


def test_weitere_hinweise_mit_buchungen():
    """Lücke, Bankgebühren, Mehrfach und kleine Abos zeigen „Buchungen“ – je mit den Buchungen, auf denen sie beruhen."""
    erg = _mehr_als_sonst()
    liste = erg["_buchungen"]
    stand, vor_jahr = beispiel.STAND, "2025-12-01"
    # Lücke: die vorhandenen Buchungen des Kontos vom letzten passenden Tag bis zur Lücke
    lu = erg["pruefungen"]["luecken"][0]
    luecke = next(h for h in erg["hinweise"] if h["art"] == "luecke")
    assert luecke["filter"] == {"konto": beispiel.GIRO, "von": lu["nach"], "bis": lu["bis"]}
    treffer = bu.suchen(liste, {**luecke["filter"], "pro_seite": 100})["buchungen"]
    assert treffer and all(b["konto"] == beispiel.GIRO and lu["nach"] <= b["datum"] <= lu["bis"] for b in treffer)
    # Bankgebühren: Buchungen mit Entgelt oder Zinsen der 12 Monate – die Abhebung ganz, „summe_gebuehren“ zählt
    # davon nur das Entgelt und ist genau der Betrag des Hinweises
    geb = next(h for h in erg["hinweise"] if h["art"] == "gebuehren")
    assert geb["filter"] == {"gebuehren": True, "von": vor_jahr, "bis": stand}
    r = bu.suchen(liste, geb["filter"])
    assert r["anzahl"] == 13 and r["summe_gebuehren"] == geb["betrag"] == 60.4 and r["summe_aus"] == 260.4
    assert "fg:B1" in {b["id"] for b in bu.suchen(liste, {**geb["filter"], "pro_seite": 100})["buchungen"]}
    assert "summe_gebuehren" not in bu.suchen(liste, {"suche": "geldautomat"})
    # Mehrfach: die Zahlungen beider Verträge im Jahr – zusammen der Betrag des Hinweises
    mehr = next(h for h in erg["hinweise"] if h["art"] == "doppelt_vertrag")
    assert mehr["filter"] == {"vertraege": mehr["vertraege"], "von": vor_jahr, "bis": stand}
    r = bu.suchen(liste, mehr["filter"])
    assert r["anzahl"] == 2 and r["summe_aus"] == mehr["betrag"] == 149.0
    # kleine Abos: Zahlungen genau dieser Verträge in den 12 Monaten, jedes Abo ist dabei
    abos = next(h for h in erg["hinweise"] if h["art"] == "abos")
    assert abos["filter"] == {"vertraege": abos["vertraege"], "von": vor_jahr, "bis": stand}
    treffer = bu.suchen(liste, {**abos["filter"], "pro_seite": 1000})["buchungen"]
    assert {b["vertrag"] for b in treffer} == set(abos["vertraege"])
    assert all(vor_jahr <= b["datum"] <= stand for b in treffer)
    assert bu.suchen(liste, {"vertraege": []})["anzahl"] == 0
    # alle Hinweisarten, die auf Buchungen beruhen, haben „filter“ oder „vertrag“
    ohne = {h["art"] for h in erg["hinweise"] if not h.get("filter") and not h.get("vertrag")}
    assert ohne <= {"prognose", "notgroschen", "giro_viel", "kein_export", "export_alt"}, ohne


def test_im_minus_zeigt_das_konto_im_jahr():
    from custom_components.pebs_kontoauszuege import pruefungen

    konten = [{"name": beispiel.GIRO, "typ": "Girokonto", "negativ_tage": 12, "min_12m": -480.5,
               "min_datum": "2026-06-30", "kontostand": 900.0}]
    h = next(h for h in pruefungen.konto_hinweise(konten, [], 300, "2026-12-01", None) if h["art"] == "minus")
    # die 30 Tage bis zum tiefsten Stand
    assert h["filter"] == {"konto": beispiel.GIRO, "von": "2026-05-31", "bis": "2026-06-30"}


def test_gleiche_offene_hinweise_und_antworten_ohne_auswertung():
    """Ab 1.33.0: Claude hakt einen Hinweis samt offenen Hinweisen derselben Art mit gleichem Titel ab (dieselbe Sache,
    z. B. zwei gleiche Jahresabos); Antworten wirken ohne neue Auswertung – auch das Zurücknehmen."""
    from custom_components.pebs_kontoauszuege import pruefungen

    def h(hid, art, titel, schwere="mittel", betrag=0.0):
        return {"id": hid, "art": art, "titel": titel, "schwere": schwere, "betrag": betrag, "text": "…"}

    hinweise = [h("preiserhoehung:a", "preiserhoehung", "Teurer: Muster-Abo +20,0 %", betrag=-10.0),
                h("preiserhoehung:b", "preiserhoehung", "Teurer: Muster-Abo +20,0 %", betrag=-10.0),
                h("preiserhoehung:c", "preiserhoehung", "Teurer: Musterstrom +5,0 %", betrag=-30.0),
                h("neu:d", "neu", "Teurer: Muster-Abo +20,0 %", schwere="info"),
                h("doppelt:e", "doppelt", "Doppelt abgebucht? Musterladen", schwere="hoch", betrag=-27.43)]
    antworten = {"doppelt:e": {"art": "erledigt", "notiz": "", "zeit": "2026-12-01T10:00:00+01:00"}}
    hinweise = pruefungen.antworten_neu_anwenden(hinweise, antworten, "2026-12-20")
    assert [x["id"] for x in hinweise if not x["offen"]] == ["doppelt:e"]
    assert hinweise[-1]["id"] == "doppelt:e"  # erledigte nach unten

    # gleiche Art und genau derselbe Titel gehören zusammen – nicht der Strom, nicht der Hinweis anderer Art
    assert [x["id"] for x in pruefungen.gleiche_offene(hinweise, "preiserhoehung:b")] == ["preiserhoehung:b",
                                                                                         "preiserhoehung:a"]
    assert [x["id"] for x in pruefungen.gleiche_offene(hinweise, "preiserhoehung:c")] == ["preiserhoehung:c"]
    assert pruefungen.gleiche_offene(hinweise, "doppelt:e") == []  # schon erledigt
    assert pruefungen.gleiche_offene(hinweise, "gibt:es-nicht") == []

    # abhaken (wie von Claude) und zurücknehmen: die alte Antwort verschwindet mit
    for hid in ("preiserhoehung:a", "preiserhoehung:b"):
        antworten[hid] = {"art": "erledigt", "notiz": "Von Claude abgehakt", "zeit": "2026-12-20T17:00:00+01:00",
                          "von": "claude", "auftrag": "q1"}
    hinweise = pruefungen.antworten_neu_anwenden(hinweise, antworten, "2026-12-20")
    assert sorted(x["id"] for x in hinweise if x["offen"]) == ["neu:d", "preiserhoehung:c"]
    assert next(x for x in hinweise if x["id"] == "preiserhoehung:a")["antwort"]["von"] == "claude"
    for hid in ("preiserhoehung:a", "preiserhoehung:b"):
        antworten.pop(hid)
    hinweise = pruefungen.antworten_neu_anwenden(hinweise, antworten, "2026-12-20")
    a = next(x for x in hinweise if x["id"] == "preiserhoehung:a")
    assert a["offen"] and "antwort" not in a

    # „Später“ gilt 30 Tage
    antworten["preiserhoehung:c"] = {"art": "spaeter", "notiz": "", "zeit": "2026-11-01T08:00:00+01:00"}
    hinweise = pruefungen.antworten_neu_anwenden(hinweise, antworten, "2026-12-20")
    assert next(x for x in hinweise if x["id"] == "preiserhoehung:c")["offen"]
