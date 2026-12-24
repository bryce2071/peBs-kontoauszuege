"""PayPal-Belege aus dem Postfach (ab 1.40.0, paypal_belege.py). Erfundene Mails und Buchungen, keine echten Daten."""

from beispiel import GIRO, _b
from test_paypal_ausgaben import GL_PAYPAL, HEUTE, STAND, _zahlung
from test_paypal_fremd import _ab, _roh

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, paypal_belege as pb

CODE = "1AB23456CD789012E"


def _mail(uid, betreff, text, datum="2026-05-03T10:00+02:00"):
    return {"uid": uid, "datum": datum, "von": "service@paypal.de", "betreff": betreff, "text": text}


def _beleg(uid, haendler, betrag, tag, wer="Max Muster", artikel="Musterartikel"):
    return pb.lesen(_mail(uid, f"Beleg für Ihre Zahlung an {haendler}", f"""Hallo {wer}!
Sie haben {betrag} € EUR an {haendler} gezahlt
Händler {haendler}
Transaktionsdatum {tag}
Bestellnummer MB-12345
{artikel} {betrag} €
Menge: 1
Gesamtbetrag {betrag} € EUR
Transaktionscode: {CODE}"""))


def _rate():
    return pb.lesen(_mail("r1", "Ihre nächste Ratenzahlung-Rate wird in Kürze abgebucht", """Hallo, Max Muster
Ihre nächste Rate ist demnächst fällig
Ihre nächste Zahlung über 40,00 € EUR wird am 18. Mai 2026 abgebucht. Sie müssen nichts weiter tun.
Händler
Musterversand
Ausstehender Gesamtbetrag
80,00 € EUR
 * 40,00 € EUR am 18. Mai 2026
 * 40,00 € EUR am 18. Juni 2026"""))


def _plan():
    return pb.lesen(_mail("p1", "Willkommen bei PayPal Ratenzahlung", """Hallo, Max Muster
Wir haben Musterversand in Ihrem Namen bezahlt, damit Sie Ihren Einkauf über 120,00 € EUR in Raten bezahlen können.
Bestellnummer
* 111-2223334-5556667
 * 40,00 € EUR am 18. April 2026
 * 40,00 € EUR am 18. Mai 2026
 * 40,00 € EUR am 18. Juni 2026""", "2026-03-18T10:00+01:00"))


def _lauf(roh, belege):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, [dict(x) for x in roh], STAND)
    erg = gesamt.berechnen(bestand, {"heute": HEUTE, "stand": STAND, "anpassungen": {}, "paypal": belege})
    return erg, {x["uid"]: x for x in erg["_buchungen"]}


def _raten_abbuchung(tag, bid):
    return _b(tag, -40.0, "PayPal", "100 PP.1111.PP . PayPal (Europe) S.a r.l., Ihr Einkauf bei PayPal (Europe) S.a r.l.",
              "Freizeit", "Sonstiges", konto=GIRO, umsatzart="SEPA-Lastschrift", mandat="MD-EIGEN", gl=GL_PAYPAL,
              umbuchung=True, bid=bid)


def test_lesen_arten():
    x = _beleg("1", "Musterladen GmbH", "12,50", "03.05.2026")
    assert (x["art"], x["haendler"], x["betrag"], x["datum"]) == ("zahlung", "Musterladen GmbH", 12.5, "2026-05-03")
    assert (x["artikel"], x["nr"], x["code"], x["inhaber"]) == ("Musterartikel", "MB-12345", CODE, "Max Muster")
    p = pb.lesen(_mail("2", "Du hast eine Zahlung gesendet", """Hallo Max Muster!
Du hast 5,00 € EUR an Erika Beispiel gesendet
Transaktionscode Transaktionsdatum
1AB23456CD789012E [ 21. Mai 2026
Deine Mitteilung an Erika Beispiel Kuchen"""))
    assert (p["art"], p["haendler"], p["mitteilung"], p["datum"]) == ("person", "Erika Beispiel", "Kuchen", "2026-05-21")
    k = pb.lesen(_mail("3", "Dein Beleg für deinen Einkauf mit der PayPal Card", """Hallo Max Muster,
Du hast deine PayPal Card bei MUSTERMARKT am 23. Mai 2026 verwendet.
Gesamtbetrag
15,30 € EUR"""))
    assert (k["art"], k["haendler"], k["betrag"], k["datum"]) == ("karte", "MUSTERMARKT", 15.3, "2026-05-23")
    t = pb.lesen(_mail("4", "Beleg von Mustertank über €60,10", """Hallo Max Muster!
Sie haben Mustertank €60,10 gezahlt.
Transaktionscode: 1AB23456CD789012E
Überprüfen Sie bei Rücksendungen oder Rückzahlungen die Bedingungen."""))
    assert (t["art"], t["haendler"], t["betrag"]) == ("zahlung", "Mustertank", 60.1)
    r = _rate()
    assert (r["art"], r["haendler"], r["datum"], r["offen"], r["raten"]) == ("rate", "Musterversand", "2026-05-18", 80.0, 2)
    assert len(_plan()["termine"]) == 3 and _plan()["nr"] == "111-2223334-5556667"
    assert pb.lesen(_mail("5", "Login mit neuem Gerät", "Hallo Max Muster!\nLogin mit neuem Gerät")) is None


def test_zahlung_und_abbuchung_bekommen_den_beleg():
    erg, b = _lauf(_roh(), [_beleg("1", "Musterladenb GmbH", "11,00", "02.05.2026")])
    g = bu.kurz(b["fg:P1"])["paypal_beleg"]
    assert g["artikel"] == "Musterartikel" and g["zuordnung"] == "betrag" and "inhaber" not in g
    assert bu.kurz(b["fg:E1"])["paypal_beleg"]["zuordnung"] == "paar"
    assert erg["paypal"]["zahlungen_mit"] == 1
    assert bu.suchen(list(b.values()), {"suche": "musterartikel"})["anzahl"] == 2


def test_rate_mit_kauf_auch_ohne_ankuendigung():
    roh = [*_roh(), _zahlung("2026-03-18", 120.0, "Musterversand", "PK"), _raten_abbuchung("2026-05-19", "R1"),
           _raten_abbuchung("2026-06-19", "R2")]
    ohne = _lauf(roh, None)[1]
    _, b = _lauf(roh, [_beleg("1", "Musterladenb GmbH", "11,00", "02.05.2026"), _rate(), _plan()])
    for uid, offen in (("fg:R1", 80.0), ("fg:R2", 40.0)):
        x = bu.kurz(b[uid])
        assert x["paypal_beleg"]["art"] == "rate" and x["paypal_beleg"]["offen"] == offen
        assert x["paypal_beleg"]["kauf"]["id"] == "fg:PK" and x["paypal_fuer"] == "Musterversand"
        assert x["umbuchung"] == ohne[uid]["_umbuchung"]  # nur Anzeige


def test_anderes_konto_nur_mit_beleg_des_anderen_inhabers():
    roh = [*_roh(), _ab(20, 35.0, "", "FX", "MD-FREMD", "2222")]
    haupt = _beleg("1", "Musterladenb GmbH", "11,00", "02.05.2026")
    erg, b = _lauf(roh, [haupt, _beleg("2", "Musterkino", "35,00", "19.05.2026")])
    assert b["fg:FX"].get("_paypal_beleg") is None and bu.kurz(b["fg:FX"])["paypal_ohne_beleg"]
    assert erg["paypal"]["ohne_fremd"] == 1
    erg, b = _lauf(roh, [haupt, _beleg("2", "Musterkino", "35,00", "19.05.2026", wer="Erika Muster")])
    assert bu.kurz(b["fg:FX"])["paypal_fuer"] == "Musterkino" and erg["paypal"]["andere_inhaber"] == ["Erika Muster"]


def test_mehrdeutig_bleibt_offen():
    roh = [*_roh(), _raten_abbuchung("2026-05-10", "RX")]
    _, b = _lauf(roh, [_beleg("0", "Musterladenb GmbH", "11,00", "02.05.2026"),
                       _beleg("1", "Laden Eins", "40,00", "09.05.2026"), _beleg("2", "Laden Zwei", "40,00", "09.05.2026")])
    assert b["fg:RX"].get("_paypal_beleg") is None
