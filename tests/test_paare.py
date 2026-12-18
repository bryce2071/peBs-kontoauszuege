"""PayPal: Zahlung im PayPal-Konto und Abbuchung bei Karte oder Bank sind dieselbe Zahlung (paare.py) – erfundene
Buchungen und Belege, keine echten Daten."""

from beispiel import GIRO, PAYPAL, _b
from test_google import play_mail

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt
from custom_components.pebs_kontoauszuege import google as g

KARTE = "Musterbank Visa KK"
STAND = "2026-11-30"


def _vorbereiten(roh, anpassungen=None, mails=None):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, roh, STAND)
    google = None
    if mails is not None:
        google = {"belege": g.zusammenfuehren([x for x in (g.mail_lesen("play", m) for m in mails) if x])}
    liste = gesamt.vorbereiten(bu.aktiv(bestand), anpassungen or {}, None, google)
    return {b["id"]: b for b in liste}, liste


def _summe(liste, suche):
    return bu.suchen(liste, {"suche": suche, "pro_seite": 50})


def test_karte_ohne_umbuchung_zaehlt_nicht_doppelt():
    # PayPal zahlt mit der Karte; die Karte bucht einen Tag früher und nennt nur den Händler – ohne Umbuchung
    b, liste = _vorbereiten([
        _b("2026-03-15", -55.92, "Musterbaumarkt", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-03-14", -55.92, "Musterbaumarkt", "Musterbaumarkt", konto=KARTE, umsatzart="Sonstige", bid="K1"),
    ])
    assert b["K1"]["_umbuchung"] and not b["P1"]["_umbuchung"]
    assert b["K1"]["_paar"] == {"rolle": "abbuchung", "id": "fg:P1", "konto": PAYPAL, "datum": "2026-03-15",
                                "name": "Musterbaumarkt", "grund": "haendler", "herkunft": "erkannt", "tage": -1,
                                "beide_zaehlen": False}
    assert b["P1"]["_paar"]["rolle"] == "zahlung" and b["P1"]["_paar"]["id"] == "fg:K1"
    r = _summe(liste, "musterbaumarkt")
    assert r["anzahl"] == 2 and r["summe_aus"] == 55.92  # beide in der Liste, gezählt einmal
    k = next(x for x in r["buchungen"] if x["id"] == "fg:K1")
    assert k["umbuchung"] and k["paar"]["id"] == "fg:P1" and not k["umbuchung_eigen"]
    # in der Auswertung (Monate, Kategorien) nur die Zahlung im PayPal-Konto
    assert [x["id"] for x in bu.suchen(liste, {"suche": "musterbaumarkt", "auswertung": True})["buchungen"]] == [
        "fg:P1"]


def test_paypal_im_text_der_abbuchung():
    b, _ = _vorbereiten([
        _b("2026-04-04", -79.42, "Mustertankstelle", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-04-03", -79.42, "Mustertankstelle", "PayPal", konto=KARTE, umsatzart="Sonstige", bid="K1"),
        # Lastschrift vom Girokonto, die Finanzguru nicht als Umbuchung markiert hat
        _b("2026-04-10", -23.5, "Musterversand", "", konto=PAYPAL, umsatzart="Sonstige", bid="P2"),
        _b("2026-04-12", -23.5, "PayPal Europe S.a.r.l. et Cie S.C.A.", "1040/PP.1111.PP/. Musterversand, Ihr Einkauf "
           "bei Musterversand", bid="G2"),
    ])
    assert b["K1"]["_umbuchung"] and b["K1"]["_paar"]["grund"] == "paypal"
    assert b["G2"]["_umbuchung"] and b["G2"]["_paar"]["id"] == "fg:P2" and b["G2"]["_paar"]["tage"] == 2


def test_keine_paare_ohne_beleg_dafuer():
    b, _ = _vorbereiten([
        # anderer Händler, fünf Tage später: zwei Einkäufe
        _b("2026-05-20", -10.0, "Mustertelefon", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-05-25", -10.0, "Musterzeltplatz", "Musterzeltplatz", konto=KARTE, umsatzart="Sonstige", bid="K1"),
        # derselbe Händler, aber neun Tage auseinander
        _b("2026-05-10", -12.0, "Musterkino", "", konto=PAYPAL, umsatzart="Sonstige", bid="P2"),
        _b("2026-05-01", -12.0, "Musterkino", "Musterkino", konto=KARTE, umsatzart="Sonstige", bid="K2"),
        # Girokonto ohne „PayPal“: eine eigene Lastschrift des Händlers
        _b("2026-06-01", -30.0, "Musterzeitung", "", konto=PAYPAL, umsatzart="Sonstige", bid="P3"),
        _b("2026-06-02", -30.0, "Musterzeitung", "Abo Juni", bid="G3"),
        # Kartenleser „Zettle by PayPal“ im Laden ist eine Kartenzahlung, kein PayPal-Konto
        _b("2026-06-10", -95.0, "Musterversand", "", konto=PAYPAL, umsatzart="Sonstige", bid="P4"),
        _b("2026-06-11", -95.0, "Mustercafe", "Zettle By PayPal", konto=KARTE, umsatzart="Sonstige", bid="K4"),
        # Gutschrift und Abbuchung passen nicht zusammen
        _b("2026-06-20", 15.0, "Mustershop", "", konto=PAYPAL, umsatzart="Sonstige", bid="P5"),
        _b("2026-06-20", -15.0, "Mustershop", "PayPal", konto=KARTE, umsatzart="Sonstige", bid="K5"),
    ])
    for uid in ("K1", "K2", "G3", "K4", "K5"):
        assert not b[uid]["_umbuchung"] and "_paar" not in b[uid], uid


def test_gutschrift_zurueck_auf_die_karte():
    b, _ = _vorbereiten([
        _b("2026-07-02", 20.0, "Mustershop", "Erstattung", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-07-04", 20.0, "Mustershop", "Mustershop", konto=KARTE, umsatzart="Sonstige", bid="K1"),
    ])
    assert b["K1"]["_umbuchung"] and b["K1"]["_paar"]["id"] == "fg:P1"


def test_bezahlte_zahlung_bekommt_keine_zweite_abbuchung():
    # die Zahlung hat schon ihre Abbuchung (Umbuchung laut Finanzguru) – die Kartenzahlung ist ein eigener Einkauf
    b, _ = _vorbereiten([
        _b("2026-08-28", -4.99, "Mustervideo", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-08-29", -4.99, "Mustervideo", "PayPal Europe S.a.r.l. et Cie S.C.A.", umbuchung=True, bid="G1"),
        _b("2026-08-27", -4.99, "Mustervideo", "Mustervideo", konto=KARTE, umsatzart="Sonstige", bid="K1"),
    ])
    assert b["G1"]["_paar"]["herkunft"] == "finanzguru" and b["G1"]["_paar"]["id"] == "fg:P1"
    assert not b["K1"]["_umbuchung"] and "_paar" not in b["K1"]


def test_eigene_angabe_geht_vor():
    roh = [
        _b("2026-09-15", -55.92, "Musterbaumarkt", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-09-14", -55.92, "Musterbaumarkt", "Musterbaumarkt", konto=KARTE, umsatzart="Sonstige", bid="K1"),
    ]
    b, liste = _vorbereiten(roh, {"buchungen": {"fg:K1": {"umbuchung": False}}})
    assert not b["K1"]["_umbuchung"] and b["K1"]["_umbuchung_eigen"]
    assert b["K1"]["_paar"]["herkunft"] == "eigen" and b["K1"]["_paar"]["beide_zaehlen"]
    assert _summe(liste, "musterbaumarkt")["summe_aus"] == 111.84  # so gewollt: beide zählen


MAILS = [
    # Abo-Verlängerung mit PayPal; PayPal hat mit der Karte bezahlt
    play_mail("401", "2026-02-28T09:00+01:00", "Das Abo, das du über Google Play bei Google Commerce Limited "
              "abgeschlossen hast, wurde verlängert und der entsprechende Betrag wurde dir in Rechnung gestellt.",
              "GPA.3300-4040-4040-40404..1", "28.02.2026 09:00:15", "Musterradio Premium (Musterradio: Musik & "
              "Sport) \n(von Musterradio Inc)", "4,59 €/Monat", "4,59 €/Monat", "PayPal: erika@example.org"),
    # Kauf mit PayPal; die Karte bucht am Tag des Belegs, PayPal einen Tag später
    play_mail("402", "2026-10-14T10:00+02:00", "Du hast bei Google Commerce Limited auf Google Play eingekauft.",
              "GPA.3300-4141-4141-41414", "14.10.2026 10:00:00", "Musterspiel Edelsteine (Musterspiel) \n(von "
              "Musterspiele AG)", "1,99 €", "1,99 €", "PayPal: erika@example.org", abo=False),
    # Jahresabo direkt mit der Karte – zwei Tage nach einer anderen Zahlung an Google über PayPal
    play_mail("403", "2026-10-05T08:00+02:00", "Du hast bei Google Play ein Abo von Google Commerce Limited gekauft. "
              "Dein Abo wird am 05.10.2027 automatisch verlängert , sofern du es nicht vorher kündigst.",
              "GPA.3300-4242-4242-42424", "05.10.2026 08:00:00", "Musterroute Premium Jahr (Musterroute Planer) \n"
              "(von Musterroute AB)", "49,99 €/Jahr", "49,99 €/Jahr", "Mastercard-1234"),
]
GOOGLE_ROH = [
    _b("2026-02-28", -4.59, "Google Play Store", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
    _b("2026-02-27", -4.59, "Musterradio", "Google", konto=KARTE, umsatzart="Sonstige", bid="K1"),
    _b("2026-10-15", -1.99, "Google Play Store", "", konto=PAYPAL, umsatzart="Sonstige", bid="P2"),
    _b("2026-10-14", -1.99, "Musterspiel", "Google", konto=KARTE, umsatzart="Sonstige", bid="K2"),
    _b("2026-10-03", -49.99, "Google", "", konto=PAYPAL, umsatzart="Sonstige", bid="P3"),
    _b("2026-10-05", -49.99, "Google Play Store", "Google", konto=KARTE, umsatzart="Sonstige", bid="K3"),
]


def test_google_beleg_verbindet_karte_und_paypal():
    b, liste = _vorbereiten(GOOGLE_ROH, mails=MAILS)
    assert b["P1"]["_google"]["zuordnung"] == "betrag" and b["K1"]["_google"]["zuordnung"] == "paar"
    assert b["K1"]["_umbuchung"] and b["K1"]["_paar"]["grund"] == "google" and b["K1"]["_paar"]["tage"] == -1
    # der Vertrag hängt an der Zahlung im PayPal-Konto, nicht an der Abbuchung
    assert b["P1"].get("_google_vertrag") and "_google_vertrag" not in b["K1"]
    r = _summe(liste, "musterradio premium")
    assert r["anzahl"] == 2 and r["summe_aus"] == 4.59


def test_google_beleg_an_der_karte_geht_an_die_paypal_zahlung():
    b, _ = _vorbereiten(GOOGLE_ROH, mails=MAILS)
    assert b["P2"]["_google"]["produkt"].startswith("Musterspiel") and b["P2"]["_google"]["zuordnung"] == "betrag"
    assert b["K2"]["_google"]["zuordnung"] == "paar" and b["K2"]["_umbuchung"] and "_google_vertrag" not in b["K2"]
    assert b["P2"]["_paar"]["id"] == "fg:K2"


def test_google_mit_karte_bezahlt_bleibt_eigene_zahlung():
    b, liste = _vorbereiten(GOOGLE_ROH, mails=MAILS)
    assert b["K3"]["_google"]["zahlung"] == "Mastercard ··1234" and not b["K3"]["_umbuchung"]
    assert "_paar" not in b["K3"] and "_paar" not in b["P3"]
    assert bu.suchen(liste, {"min": 49.99, "max": 49.99})["summe_aus"] == 99.98


def test_ohne_belege_nur_mit_engem_abstand():
    # ohne Belege aus dem Postfach: „Google“ auf beiden Seiten genügt nur, wenn die Karte höchstens einen Tag neben der
    # Zahlung im PayPal-Konto bucht – zwei Tage auseinander können zwei Käufe sein
    b, liste = _vorbereiten(GOOGLE_ROH)
    for uid, pp in (("K1", "fg:P1"), ("K2", "fg:P2")):
        assert b[uid]["_umbuchung"] and b[uid]["_paar"]["id"] == pp and b[uid]["_paar"]["grund"] == "google_ohne_beleg"
    assert not b["K3"]["_umbuchung"] and "_paar" not in b["K3"]
    assert _summe(liste, "musterradio")["summe_aus"] == 0.0 and _summe(liste, "google")["summe_aus"] == round(4.59 + 1.99 + 2 * 49.99, 2)
    # mit Beleg nur auf einer Seite entscheidet der Beleg: Karte mit eigenem Kartenbeleg bleibt eigene Zahlung
    nah = [*GOOGLE_ROH[:4], _b("2026-10-04", -49.99, "Google", "", konto=PAYPAL, umsatzart="Sonstige", bid="P3"),
           GOOGLE_ROH[5]]
    b, _ = _vorbereiten(nah, mails=MAILS)
    assert b["K3"]["_google"]["zahlung"] == "Mastercard ··1234" and not b["K3"]["_umbuchung"] and "_paar" not in b["K3"]


def test_haushalt_bleibt_wie_bisher():
    """Im erfundenen Haushalt bucht PayPal nur über markierte Umbuchungen ab – nichts wird neu Umbuchung."""
    import beispiel

    bestand: dict = {}
    bu.zusammenfuehren(bestand, beispiel.haushalt(), beispiel.STAND)
    liste = gesamt.vorbereiten(bu.aktiv(bestand), {})
    paare = [b for b in liste if b.get("_paar")]
    # Spotify über PayPal: Zahlung und Abbuchung vom Girokonto verbunden, die Abbuchung war schon Umbuchung
    assert paare and all(b["_paar"]["herkunft"] == "finanzguru" for b in paare)
    assert {b["konto"] for b in paare} == {GIRO, PAYPAL}


def test_empfaenger_bei_abbuchung_durch_paypal():
    """Ab 1.27.0: Bucht PayPal bei Bank oder Karte ab, ist der Empfänger das PayPal-Konto – mit Paar wie ohne (fehlt
    die Zahlung im PayPal-Konto, zählt die Abbuchung weiter selbst)."""
    b, liste = _vorbereiten([
        _b("2026-05-10", -12.99, "Musterversand", "", konto=PAYPAL, umsatzart="Sonstige", bid="P1"),
        _b("2026-05-12", -12.99, "Musterversand", "2041/PP.2222.PP/. Musterversand GmbH, Ihr Einkauf bei Musterversand "
           "GmbH", bid="G1"),
        # ohne Zahlung im PayPal-Konto: Empfänger PayPal, zählt aber selbst (keine Umbuchung)
        _b("2026-05-20", -7.5, "Musterhosting", "2042/PP.2222.PP/. Musterhosting UG, Ihr Einkauf bei Musterhosting UG",
           bid="G2"),
        # gewöhnliche Lastschrift: kein Empfänger extra
        _b("2026-05-21", -30.0, "Stadtwerke Musterstadt", "Abschlag Strom", bid="G3"),
    ])
    assert b["G1"]["_umbuchung"] and b["G1"]["_empfaenger"] == f"PayPal ({PAYPAL})"
    assert b["G1"]["_paypal_fuer"] == "Musterversand"
    assert not b["G2"]["_umbuchung"] and b["G2"]["_empfaenger"] == f"PayPal ({PAYPAL})"
    assert b["G2"]["_paypal_fuer"] == "Musterhosting UG"
    assert "_empfaenger" not in b["G3"] and "_empfaenger" not in b["P1"]
    r = _summe(liste, "musterhosting")
    k = r["buchungen"][0]
    assert k["empfaenger"] == f"PayPal ({PAYPAL})" and k["paypal_fuer"] == "Musterhosting UG" and not k["umbuchung"]
    assert _summe(liste, "stadtwerke")["buchungen"][0]["empfaenger"] == ""
