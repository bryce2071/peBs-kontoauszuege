"""Suche (kurze Wörter nur am Wortanfang) und Summen der Treffer (jede Zahlung einmal) – erfundene Daten."""

import beispiel
import pytest

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt

KONTEXT = {"heute": "2026-12-07", "stand": beispiel.STAND, "puffer": 300, "ablage": "Drive › finanzguru export"}


def _teil(datum, betrag, haupt, unter, split, bid):
    b = beispiel._b(datum, betrag, "Kaufhaus Muster", "Einkauf", haupt, unter, umsatzart="Kartenzahlung", split=split,
                    bid=bid)
    b["original_id"] = "S1" if split != "Original" else ""
    return b


@pytest.fixture(scope="module")
def ergebnis():
    extra = [
        # App über PayPal bezahlt; PayPal holt das Geld vom Girokonto – eine Umbuchung zwischen eigenen Konten
        beispiel._b("2026-11-03", -24.99, "Ruck Software Ltd", "Jahresabo Ruck Pro", "Software", "Apps",
                    konto=beispiel.PAYPAL, umsatzart="Zahlung", bid="R1"),
        beispiel._b("2026-11-02", -24.99, "PayPal Europe", "PayPal Ruck Software", "Software", "Apps",
                    umbuchung=True, bid="R2"),
        # Kartenzahlung: Ort „Bruckheim“ hängt im Verwendungszweck, Wörter kleben an Nummern
        beispiel._b("2026-11-04", -3.5, "Imbiss Muster", "Kartenzahlung 02.11.2026 EUR 3,50 PAN 0000IMBISS MUSTER "
                    "BRUCKHEIM//BRU002", "Essen & Trinken", "Imbiss", umsatzart="Kartenzahlung", bid="R3"),
        # aufgeteilt: Original und zwei Teile (Referenz-Original-ID)
        _teil("2026-11-14", -120.0, "Lifestyle", "Bekleidung", "Original", "S1"),
        _teil("2026-11-14", -80.0, "Lifestyle", "Bekleidung", "Teilbuchung", "S2"),
        _teil("2026-11-14", -40.0, "Lebensmittel", "Supermarkt", "Restbetrag", "S3"),
    ]
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt() + extra, beispiel.STAND)
    return gesamt.berechnen(bestand, KONTEXT)


@pytest.fixture(scope="module")
def liste(ergebnis):
    return ergebnis["_buchungen"]


def ids(r):
    return sorted(b["id"] for b in r["buchungen"])


def test_kurze_woerter_nur_am_wortanfang(liste):
    # „ruck“ findet „Ruck Software“, aber nicht „…BRUCKHEIM“ mitten im Wort
    assert ids(bu.suchen(liste, {"suche": "Ruck"})) == ["fg:R1", "fg:R2"]
    # mit * davor auch mitten im Wort
    assert ids(bu.suchen(liste, {"suche": "*ruck"})) == ["fg:R1", "fg:R2", "fg:R3"]
    assert ids(bu.suchen(liste, {"suche": "ruck -europe"})) == ["fg:R1"]
    assert ids(bu.suchen(liste, {"suche": "-*ruck kaufhaus"})) == ["fg:S1", "fg:S2", "fg:S3"]
    # lange Wörter wie bisher: ganzes Wort, ohne Leerzeichen, Teil eines zusammengesetzten Wortes
    assert ids(bu.suchen(liste, {"suche": "bruckheim"})) == ["fg:R3"]
    assert ids(bu.suchen(liste, {"suche": "imbissmuster"})) == ["fg:R3"]
    versicherung = bu.suchen(liste, {"suche": "versicherung", "pro_seite": 500})["buchungen"]
    assert versicherung and any(b["gegenpartei"] == "Beispiel Unfallversicherung AG" for b in versicherung)
    # Wörter mit Ziffern (Nummern, Beträge) überall
    assert ids(bu.suchen(liste, {"suche": "bru002"})) == ["fg:R3"]
    assert ids(bu.suchen(liste, {"suche": "3,50"})) == ["fg:R3"]
    # Wortanfang auch hinter Ziffern (an Nummern geklebte Wörter) und über ein Leerzeichen hinweg
    assert ids(bu.suchen(liste, {"suche": "imbi"})) == ["fg:R3"]
    assert bu.suchwoerter("-Ruck *zins 12 Ab") == [
        (True, "ruck", bu.suchwoerter("ruck")[0][2]), (False, "zins", None), (False, "12", None),
        (False, "ab", bu.suchwoerter("ab")[0][2])]
    assert bu.suchwoerter("* -")[0][:2] == (False, "-")  # ein einzelnes „-“ ist ein Suchwort, „*“ allein nichts


def test_summen_ohne_umbuchungen(liste):
    r = bu.suchen(liste, {"suche": "ruck"})
    # die PayPal-Zahlung zählt, die Umbuchung vom Girokonto dafür nicht noch einmal
    assert (r["anzahl"], r["summe_aus"], r["summe_ein"], r["saldo"]) == (2, 24.99, 0.0, -24.99)
    assert r["umbuchungen"] == {"aus": {"anzahl": 1, "summe": 24.99}, "ein": {"anzahl": 0, "summe": 0.0}}
    assert r["kategorien"] == [["Software", 24.99]]
    # Übertrag aufs Tagesgeld: kein Geld weg und keins dazu
    t = bu.suchen(liste, {"suche": "umbuchung tagesgeld"})
    n = t["anzahl"] // 2
    assert n and (t["summe_aus"], t["summe_ein"], t["saldo"]) == (0.0, 0.0, 0.0)
    assert t["umbuchungen"] == {"aus": {"anzahl": n, "summe": 200.0 * n}, "ein": {"anzahl": n, "summe": 200.0 * n}}


def test_umbuchungen_zugeklappt(liste):
    # ab 1.23: umbuchungen=False nimmt sie nur aus der Liste – Kacheln und Zählung der Umbuchungen bleiben gleich
    offen = bu.suchen(liste, {"suche": "ruck"})
    zu = bu.suchen(liste, {"suche": "ruck", "umbuchungen": False})
    assert ids(offen) == ["fg:R1", "fg:R2"] and ids(zu) == ["fg:R1"]
    assert (offen["umbuchungen_ausgeblendet"], zu["umbuchungen_ausgeblendet"], zu["anzahl"]) == (0, 1, 1)
    for feld in ("summe_aus", "summe_ein", "saldo", "kategorien", "umbuchungen"):
        assert zu[feld] == offen[feld], feld
    # nur Umbuchungen gefunden: Liste leer, Anzahl der zugeklappten stimmt
    t = bu.suchen(liste, {"suche": "umbuchung tagesgeld", "umbuchungen": False})
    n = t["umbuchungen"]["aus"]["anzahl"] + t["umbuchungen"]["ein"]["anzahl"]
    assert n and t["anzahl"] == 0 and t["buchungen"] == [] and t["umbuchungen_ausgeblendet"] == n
    # Seiten zählen nur, was in der Liste steht
    alle = bu.suchen(liste, {"pro_seite": 1000})
    ohne = bu.suchen(liste, {"pro_seite": 1000, "umbuchungen": False})
    assert ohne["anzahl"] == alle["anzahl"] - ohne["umbuchungen_ausgeblendet"] > 0
    assert not any(b["umbuchung"] for b in ohne["buchungen"])


def test_summen_aufgeteilt_einmal(liste):
    alle = bu.suchen(liste, {"suche": "kaufhaus"})
    assert alle["anzahl"] == 3 and alle["summe_aus"] == 120.0  # nicht Original + Teile = 240
    assert alle["kategorien"] == [["Lifestyle", 80.0], ["Lebensmittel", 40.0]]
    # nur der Teil mit der Kategorie zählt (das Original ist zwar Treffer, steht aber für die Teile)
    assert bu.suchen(liste, {"suche": "kaufhaus", "kategorie": "Lifestyle"})["summe_aus"] == 80.0
    # das Original allein (Sicht der Bank) zählt voll
    assert bu.suchen(liste, {"ids": ["fg:S1"]})["summe_aus"] == 120.0


def test_empfaenger_nur_im_namen(liste):
    # ab 1.30.0 (Karte: Eigener Zeitraum): nur Gegenpartei, eigener Name und bei PayPal der Händler – nicht der Zweck
    assert ids(bu.suchen(liste, {"suche": "bruckheim"})) == ["fg:R3"]
    assert ids(bu.suchen(liste, {"empfaenger": "bruckheim"})) == []
    assert ids(bu.suchen(liste, {"empfaenger": "jahresabo"})) == []
    assert ids(bu.suchen(liste, {"empfaenger": "Imbiss"})) == ["fg:R3"]
    # die Abbuchung für PayPal zählt mit: Empfänger ist das PayPal-Konto, das Geld geht an Ruck Software
    assert ids(bu.suchen(liste, {"empfaenger": "ruck"})) == ["fg:R1", "fg:R2"]
    # Wörter wie in der Suche: ausschließen, kurze Wörter nur am Wortanfang, ohne Leerzeichen
    assert ids(bu.suchen(liste, {"empfaenger": "-paypal ruck"})) == ["fg:R1"]
    assert ids(bu.suchen(liste, {"empfaenger": "imbissmuster"})) == ["fg:R3"]
    assert ids(bu.suchen(liste, {"empfaenger": "*ruck -europe"})) == ["fg:R1"]
    # mit Suche, Zeitraum und Betrag (Karte: Betrag ± Abweichung → min/max) zusammen
    assert ids(bu.suchen(liste, {"empfaenger": "kaufhaus", "min": 79.996, "max": 80.004})) == ["fg:S2"]
    assert ids(bu.suchen(liste, {"empfaenger": "kaufhaus", "min": 35.0, "max": 85.0, "von": "2026-11-14",
                                 "bis": "2026-11-14"})) == ["fg:S2", "fg:S3"]
    assert ids(bu.suchen(liste, {"empfaenger": "kaufhaus", "suche": "bekleidung"})) == ["fg:S1", "fg:S2"]
    # leer bzw. nur Leerzeichen: kein Filter
    assert bu.suchen(liste, {"empfaenger": "  "})["anzahl"] == bu.suchen(liste, {})["anzahl"]


def test_empfaenger_namen(ergebnis, liste):
    namen = ergebnis["empfaenger_namen"]
    assert namen == bu.empfaenger_namen(liste)
    assert "Imbiss Muster" in namen and "Kaufhaus Muster" in namen
    assert len({n.lower() for n in namen}) == len(namen)  # jede Schreibweise nur einmal
    # häufige zuerst: monatliche Zahlungen vor dem einmaligen Imbiss
    assert namen.index("Stadtwerke Musterstadt") < namen.index("Imbiss Muster")
    assert len(bu.empfaenger_namen(liste, 3)) == 3
    # eigener Name und häufigste Schreibweise; Teile eines Kassenzettels zählen nicht extra
    b = [{"gegenpartei": "MARKT X", "_name": "MARKT X"}, {"gegenpartei": "Markt X", "_name": "Markt X"},
         {"gegenpartei": "Markt X", "_name": "Markt X"}, {"gegenpartei": "Markt X", "_name": "Markt X", "_bon_teil": {}},
         {"gegenpartei": "Laden", "_name": "Laden", "_name_eigen": "Mein Laden"}, {"_name": "Unbekannt"}]
    assert bu.empfaenger_namen(b) == ["Markt X", "Mein Laden"]
