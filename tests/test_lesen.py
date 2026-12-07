"""Zusätzliche Spalten des Exports (Buchungs-ID, Mandat, IBAN nur als Kennung)."""

import datetime as dt

from test_finanzguru import KOPF, xlsx

from custom_components.pebs_kontoauszuege import finanzguru as fg


def zeile(**werte):
    basis = {"Buchungstag": dt.date(2026, 11, 3), "Name Referenzkonto": "Musterbank Giro 1234567", "Betrag": -150.0,
             "Kontostand": 980.5, "Beguenstigter/Auftraggeber": "Stadtwerke Musterstadt",
             "Verwendungszweck": "Abschlag Strom", "Referenzkonto": "DE00 1234 5678 0001 2345 67",
             "IBAN Beguenstigter/Auftraggeber": "DE99123456780009876543", "Mandatsreferenz": "MD-STROM",
             "Glaeubiger-ID": "DE00ZZZ00000000002", "Buchungs-ID": "abc-1", "Analyse-Betrag": -150.0,
             "Notiz": "Abschlag", "Tags": "Haus"}
    basis.update(werte)
    return [basis.get(k) for k in KOPF]


def test_zusatzspalten():
    erg = fg.lesen(xlsx([zeile(), zeile(**{"Buchungs-ID": "abc-2", "Analyse-Betrag": "Ausgaben"})]))
    assert erg["fehlende_spalten"] == []
    a, b = erg["buchungen"]
    assert a["id"] == "abc-1" and a["mandat"] == "MD-STROM" and a["notiz"] == "Abschlag" and a["tags"] == "Haus"
    assert a["konto"] == "Musterbank Giro" and a["kontostand"] == 980.5
    # IBANs nur als Prüfsumme, gleiche IBAN mit/ohne Leerzeichen → gleiche Kennung
    assert len(a["gegen_kennung"]) == 12 and "DE99" not in str(a)
    assert a["konto_kennung"] == fg.kennung("DE00123456780001234567")
    assert a["analyse_betrag"] == -150.0 and b["analyse_art"] == "ausgaben"


def test_alte_exporte_ohne_zusatzspalten():
    kopf = [k for k in KOPF if k not in ("Buchungs-ID", "Mandatsreferenz", "Notiz", "Tags")]
    werte = zeile()
    erg = fg.lesen(xlsx([[w for k, w in zip(KOPF, werte, strict=True) if k in kopf]], kopf=kopf))
    assert erg["buchungen"][0]["id"] == "" and erg["buchungen"][0]["mandat"] == ""
    assert erg["fehlende_spalten"] == []
