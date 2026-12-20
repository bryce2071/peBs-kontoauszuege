"""Buchungstext für die Karte (ab 1.31.0): SEPA-Angaben nur, wenn vorhanden – erfundene Daten."""

import beispiel

from custom_components.pebs_kontoauszuege import buchungen as bu


def _uid(b):
    return {**b, "uid": "fg:" + (b.get("id") or "x")}


def test_lastschrift_mit_sepa_angaben():
    b = beispiel._b("2026-11-01", -42.0, "Stadtwerke Musterstadt", "Abschlag Strom 11/2026", "Wohnen", "Strom",
                    mandat="MD-STROM", gl="DE00ZZZ00000000002", bid="T1")
    b["eref"] = "E2E-0001-MUSTER"
    k = bu.kurz(_uid(b))
    assert k["mandatsreferenz"] == "MD-STROM"
    assert k["glaeubiger_id"] == "DE00ZZZ00000000002"
    assert k["eref"] == "E2E-0001-MUSTER"
    assert k["mandat"] is True  # bleibt ein Ja/Nein für andere Integrationen
    assert k["zweck"] == "Abschlag Strom 11/2026"


def test_ueberweisung_ohne_sepa_angaben():
    b = beispiel._b("2026-11-02", -35.0, "Praxis Muster", "Rechnung 4711 Kunde 0815", "Gesundheit", "Arzt",
                    umsatzart="Ueberweisung", bid="T2")
    b["eref"] = "NOTPROVIDED"
    k = bu.kurz(_uid(b))
    for feld in ("mandatsreferenz", "glaeubiger_id", "eref"):
        assert feld not in k
    assert k["mandat"] is False


def test_platzhalter_und_iban_werden_nicht_gezeigt():
    b = beispiel._b("2026-11-03", -9.99, "Muster Abo GmbH", "Abo", "Freizeit", "Abos", mandat="nicht angegeben",
                    bid="T3")
    b["eref"] = "DE12 3456 7890 1234 5678 90"
    k = bu.kurz(_uid(b))
    assert "mandatsreferenz" not in k
    assert k["eref"] == "DE…7890"
