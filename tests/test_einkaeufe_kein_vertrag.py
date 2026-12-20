"""Ab 1.33.2: Lauter verschiedene Bestellungen (peBs Bestellliste) mit verschiedenen Artikeln sind Einkäufe, kein
Vertrag – auch wenn Betrag und Abstand zufällig passen. Erfundene Daten."""

from custom_components.pebs_kontoauszuege import vertraege



def _b(datum, betrag, nr, artikel):
    return {"uid": f"u{datum}", "datum": datum, "betrag": -betrag, "umsatzart": "Kartenzahlung", "_haupt": "online",
            "_unter": "handel", "_bestellung": {"nr": nr, "artikel": artikel}}


ZWEIMONATLICH = {"name": "zweimonatlich"}


def test_verschiedene_bestellungen_sind_kein_vertrag():
    reihe = [_b("2026-03-07", 16.11, "302-0000000-0000001", ["Muster Creme"]),
             _b("2026-04-28", 16.99, "302-0000000-0000002", ["Muster Schärfer"]),
             _b("2026-05-27", 17.00, "302-0000000-0000003", ["Muster Kleber"]),
             _b("2026-07-31", 17.34, "302-0000000-0000004", ["Muster Spray", "Muster Fernbedienung"]),
             _b("2026-09-21", 16.99, "302-0000000-0000005", ["Muster Gehäuse"])]
    assert vertraege._einkaeufe(reihe)
    assert not vertraege._glaubwuerdig(reihe, ZWEIMONATLICH)
    # ohne Zuordnung entscheidet die Regel nichts (wie bisher: ab vier Zahlungen glaubwürdig)
    ohne = [{**b, "_bestellung": None} for b in reihe]
    assert not vertraege._einkaeufe(ohne) and vertraege._glaubwuerdig(ohne, ZWEIMONATLICH)


def test_spar_abo_mit_demselben_artikel_bleibt_vertrag():
    reihe = [_b(f"2026-{m:02d}-05", 12.49, f"302-0000000-00000{m:02d}", ["Muster Kaffeepads 4x"])
             for m in (1, 3, 5, 7, 9)]
    assert not vertraege._einkaeufe(reihe) and vertraege._glaubwuerdig(reihe, ZWEIMONATLICH)
    # dieselbe Bestellnummer mehrfach (z. B. Raten) – nicht entscheiden
    gleich = [{**b, "_bestellung": {"nr": "302-0000000-0000099", "artikel": [f"Muster {i}"]}}
              for i, b in enumerate(reihe)]
    assert not vertraege._einkaeufe(gleich)


def _l(datum, betrag, nr):
    """Lastschrift einer Bestellung beim Sammelhändler (Bestellnummer im Verwendungszweck, nicht in der Bestellliste)."""
    return {"uid": f"l{datum}", "datum": datum, "betrag": -betrag, "umsatzart": "Lastschrift", "mandat": True,
            "_haupt": "online", "_unter": "handel", "_bestellnr": nr}


def test_lastschriften_fremder_bestellungen_sind_kein_vertrag():
    """Bestellungen aus einem anderen Konto beim Händler: dasselbe Mandat, je Zahlung eine neue Bestellnummer."""
    woechentlich = [_l(d, b, f"302-0000000-00001{i:02d}") for i, (d, b) in enumerate(
        [("2026-09-30", 14.44), ("2026-10-08", 14.53), ("2026-10-16", 12.95), ("2026-10-21", 12.99),
         ("2026-11-10", 14.51), ("2026-12-08", 12.98), ("2026-12-16", 11.99)])]
    assert vertraege._einkaeufe(woechentlich)
    assert not vertraege._glaubwuerdig(woechentlich, {"name": "wöchentlich"})
    # zwei Bestellungen im halben Jahr: das Mandat allein macht keinen Vertrag mehr
    halb = [_l("2026-01-16", 5.99, "028-0000000-0000001"), _l("2026-07-09", 5.79, "304-0000000-0000002")]
    assert not vertraege._mandat(halb[0]) and not vertraege._glaubwuerdig(halb, {"name": "halbjährlich"})
    # der Mitgliedsbeitrag mit Nummer „D01-…“ bleibt am Mandat erkennbar
    beitrag = {**_l("2026-08-18", 8.99, "D01-0000000-0000001"), "_beitrag": True}
    assert vertraege._mandat(beitrag)
