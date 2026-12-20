"""Abos über PayPal (ab 1.28.0): ein Vertrag je Abo, nicht noch einer aus der Abbuchung beim Girokonto; zwei Abos beim
selben Händler; Preiserhöhung bei Jahresabos ohne Nummer; „noch nicht gebucht“. Erfundene Buchungen, keine echten
Daten."""

import random

import beispiel
from beispiel import GIRO, PAYPAL, _b

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, vertraege
from custom_components.pebs_kontoauszuege.hilfen import plus_tage

KARTE = "Musterbank Visa KK"
GL_PAYPAL = "LU00ZZZ0000000000000000001"
STAND, HEUTE = "2026-03-20", "2026-03-21"
APP = "Musterapp UG"


def _pp(datum, betrag, bid):
    """Zahlung beim Händler im PayPal-Konto."""
    return _b(datum, -betrag, APP, "", "Gesundheit", "Software", konto=PAYPAL, umsatzart="Sonstige", bid=bid)


def _giro(datum, betrag, bid, umbuchung, vid="", ref="1040000000000"):
    """Lastschrift von PayPal beim Girokonto – Finanzguru nennt den Händler, das Mandat ist das von PayPal."""
    return _b(datum, -betrag, APP, f"{ref}/PP.1234.PP/. {APP}, Ihr Einkauf bei {APP}", "Gesundheit", "Software",
              umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL, umbuchung=umbuchung,
              vertrag=bool(vid), turnus="jährlich" if vid else "", vid=vid, bid=bid)


def _karte(datum, betrag, bid):
    return _b(datum, -betrag, "Ns-Musterapp 12345 De", "PayPal", "Gesundheit", "Software", konto=KARTE,
              umsatzart="Sonstige", umbuchung=True, bid=bid)


def _zwei_abos() -> list[dict]:
    """Zwei Jahresabos beim selben Händler (3. und 10. März) über PayPal. 2025 fehlt die Zahlung im PayPal-Konto zum
    ersten Abo – nur die Abbuchung vom Girokonto ist da (keine Umbuchung). 2026 kosten beide 47,99 statt 39,99 €.
    Finanzguru hat einige Abbuchungen als Umbuchung und als zwei verschiedene Verträge markiert."""
    roh = [
        _pp("2023-03-03", 39.99, "P1"), _karte("2023-03-02", 39.99, "K1"),
        _pp("2023-03-10", 39.99, "P2"), _karte("2023-03-09", 39.99, "K2"),
        _pp("2024-03-03", 39.99, "P3"), _giro("2024-03-07", 39.99, "G3", True, "FG-APP-1", "1040000000101"),
        _pp("2024-03-10", 39.99, "P4"), _giro("2024-03-14", 39.99, "G4", True, "FG-APP-1", "1040000000102"),
        _giro("2025-03-07", 39.99, "G5", False, "FG-APP-1", "1040000000103"),
        _pp("2025-03-10", 39.99, "P6"), _giro("2025-03-14", 39.99, "G6", True, "FG-APP-2", "1040000000104"),
        _pp("2026-03-03", 47.99, "P7"), _giro("2026-03-06", 47.99, "G7", True, "", "1040000000105"),
        _pp("2026-03-10", 47.99, "P8"), _giro("2026-03-13", 47.99, "G8", True, "", "1040000000106"),
    ]
    # weitere Einkäufe mit PayPal vom Girokonto: dasselbe Mandat von PayPal, andere Händler, ähnliche Beträge
    r = random.Random(3)
    for i in range(26):
        j, m = 2024 + i // 12, 1 + i % 12
        roh.append(_b(f"{j}-{m:02d}-{r.randint(1, 27):02d}", -round(r.uniform(34, 46), 2), f"Musterladen {i % 5}",
                      f"10{i:011d}/PP.1234.PP/. Musterladen {i % 5}, Ihr Einkauf bei Musterladen {i % 5}", "Shopping",
                      "Online", umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL, umbuchung=True,
                      bid=f"S{i}"))
    return roh


def _lauf(roh, heute=HEUTE, stand=STAND):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, [dict(x) for x in roh], stand)
    return gesamt.berechnen(bestand, {"heute": heute, "stand": stand})


def _app(erg):
    return sorted((v for v in erg["vertraege"] if v["name"].startswith(APP)), key=lambda v: v["erste"])


def test_zwei_abos_ueber_paypal_zwei_vertraege():
    erg = _lauf(_zwei_abos())
    a, b = _app(erg)  # genau zwei – bisher drei (einer im PayPal-Konto, zwei aus den Abbuchungen beim Girokonto)
    assert [x[0] for x in a["verlauf"]] == ["2023-03-03", "2024-03-03", "2025-03-07", "2026-03-03"]
    assert [x[0] for x in b["verlauf"]] == ["2023-03-10", "2024-03-10", "2025-03-10", "2026-03-10"]
    for v, naechste in ((a, "2027-03-03"), (b, "2027-03-10")):
        assert (v["konto"], v["zyklus"], v["status"], v["naechste"]) == (PAYPAL, "jährlich", "aktiv", naechste)
        assert v["betrag"] == 47.99 and v["abbuchung_konto"] == GIRO and not v["umbuchung"]
        # Preiserhöhung über 12 % ohne Nummer: Fortsetzung statt eines neuen Vertrags, als Preisänderung gezeigt
        assert [(p["alt"], p["neu"], p["prozent"]) for p in v["preisaenderungen"]] == [(39.99, 47.99, 20.0)]
    assert a["quelle"] == "beide"  # die Abbuchung von 2025 trägt den Finanzguru-Vertrag – kein eigener mehr daraus
    assert not any(v["konto"] == GIRO and APP in v["name"] for v in erg["vertraege"])
    # beide Zahlungen von 2026 sind bezahlt: keine „nächste Zahlung“ in den nächsten Wochen, ein Jahr später je eine
    assert not [t for t in erg["termine"] if t["name"] == APP]
    kalender = [t for t in erg["kalender"] if t["name"] == APP]
    assert [(t["datum"], t["ueber"]) for t in kalender] == [("2027-03-03", GIRO), ("2027-03-10", GIRO)]
    teurer = [h for h in erg["hinweise"] if h["art"] == "preiserhoehung" and APP in h["titel"]]
    assert len(teurer) == 2
    # die Abbuchungen beim Girokonto gehören zu keinem Vertrag, die Zahlungen im PayPal-Konto schon
    b_ = {b["uid"]: b for b in erg["_buchungen"]}
    assert all(not b_[f"fg:{x}"].get("_vertrag") for x in ("G3", "G4", "G6", "G7", "G8", "K1", "K2"))
    assert b_["fg:G5"]["_vertrag"] == a["id"] and b_["fg:P8"]["_vertrag"] == b["id"]


def test_abbuchung_vom_girokonto_erst_nach_der_zahlung():
    """Zwei gleiche Zahlungen eine Woche auseinander: Die Abbuchung am 7.3. gehört zur Zahlung vom 3.3. (4 Tage
    danach), nicht zu der vom 10.3. (3 Tage davor) – sonst bliebe die Zahlung vom 3.3. ohne Abbuchung."""
    erg = _lauf(_zwei_abos())
    paare = {b["uid"]: b["_paar"]["id"] for b in erg["_buchungen"]
             if (b.get("_paar") or {}).get("rolle") == "abbuchung"}
    assert paare["fg:G3"] == "fg:P3" and paare["fg:G4"] == "fg:P4"
    assert paare["fg:G6"] == "fg:P6" and "fg:G5" not in paare  # zu G5 fehlt die Zahlung im PayPal-Konto


def test_keine_fortsetzung_wenn_beim_haendler_mehr_bezahlt_wird():
    """Ein weiterer Einkauf beim Händler: Ohne Nummer wird der neue Betrag dann nicht angehängt (vorsichtig). Die
    erwarteten Zahlungen vom März 2026 sind „noch nicht gebucht“ – vorbei, aber noch nicht ausgeblieben."""
    erg = _lauf([*_zwei_abos(), _pp("2025-08-10", 31.50, "X1")])
    a, b = _app(erg)
    assert (a["betrag"], a["naechste"], b["naechste"]) == (39.99, "2026-03-03", "2026-03-10")
    termine = [t for t in erg["termine"] if t["name"] == APP]
    assert [(t["datum"], t["nicht_gebucht"], t["ausgeblieben"]) for t in termine] == [
        ("2026-03-03", True, False), ("2026-03-10", True, False)]


def test_ketten_nach_takt():
    """Zwei Jahresabos am 3. und 10.: Fehlt beim ersten eine Zahlung, nimmt es nicht die des zweiten."""
    def b(d):
        return {"datum": d, "betrag": -39.99, "uid": d}
    liste = [b(d) for d in ("2023-03-03", "2023-03-10", "2024-03-03", "2024-03-10", "2025-03-10")]
    assert [[x["datum"] for x in k] for k in vertraege._ketten(liste, 20)] == [
        ["2023-03-03", "2024-03-03"], ["2023-03-10", "2024-03-10", "2025-03-10"]]
    # monatlich mit ausgelassener Zahlung: der doppelte Takt zählt
    liste = [b(d) for d in ("2026-01-01", "2026-01-15", "2026-02-01", "2026-02-15", "2026-03-15", "2026-04-01")]
    assert [[x["datum"] for x in k] for k in vertraege._ketten(liste, 20)] == [
        ["2026-01-01", "2026-02-01", "2026-04-01"], ["2026-01-15", "2026-02-15", "2026-03-15"]]


def test_prognose_rechnet_paypal_abos_beim_girokonto():
    """Spotify (erfundener Haushalt) läuft über PayPal, abgebucht vom Girokonto: kein zweiter Vertrag „PayPal
    Europe“ mehr, aber die Prognose des Girokontos rechnet Spotify weiter ein."""
    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt(), beispiel.STAND)
    erg = gesamt.berechnen(bestand, {"heute": "2026-12-07", "stand": beispiel.STAND})
    spotify = next(v for v in erg["vertraege"] if v["name"].startswith("Spotify"))
    assert spotify["konto"] == PAYPAL and spotify["abbuchung_konto"] == GIRO
    assert not any(v["name"].startswith("PayPal Europe") for v in erg["vertraege"])
    ereignisse = [e for e in erg["prognose"]["ereignisse"] if e["vertrag"] == spotify["id"]]
    assert ereignisse and all(e["betrag"] == -10.99 for e in ereignisse)
    assert ereignisse[0]["datum"] <= plus_tage(beispiel.STAND, 31)


def _monatlich(von_monat: int, bis_monat: int, tag: int):
    for m in range(von_monat, bis_monat + 1):
        yield f"2026-{m:02d}-{tag:02d}", f"2026-{m:02d}-{tag + 1:02d}"


def _aufladung(datum, betrag, bid):
    """„Automatische Aufladung“ im PayPal-Konto vom Girokonto – Umbuchung, Spiegel der Abbuchung beim Girokonto."""
    return _b(datum, betrag, f"{GIRO} 1234567", "Automatische Aufladung", "Sonstiges", "Sonstiges", konto=PAYPAL,
              umsatzart="Sonstige", umbuchung=True, bid=bid)


def test_abbuchung_ohne_paypal_im_text_zaehlt_als_gegenbuchung():
    """Manche Lastschriften von PayPal tragen nur „…/. MUSTERHUB , Ihr Einkauf bei MUSTERHUB“ (kein „PayPal“). Hat
    Finanzguru sie als Umbuchung markiert und steht derselbe Händler im PayPal-Konto, ist es dieselbe Zahlung: ein
    Vertrag im PayPal-Konto, keiner beim Girokonto, keiner aus den Aufladungen."""
    roh = []
    for i, (zahlung, abbuchung) in enumerate(_monatlich(4, 11, 7)):
        betrag = round(4.10 + 0.04 * i, 2)  # Dollar-Abo: der Euro-Betrag schwankt etwas
        roh += [
            _b(zahlung, -betrag, "Musterhub", "", "Software", "Apps", konto=PAYPAL, umsatzart="Sonstige", bid=f"P{i}"),
            _aufladung(abbuchung, betrag, f"A{i}"),
            _b(abbuchung, -betrag, "Musterhub", f"10400000{i:05d}/. MUSTERHUB , Ihr Einkauf bei MUSTERHUB",
               "Software", "Apps", umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL, umbuchung=True,
               bid=f"G{i}"),
        ]
    erg = _lauf(roh, heute="2026-11-25", stand="2026-11-25")
    b = {x["uid"]: x for x in erg["_buchungen"]}
    assert b["fg:G0"]["_paar"]["id"] == "fg:P0" and b["fg:G0"]["_paar"]["grund"] == "haendler"
    assert b["fg:G0"]["_empfaenger"] == f"PayPal ({PAYPAL})"
    hub = [v for v in erg["vertraege"] if "Musterhub" in v["name"] or GIRO in v["name"]]
    assert [(v["konto"], v.get("abbuchung_konto")) for v in hub] == [(PAYPAL, GIRO)]
    assert [t["datum"] for t in erg["termine"] if t["name"] == "Musterhub"] == ["2026-12-07", "2027-01-07"]


def test_raten_ohne_zahlung_im_paypal_konto_bleiben():
    """Raten für einen Einkauf mit PayPal: Beim Girokonto bucht PayPal jeden Monat ab, im PayPal-Konto steht nur die
    Aufladung. Die Abbuchung ist die einzige Spur der Zahlung – der Vertrag beim Girokonto bleibt (Umbuchung), die
    Aufladungen werden keiner."""
    roh = []
    for i, (_z, abbuchung) in enumerate(_monatlich(3, 11, 22)):
        roh += [
            _aufladung(abbuchung, 86.40, f"A{i}"),
            _b(abbuchung, -86.40, "PayPal Mustermöbel",
               f"10400001{i:05d} PP.1234.PP . PayPal (Europe) S.a r.l. et Cie, ", "Wohnen", "Möbel",
               umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL, umbuchung=True, bid=f"G{i}"),
        ]
    erg = _lauf(roh, heute="2026-11-25", stand="2026-11-25")
    raten = [v for v in erg["vertraege"] if v["betrag"] == 86.40]
    assert [(v["konto"], v["zyklus"], v["umbuchung"]) for v in raten] == [(GIRO, "monatlich", True)]
    assert raten[0]["naechste"] == "2026-12-23" and not any(v["konto"] == PAYPAL for v in erg["vertraege"])


def test_sammelmandat_trennt_nach_haendler():
    """Unter dem Mandat von PayPal zählt der Händler – auch bei Lastschriften ohne „PayPal“ im Text, wenn dasselbe
    Mandat sonst mit „PayPal“ abbucht: Das Monatsabo bei „Musterplay“ wird ein Vertrag nur aus seinen Zahlungen,
    ähnliche Beträge anderer Händler mischen nicht mit."""
    roh = [_b("2026-01-05", -12.0, "Musterkino", "10530000000001/PP.1234.PP/. Musterkino, Ihr Einkauf bei Musterkino",
              "Freizeit", "Kino", umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL, bid="K0")]
    r = random.Random(5)
    for i, (_z, abbuchung) in enumerate(_monatlich(2, 11, 26)):
        roh.append(_b(abbuchung, -17.49, "Musterplay", f"10537{i:08d}/. MUSTERPLAY APP, Ihr Einkauf bei MUSTERPLAY",
                      "Freizeit", "Apps", umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL,
                      bid=f"G{i}"))
        laden = ("Musterladen", "Beispielshop", "Testversand", "Musterbuch", "Probehaus", "Musterkiosk")[i % 6]
        roh.append(_b(f"2026-{2 + i:02d}-{r.randint(1, 15):02d}", -round(r.uniform(15.5, 19.5), 2), laden,
                      f"10538{i:08d}/. {laden.upper()}, Ihr Einkauf bei {laden.upper()}", "Shopping", "Online",
                      umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1", gl=GL_PAYPAL, bid=f"S{i}"))
    erg = _lauf(roh, heute="2026-11-25", stand="2026-11-25")
    assert all(x["_sammelmandat"] for x in erg["_buchungen"])
    play = [v for v in erg["vertraege"] if v["name"].startswith("Musterplay")]
    assert len(play) == 1 and play[0]["anzahl"] == 10 and not play[0]["mandat"]
    assert {x[1] for x in play[0]["verlauf"]} == {17.49}
    assert [v["name"] for v in erg["vertraege"]] == [play[0]["name"]]  # die Einzelkäufe werden kein Vertrag


def test_versicherer_mit_vielen_namen_bleibt_beim_mandat():
    """Ein Versicherer zieht alle Verträge über ein Mandat ein, und der Export nennt sie je Vertrag verschieden: Das
    ist kein Sammelmandat wie bei PayPal – der jährliche Kfz-Beitrag mit wechselnder Höhe bleibt ein Vertrag."""
    gl, md = "DE00ZZZ00000000042", "MD-MUSTERVERS-1"
    roh = []
    for j in range(2023, 2027):
        for k, (name, betrag) in enumerate((("KV", 61.20), ("Leben", 48.00), ("RV", 52.00), ("Hausrat", 9.80),
                                            ("Unfall", 21.30))):
            for m in range(1, 13):
                roh.append(_b(f"{j}-{m:02d}-01", -betrag, f"Musterversicherung {name} 77{k}00{k}",
                              f"Beitrag {name} 77{k}00{k}", "Versicherungen", name, mandat=md, gl=gl,
                              bid=f"V{j}{k}{m}"))
        kfz = {2023: 412.50, 2024: 498.10, 2025: 455.20, 2026: 455.20}[j]
        roh.append(_b(f"{j}-11-14", -kfz, "Musterversicherung",
                      f"Kfz-Versicherung 75330000777 MU-XY 1 BTR. 11/{j % 100}", "Versicherungen",
                      "Kfz-Versicherung", mandat=md, gl=gl, bid=f"KFZ{j}"))
    erg = _lauf(roh, heute="2026-12-01", stand="2026-12-01")
    assert not any(x["_sammelmandat"] for x in erg["_buchungen"])
    kfz = [v for v in erg["vertraege"] if v["unterkategorie"] == "Kfz-Versicherung"]
    assert [(v["zyklus"], v["anzahl"], v["status"], v["naechste"]) for v in kfz] == [("jährlich", 4, "aktiv",
                                                                                      "2027-11-14")]


def test_lastschrift_ohne_zahlung_im_paypal_konto_gehoert_zum_vertrag():
    """Ein Jahresabo über PayPal: 2025 fehlt die Zahlung im PayPal-Konto, die Lastschrift beim Girokonto nennt den
    Händler kürzer („Musterwolke“ statt „Musterwolke Inc, Cloud-Abo“). Sie gehört trotzdem zum Vertrag – sonst fehlte
    ihm ein Jahr, und aus der Lastschrift würde ein eigener Vertrag."""
    def pp(d, bid):
        return _b(d, -75.0, "Musterwolke Inc, Cloud-Abo", "", "Software", "Cloud", konto=PAYPAL, umsatzart="Sonstige",
                  bid=bid)

    def giro(d, bid, umbuchung, vid=""):
        return _b(d, -75.0, "Musterwolke", f"10420000000{bid[-1]}/PP.1234.PP/. Musterwolke Inc., Ihr Einkauf bei "
                  "Musterwolke Inc.", "Software", "Cloud", umsatzart="SEPA-Lastschrift", mandat="MD-PAYPAL-1",
                  gl=GL_PAYPAL, umbuchung=umbuchung, vertrag=bool(vid), turnus="jährlich" if vid else "", vid=vid,
                  bid=bid)
    roh = [pp("2023-05-09", "P1"), _karte("2023-05-09", 75.0, "K1"),
           pp("2024-05-09", "P2"), giro("2024-05-13", "G2", True),
           giro("2025-05-13", "G3", False, "FG-WOLKE"),
           pp("2026-05-09", "P4"), giro("2026-05-12", "G4", True)]
    erg = _lauf(roh, heute="2026-12-01", stand="2026-12-01")
    b = {x["uid"]: x for x in erg["_buchungen"]}
    assert b["fg:G3"]["_vertrag_haendler"] == b["fg:P1"]["_haendler"]
    (v,) = [v for v in erg["vertraege"] if "Musterwolke" in v["name"]]
    assert [x[0] for x in v["verlauf"]] == ["2023-05-09", "2024-05-09", "2025-05-13", "2026-05-09"]
    assert (v["konto"], v["status"], v["naechste"], v["quelle"]) == (PAYPAL, "aktiv", "2027-05-09", "beide")
