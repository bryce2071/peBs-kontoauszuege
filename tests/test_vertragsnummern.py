"""Verträge an der Nummer im Verwendungszweck erkennen – erfundene Daten (Musterversicherung, Funkfix, Musterdorf).

Hintergrund: Versicherer ziehen oft alle Verträge eines Kunden über dieselbe Gläubiger-ID und dasselbe Mandat ein
(Sammelmandat). Dann darf aus der Zusatz-Krankenversicherung und der Kfz-Versicherung keine „Preiserhöhung“ eines
einzigen Vertrags werden.
"""

import datetime as dt

from beispiel import _b

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, pruefungen, vertraege

STAND = "2026-12-20"
KONTEXT = {"heute": STAND, "stand": STAND, "puffer": 0, "ablage": "Drive › finanzguru export"}
GL = "DE00ZZZ00000000001"  # erfundene Gläubiger-ID des Versicherers
VERS = "Musterversicherung"


def _monate(von: str, bis: str, tag: int):
    d = dt.date.fromisoformat(von).replace(day=1)
    ende = dt.date.fromisoformat(bis)
    while d <= ende:
        yield d.replace(day=min(tag, 28)).isoformat()
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _sepa_alt(text: str, mref: str, eref: str) -> str:
    """Buchungstext im alten Format mit SEPA-Feldern."""
    return f"{VERS} AG SEPA-BASISLASTSCHRIFT SVWZ+ OTHR sonstige Zahlung {text} EREF+ {eref} MREF+ {mref}CRED+ {GL}"


def _versicherer() -> list[dict]:
    aus: list[dict] = []
    vers = {"haupt": "Versicherungen", "konto": "Musterbank Giro"}
    # Kfz-Versicherung, jährlich im Dezember, Beitrag ändert sich jedes Jahr (Sammelmandat M-100)
    for i, (datum, betrag) in enumerate((("2023-12-14", 510.20), ("2024-12-16", 630.40), ("2025-12-15", 440.10),
                                         ("2026-12-14", 440.10))):
        zweck = f"Kfz-Versicherung 75330000001 BTR. 12/{datum[2:4]} {betrag:.2f}. EUR".replace(".", ",", 1)
        if datum < "2025-02-01":
            zweck = _sepa_alt(zweck, "M-100", f"7400{i}0000001")
        aus.append(_b(datum, -betrag, VERS, zweck, unter="KFZ-Versicherung", mandat="M-100", gl=GL,
                      umsatzart="SEPA-Lastschrift", **vers))
    # Zusatz-Krankenversicherung, jährlich im Oktober, eigenes Mandat beim selben Gläubiger; 2026 neue Nummer
    for jahr in (2023, 2024, 2025):
        zweck = f"0815000222 Erika Muster / Beitr 01.10.{jahr}-30.09.{jahr + 1} / Tarif ZX /"
        if jahr < 2025:
            zweck = _sepa_alt(zweck, "M-200", f"VG{jahr}0001")
        aus.append(_b(f"{jahr}-10-01", -27.0, f"{VERS} Krankenversicherung", zweck,
                      unter="Private Krankenversicherung", mandat="M-200", gl=GL, umsatzart="SEPA-Lastschrift", **vers))
    aus.append(_b("2026-10-01", -27.0, f"{VERS} Krankenversicherung",
                  "Reisekrankenvers. 97300000333 (bisher:0815000222) BTR. 10/26 27,00. EUR",
                  unter="Private Krankenversicherung", mandat="M-201", gl=GL, umsatzart="SEPA-Lastschrift", **vers))
    # Zwei Unfallversicherungen, monatlich, Sammelmandat M-100 – drei Exportformate: alt (Nummer am Wort),
    # Übergang ohne Mandat (Zeilenumbruch im Text), neu
    for nummer, betrag, tag in (("75190000001", 26.03, 11), ("75190000002", 26.29, 1)):
        for datum in _monate("2024-01-01", "2026-12-15", tag):
            if datum < "2025-03-01":
                zweck = _sepa_alt(f"Unfallversicherung mit Beitragsrueckzahlung{nummer} BTR. {datum[5:7]}/"
                                  f"{datum[2:4]} 26,03. EUR", "M-100", f"6{datum.replace('-', '')}")
                art, mandat, gl = "SEPA-Lastschrift", "M-100", GL
            elif datum < "2025-08-01":
                zweck = (f"SEPA-UMSATZ Unfallversicherung mit Beitragsruec kzahlung {nummer} BTR. "
                         f"{datum[5:7]}/{datum[2:4]} Lastschrift")
                art, mandat, gl = "Sonstige", "", ""
            else:
                zweck = f"Unfallversicherung mit Beitragsrueckzahlung {nummer} BTR. {datum[5:7]}/{datum[2:4]}"
                art, mandat, gl = "SEPA-Lastschrift", "M-100", GL
            aus.append(_b(datum, -betrag, VERS, zweck, unter="Unfallversicherung", mandat=mandat, gl=gl,
                          umsatzart=art, **vers))
    return aus


def _funkfix() -> list[dict]:
    """Mobilfunk unter einer Kundennummer: Tarif (Rechnungsnummer jeden Monat neu) und ein Ratenplan fürs Tablet."""
    aus: list[dict] = []
    for i, datum in enumerate(_monate("2025-01-01", "2026-12-15", 25)):
        betrag = 25.0 if datum < "2025-09-01" else 27.0 if datum < "2026-05-01" else 32.0
        # einzelne Rechnungen mit Beträgen nah am Ratenplan (Zusatzkosten, anteiliger Monat beim Tarifwechsel)
        betrag = {"2025-03-25": 40.0, "2026-04-25": 33.33}.get(datum, betrag)
        aus.append(_b(datum, -betrag, "Funkfix", f"Funkfix Kundennummer 2200000001 Rechnung {7600000000 + i * 37}",
                      haupt="Wohnen", unter="Mobilfunk", mandat="FF-1", gl="DE00ZZZ00000000002",
                      umsatzart="SEPA-Lastschrift"))
    for n, datum in enumerate(_monate("2026-04-01", "2026-12-15", 15), start=1):
        aus.append(_b(datum, -37.0, "Funkfix", f"Funkfix Kundennummer 2200000001 Rechnung 1460000001 Ratenplan vom "
                      f"24.03.2026 - Abbuchung {n}/36", haupt="Wohnen", unter="Mobilfunk", mandat="FF-1",
                      gl="DE00ZZZ00000000002", umsatzart="SEPA-Lastschrift"))
    return aus


def _gehalt() -> list[dict]:
    """Gehalt mit Personalnummer, schwankend, mit Urlaubs- und Weihnachtsgeld."""
    aus: list[dict] = []
    for i, datum in enumerate(_monate("2024-01-01", "2026-11-30", 28)):
        betrag = 2600.0 + (i % 5) * 37.5 + (1300.0 if datum[5:7] in ("06", "11") else 0.0)
        aus.append(_b(datum, betrag, "Musterdorf Markt GmbH", f"Lohn/Gehalt 00123456/{datum[:4]}{datum[5:7]}",
                      haupt="Einnahmen", unter="Lohn / Gehalt", umsatzart="Ueberweisung"))
    return aus


def _ergebnis(*teile: list[dict]) -> dict:
    bestand: dict = {}
    bu.zusammenfuehren(bestand, [b for t in teile for b in t], STAND)
    return gesamt.berechnen(bestand, KONTEXT)


def _mit(erg: dict, text: str) -> list[dict]:
    return [v for v in erg["vertraege"] if text in v["name"]]


def test_vertragsnummern_im_text():
    nummern, paare = vertraege.vertragsnummern(
        "Reisekrankenvers. 97300000333 (bisher:0815000222) BTR. 10/26 27,00. EUR")
    assert nummern == ["97300000333", "815000222"] and paare == [("97300000333", "815000222")]
    # SEPA-Felder (End-to-End, Mandat, Gläubiger), Datum und Telefonnummer zählen nicht – führende Nullen schon
    text = _sepa_alt("RV 00770000111 Beitrag vom 01.10.2025 Hotline +49 511 1234567", "20040000001", "7350000001")
    assert vertraege.vertragsnummern(text)[0] == ["770000111"]
    # an ein Wort gehängt, mit Prüfbuchstaben, Bestellnummern nicht
    assert vertraege.vertragsnummern("Unfallversicherung75190000001 BTR. 10/24")[0] == ["75190000001"]
    assert vertraege.vertragsnummern("Krankenvers. 492000253X BTR. 01/26")[0] == ["492000253X"]
    assert vertraege.vertragsnummern("306-4600000-3500000 AMZN Mktp DE")[0] == []
    assert vertraege.vertragsnummern("Lohn/Gehalt 00123456/202603")[0] == ["123456"]


def test_sammelmandat_zwei_vertraege():
    erg = _ergebnis(_versicherer())
    kfz = _mit(erg, "75330000001")
    kv = [v for v in erg["vertraege"] if v["unterkategorie"] == "Private Krankenversicherung"]
    assert len(kfz) == 1 and len(kv) == 1
    kfz, kv = kfz[0], kv[0]
    assert kfz["id"] != kv["id"]
    # Kfz: alle vier Jahresbeiträge mit Vorgeschichte, kein Sprung von 27 € auf 440 €
    assert (kfz["zyklus"], kfz["anzahl"], kfz["betrag"], kfz["status"]) == ("jährlich", 4, 440.1, "aktiv")
    assert kfz["erste"] == "2023-12-14"
    assert all(p["alt"] > 100 for p in kfz["preisaenderungen"])
    assert [(p["alt"], p["neu"]) for p in kfz["preisaenderungen"]] == [(510.2, 630.4), (630.4, 440.1)]
    # Zusatz-KV: neue Nummer „(bisher: …)“ setzt die Reihe fort – kein „ausgeblieben“
    assert (kv["zyklus"], kv["anzahl"], kv["betrag"], kv["status"]) == ("jährlich", 4, 27.0, "aktiv")
    assert kv["letzte"] == "2026-10-01" and not kv["preisaenderungen"]
    hinweise = [h for h in erg["hinweise"] if h.get("vertrag") in (kfz["id"], kv["id"])]
    assert not [h for h in hinweise if h["art"] in ("preiserhoehung", "ausgeblieben", "hoeher")]


def test_gleicher_name_bekommt_art_und_nummer():
    erg = _ergebnis(_versicherer())
    namen = sorted(v["name"] for v in erg["vertraege"] if v["name"].startswith(VERS + " "))
    assert f"{VERS} Kfz-Versicherung 75330000001" in namen
    assert f"{VERS} Unfallversicherung 75190000001" in namen  # „mit Beitragsrückzahlung“ gekürzt, Nummer ganz
    assert len(namen) == len(set(namen))


def test_exportformate_ein_vertrag_je_nummer():
    erg = _ergebnis(_versicherer())
    for nummer, betrag in (("75190000001", 26.03), ("75190000002", 26.29)):
        liste = _mit(erg, nummer)
        assert len(liste) == 1, nummer
        v = liste[0]
        assert (v["zyklus"], v["betrag"], v["status"], v["anzahl"]) == ("monatlich", betrag, "aktiv", 36)
        assert v["erste"].startswith("2024-01")


def test_kundennummer_mit_ratenplan():
    erg = _ergebnis(_funkfix())
    tarif = [v for v in erg["vertraege"] if v["betrag"] == 32.0]
    rate = [v for v in erg["vertraege"] if v["betrag"] == 37.0]
    assert len(tarif) == 1 and len(rate) == 1
    tarif, rate = tarif[0], rate[0]
    # Tarifwechsel 27 → 32 € gehört zum Tarif; der Ratenplan ist ein eigener Vertrag, kein „+37 %“, und keine
    # Tarifrechnung mit ähnlichem Betrag (40,00 €, 33,33 €) rutscht in den Ratenplan
    assert tarif["erste"] == "2025-01-25" and tarif["status"] == "aktiv"
    # die anteilige Rechnung im Wechselmonat (33,33 €) ist nicht der neue Preis: 27 → 32 € (+18,5 %)
    letzte = tarif["preisaenderungen"][-1]
    assert (letzte["datum"], letzte["alt"], letzte["neu"], letzte["prozent"]) == ("2026-05-25", 27.0, 32.0, 18.5)
    assert all(p["alt"] < 37 and p["neu"] != 33.33 for p in tarif["preisaenderungen"])
    assert rate["erste"] == "2026-04-15" and rate["anzahl"] == 9 and not rate["preisaenderungen"]
    assert {b for _d, b in rate["verlauf"]} == {37.0}


def test_gehalt_mit_sonderzahlungen_ein_vertrag():
    erg = _ergebnis(_gehalt())
    gehalt = [v for v in erg["vertraege"] if v["richtung"] == "einnahme"]
    assert len(gehalt) == 1
    g = gehalt[0]
    assert g["variabel"] and g["zyklus"] == "monatlich" and g["status"] == "aktiv" and g["anzahl"] == 35
    assert g["betrag"] < 3000  # typischer Betrag, nicht das Weihnachtsgeld


def test_nachfolger_nur_bei_gleicher_art():
    """Ohne Nummer: endet ein Vertrag und beginnt beim selben Gläubiger ein anderer, ist das keine Preiserhöhung."""
    aus = []
    for datum in _monate("2025-01-01", "2025-06-30", 3):
        aus.append(_b(datum, -20.0, VERS, "Hausrat Beitrag", haupt="Versicherungen", unter="Hausratversicherung",
                      mandat="M-300", gl=GL, umsatzart="SEPA-Lastschrift"))
    for datum in _monate("2025-07-01", "2026-12-15", 3):
        aus.append(_b(datum, -35.0, VERS, "Haftpflicht Beitrag", haupt="Versicherungen",
                      unter="Haftpflichtversicherung", mandat="M-300", gl=GL, umsatzart="SEPA-Lastschrift"))
    erg = _ergebnis(aus)
    versicherungen = [v for v in erg["vertraege"] if v["kategorie"] == "Versicherungen"]
    assert sorted((v["unterkategorie"], v["status"]) for v in versicherungen) == [
        ("Haftpflichtversicherung", "aktiv"), ("Hausratversicherung", "beendet")]
    assert not any(v["preisaenderungen"] for v in versicherungen)


def test_ausgabe_ohne_interne_felder():
    erg = _ergebnis(_versicherer())
    assert all(not k.startswith("_") for v in erg["vertraege"] for k in v)
    assert pruefungen  # Modul geladen (Hinweise oben geprüft)
