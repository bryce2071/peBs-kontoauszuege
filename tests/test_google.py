"""Google-Belege aus dem Postfach (Google Play, PayPal) – erfundene Mails und Buchungen, keine echten Daten."""

import copy

from beispiel import PAYPAL, _b

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt
from custom_components.pebs_kontoauszuege import google as g

KARTE = "Musterbank Visa KK"
GIRO = "Musterbank Giro"
STAND = "2026-11-30"
KONTEXT = {"heute": "2026-12-01", "stand": STAND, "puffer": 300, "ablage": "Drive › export"}
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember")

ENDE_PLAY = (
    "Google Commerce Limited \nGordon House \nBarrow Street \nDublin 4 \nIreland \n Widerrufsrecht : Informationen "
    "zum Widerrufsrecht finden Sie in den angehängten Nutzungsbedingungen.")


def play_mail(uid, datum, kopf, nr, zeit, artikel, preis, gesamt_text, zahlung, abo=True):
    """Beleg von Google Play so, wie der peBs Assistent ihn liest (Text wie ein einfacher Leser)."""
    return {"uid": uid, "datum": datum, "von": "Google Play <googleplay-noreply@google.com>",
            "betreff": f"Beleg für deine Google Play-Bestellung vom {zeit[:10]}",
            "text": (f"Vielen Dank\n{kopf} \nBestellnummer: {nr}\nBestelldatum: {zeit} MEZ \n Dein Konto: "
                     f"erika@example.org \nArtikel \nPreis \n{artikel} \n{preis} \n"
                     + ("Abo mit automatischer Verlängerung \n" if abo else "")
                     + f" Gesamt : \n{gesamt_text} \n (enthält MwSt. in Höhe von 0,48 €)\nZahlungsmethode: \n"
                     f"{zahlung} \nGesammelte Play-Punkte \n+4 \n{ENDE_PLAY}")}


MAILS_PLAY = [
    # neues Monatsabo, mit PayPal
    play_mail("101", "2026-08-09T10:00+02:00", "Du hast bei Google Play ein Abo von Google Commerce Limited gekauft. "
              "Dein Abo wird am 09.09.2026 automatisch verlängert , sofern du es nicht vorher kündigst.",
              "GPA.3300-1111-2222-33333", "09.08.2026 10:00:12", "Musterapp Plus (Musterapp - Notizen & Listen) \n"
              "(von Muster GmbH)", "3,49 €/Monat", "3,49 €/Monat", "PayPal: erika@example.org"),
    # Verlängerung desselben Abos
    play_mail("102", "2026-09-09T10:00+02:00", "Das Abo, das du über Google Play bei Google Commerce Limited "
              "abgeschlossen hast, wurde verlängert und der entsprechende Betrag wurde dir in Rechnung gestellt.",
              "GPA.3300-1111-2222-33333..0", "09.09.2026 10:00:15", "Musterapp Plus (Musterapp - Notizen & Listen) \n"
              "(von Muster GmbH)", "3,49 €/Monat", "3,49 €/Monat", "PayPal: erika@example.org"),
    # Probeabo endet → erste Zahlung, mit der PayPal Card
    play_mail("103", "2026-03-15T09:07+01:00", "Dein Probeabo von Muster VPN: Schnell & Sicher ist abgelaufen. Das Abo "
              "verlängert sich nun zum Preis von \n8,49 €/Monat.", "GPA.3300-4444-5555-66666..0",
              "15.03.2026 09:07:15", "1 month subscription (Muster VPN: Schnell & Sicher) \n(von Muster VPN Ltd.)",
              "8,49 €/Monat", "8,49 €/Monat", "Mastercard-1234"),
    # Probeabo angemeldet: 0,00 € – keine Zahlung
    play_mail("104", "2026-03-12T09:07+01:00", "Du hast dich bei Google Play für ein Probeabo bei Google Commerce "
              "Limited angemeldet. Der Testzeitraum endet am 15.03.2026 .", "GPA.3300-4444-5555-66666",
              "12.03.2026 09:07:55", "1 month subscription (Muster VPN: Schnell & Sicher) \n(von Muster VPN Ltd.)",
              "0,00 €", " 0,00 €", "Mastercard-1234"),
    # Kauf eines Familienmitglieds mit der Familienzahlungsmethode (Kreditkarte)
    play_mail("105", "2026-04-18T21:15+02:00", "Mia Muster hat bei Google Play einen Artikel von Google Commerce "
              "Limited gekauft und dazu die Familienzahlungsmethode verwendet.", "GPA.3300-7777-8888-99999",
              "18.04.2026 21:15:27", "Muster Möbelpaket (Musterwelt ®) \n(von Muster Games)", "3,29 €", "3,29 €",
              "Familienzahlungsmethode", abo=False),
    # Spiel, teils mit Play-Guthaben bezahlt: vom PayPal-Konto kommt nur der Rest
    {"uid": "106", "datum": "2026-07-27T19:49+02:00", "von": "Google Play <googleplay-noreply@google.com>",
     "betreff": "Beleg für deine Google Play-Bestellung vom 27.07.2026",
     "text": "Vielen Dank\nDu hast bei Google Commerce Limited auf Google Play eingekauft. \nBestellnummer: "
             "GPA.3300-1212-3434-56565\nBestelldatum: 27.07.2026 19:49:42 MESZ \nArtikel \nPreis \nMuster Insel "
             "Abenteuer \n(von Muster Digital) \n7,49 € \n Gesamt : 7,49 € \n (enthält MwSt. in Höhe von 1,20 €)\n"
             "Zahlungsmethoden: \nGoogle Play-Guthaben: 1,50 € \nPayPal: erika@example.org: 5,99 € \nGesammelte Play "
             "Points \n+11 \n" + ENDE_PLAY},
    # Play Points eingelöst – kein Geld
    {"uid": "107", "datum": "2026-08-11T19:54+02:00", "von": "Google Play <googleplay-noreply@google.com>",
     "betreff": "Beleg für deine Google Play-Bestellung vom 11.08.2026",
     "text": "Du hast Google Play Points für Play-Guthaben eingelöst.\nBestellnummer: GPP.4500-1111-2222-33333\n"
             "Bestelldatum: 11.08.2026 19:54:52 MESZ \nArtikel \nEingelöste Play Points \nGoogle Play-Guthaben in Höhe "
             "von 2 € \n200 \n"},
    # Abo-Änderung (Speicherplatz größer), anteiliger Betrag mit Kreditkarte
    {"uid": "108", "datum": "2026-01-19T18:22+01:00", "von": "Google Play <googleplay-noreply@google.com>",
     "betreff": "Du hast dein Abo für Muster Cloud aktualisiert",
     "text": "Du hast dein Abo für Google Commerce Limited aktualisiert. Abos verwalten . \nBestellnummer: "
             "SOP.3300-2222-3333-44444\nBestelldatum: 19.01.2026 18:22:56 MEZ \n Dein Konto: erika@example.org \n"
             "Artikel \nPreis \n Ausstehender Betrag, der für den Zeitraum ab heute bis zum 31.10.2026 berechnet wird. "
             "\n(von Muster Cloud Inc.) \n 31,17 € \n Gesamt : \n 31,17 € \n (enthält MwSt. in Höhe von 4,98 €)\nHier "
             "findest du eine Zusammenfassung der Änderungen: \nBisheriges Abo: \n19,99 €/Jahr \n100 GB (Muster Cloud) "
             "\nJahresabonnement ‐ Storniert \nNeues Abo: \n49,99 €/Jahr \n1 TB (Muster Cloud) \nJahresabonnement ‐ "
             "Sofort aktiv \nZahlungsmethode: \n Visa-5678 \nGesammelte Play Points \n+24 \n" + ENDE_PLAY},
]


def pp_alt(uid, datum, code, betrag, beschreibung):
    """PayPal-Beleg im Aufbau bis 2022 (mit Beschreibung)."""
    return {"uid": uid, "datum": datum, "von": "service@paypal.de", "betreff": "Beleg für Ihre Zahlung an Google",
            "text": f"Hallo Erika Mustermann! \nSie haben eine Zahlung über €{betrag} EUR an Google gesendet\n"
                    f"Transaktionscode Transaktionsdatum \n{code} [ {datum[8:10]}.{datum[5:7]}.{datum[:4]} "
                    "21:14:09 MESZ \n"
                    "Händler Anweisungen an Händler \nGoogle Sie haben keine Anweisungen eingegeben. \n"
                    "Rechnungsnummer \n"
                    "100000000000000001 \nBESCHREIBUNG EINZELPREIS MENGE BETRAG \n"
                    f"{beschreibung} €{betrag} EUR 1 €{betrag} EUR \nZwischensumme €{betrag} EUR \n"
                    f"Summe €{betrag} EUR \n"
                    f"Verwendete Zahlungsquellen (gesamt) \nMusterbank (Bestätigt) x-9876 €{betrag} EUR \n"
                    "Probleme mit dieser Transaktion?"}


def pp_ohne(uid, datum, code, betrag, haendler="Google", deskriptor="GOOGLE YOUTUBE"):
    """PayPal-Beleg im Aufbau 2023/2024 (ohne Beschreibung, nur Kreditkarten-Text)."""
    return {"uid": uid, "datum": datum, "von": "service@paypal.de", "betreff": f"Beleg für Ihre Zahlung an {haendler}",
            "text": f"Hallo Erika Mustermann! \nSie haben €{betrag} EUR an {haendler} gezahlt\nZahlung anzeigen oder "
                    f"verwalten [ \nTransaktionscode Transaktionsdatum \n{code} [ {int(datum[8:10])}. "
                    f"{MONATE[int(datum[5:7]) - 1]} {datum[:4]} \nHändler \n{haendler} \n"
                    f"noreply+support@google.com \nZwischensumme €{betrag} EUR \nSumme €{betrag} EUR \n"
                    f'Zahlung €{betrag} EUR \nDer Betrag wird auf Ihrer Kreditkartenabrechnung als "PAYPAL '
                    f'*{deskriptor} " ausgewiesen. \nZahlung gesendet an noreply+support@google.com \n{haendler} '
                    f"bezahlt mit \nVisa-5678 €{betrag} EUR \n"
                    "Zahlung anzeigen oder verwalten ["}


def pp_neu(uid, datum, code, betrag, artikel, haendler="Google", guthaben=0.0):
    """PayPal-Beleg im Aufbau ab 2025 (Artikel vor „Menge:“, Quellen mit Guthaben)."""
    bank = round(float(betrag.replace(",", ".")) - guthaben, 2)
    quellen = (f"Musterbank eG\nGirokonto ••9876\n{str(bank).replace('.', ',')} € EUR\n"
               + (f"PayPal-Guthaben\n{str(guthaben).replace('.', ',')}0 € EUR\n" if guthaben else ""))
    return {"uid": uid, "datum": datum, "von": "PayPal <service@paypal.de>",
            "betreff": f"Beleg für Ihre Zahlung an {haendler}",
            "text": f"Hallo Erika Mustermann! \nSie haben {betrag} € EUR an {haendler} gezahlt\nWir buchen den Betrag "
                    f"innerhalb von ein bis zwei Werktagen von Ihrem Bankkonto ab.\nHändler {haendler} \n "
                    f"noreply+support@goog... \nTransaktionsdatum {datum[8:10]}.{datum[5:7]}.{datum[:4]} \n"
                    f"Bestellnummer 200000000000000001 \nZahlungsdetails anzeigen [ \n{artikel} {betrag} € \n"
                    "Menge: 1 \n"
                    f"Zwischensumme {betrag} € \nGesamtbetrag {betrag} € EUR \n{haendler} bezahlt mit \n{quellen}"
                    f"Transaktionscode: {code} \nIhre Zahlung wurde gesendet von erika@example.org"}


MAILS_PP = [
    pp_alt("201", "2023-05-12T21:14+02:00", "1AA00000000000001", "9,49", "Muster Video Premium"),
    pp_alt("202", "2023-06-12T21:14+02:00", "1AA00000000000002", "9,49", "Muster Video Premium"),
    pp_ohne("203", "2023-07-12T21:14+02:00", "1AA00000000000003", "10,49"),
    pp_ohne("204", "2023-08-12T21:14+02:00", "1AA00000000000004", "10,49"),
    # PayPal-Beleg zur Play-Zahlung vom 09.08.2026 (gleicher Betrag, gleiche Zeit) → wird eins mit dem Play-Beleg
    pp_neu("205", "2026-08-09T10:00+02:00", "1AA00000000000005", "3,49", "Musterapp Plus (Mus...",
           haendler="Google Payment Irela..."),
    # PayPal Card bei Google Play (zum Probeabo-Ende)
    {"uid": "206", "datum": "2026-03-15T09:07+01:00", "von": "service@paypal.de",
     "betreff": "Dein Beleg für deinen Einkauf mit der PayPal Card",
     "text": "Hallo Erika Mustermann, \nDein Beleg für deinen Einkauf mit der PayPal Card\nDu hast deine PayPal "
             "Card bei "
             "GOOGLE*GOOGLE PLAY APP am 15. März 2026 verwendet.\nTransaktionsdetails \nTransaktionscode \n"
             "1AA00000000000006 \nTransaktionsdatum \n15. März 2026 \nTransaktionstyp \nEinkauf \nHändler:in \n"
             "GOOGLE*GOOGLE PLAY APP \nGesamtbetrag \n8,49 € EUR \nBezahlt mit Musterbank eG x9876 \n8,49 € EUR \n"},
    # Teils mit PayPal-Guthaben: von der Bank kommen nur 4,99 €
    pp_neu("207", "2026-07-15T20:31+02:00", "1AA00000000000007", "19,99", "Muster Video Premium", guthaben=15.0),
    # Rückzahlung für den Kauf vom 27.07.2026
    {"uid": "208", "datum": "2026-07-30T20:46+02:00", "von": "service@paypal.de",
     "betreff": "Sie haben eine Rückzahlung von Google Payment Ireland Limited erhalten",
     "text": "Hallo Erika Mustermann! \nGoogle Payment Ireland Limited hat Ihnen 5,99 € EUR für Ihren Einkauf vom "
             "20260727T194942.000 IST zurückgezahlt\nTransaktionscode Transaktionsdatum \n1AA00000000000008 "
             "20260730T184500.000 IST \nRückzahlung auf Musterbank eG x-9876 \n5,99 € EUR \n"},
    # Autorisierung ist keine Zahlung
    {"uid": "209", "datum": "2026-10-01T10:00+02:00", "von": "service@paypal.de",
     "betreff": "Sie haben eine Zahlung an Google Payment Limited autorisiert",
     "text": "Hallo Erika Mustermann! \nSie haben eine Zahlung über €4,00 EUR an Google Payment Limited autorisiert"},
]


def belege(play=MAILS_PLAY, pp=MAILS_PP):
    aus = [b for b in (g.mail_lesen("play", m) for m in play) if b]
    aus += [b for b in (g.mail_lesen("paypal", m) for m in pp) if b]
    return aus


def beleg(belege_liste, uid):
    return next(b for b in belege_liste if b["uid"] == uid)


# ---------------------------------------------------------------- Lesen

def test_play_abo_verlaengerung_und_probeabo():
    alle = belege()
    a = beleg(alle, "101")
    assert (a["art"], a["betrag"], a["abo"], a["zahlung"], a["zahlart"]) == ("abo", 3.49, "Monat", "PayPal", "paypal")
    assert (a["artikel"], a["app"], a["entwickler"]) == (
        "Musterapp Plus", "Musterapp - Notizen & Listen", "Muster GmbH")
    assert a["naechste"] == "2026-09-09" and a["datum"] == "2026-08-09" and a["nr"] == "GPA.3300-1111-2222-33333"
    assert beleg(alle, "102")["art"] == "verlaengerung"
    vpn = beleg(alle, "103")
    assert (vpn["art"], vpn["betrag"], vpn["zahlung"]) == ("probe_ende", 8.49, "Mastercard ··1234")
    assert "Probeabo" in vpn["hinweis"]
    # Probeabo-Anmeldung (0,00 €) und eingelöste Play Points zahlen nichts
    assert not any(b["uid"] in ("104", "107") for b in alle)
    assert "erika@example.org" not in str(alle)  # keine Mailadresse im Beleg


def test_play_familie_guthaben_und_aenderung():
    alle = belege()
    f = beleg(alle, "105")
    assert (f["art"], f["kaeufer"], f["betrag"], f["app"]) == ("familie", "Mia", 3.29, "Musterwelt ®")
    spiel = beleg(alle, "106")
    assert (spiel["betrag"], spiel["gesamt"], spiel["guthaben"], spiel["app"]) == (5.99, 7.49, 1.5, "")
    assert spiel["artikel"] == "Muster Insel Abenteuer"
    neu = beleg(alle, "108")
    assert (neu["art"], neu["betrag"], neu["artikel"], neu["app"], neu["abo"]) == (
        "aenderung", 31.17, "1 TB", "Muster Cloud", "Jahr")
    assert neu["zahlung"] == "Visa ··5678"


def test_paypal_formate():
    alle = belege()
    alt = beleg(alle, "201")
    assert (alt["betrag"], alt["artikel"], alt["code"], alt["datum"], alt["haendler"]) == (
        9.49, "Muster Video Premium", "1AA00000000000001", "2023-05-12", "Google")
    assert alt["quellen"] == [{"name": "Musterbank", "art": "bank", "betrag": 9.49}]
    ohne = beleg(alle, "203")
    assert (ohne["artikel"], ohne["deskriptor"], ohne["datum"]) == ("", "YouTube", "2023-07-12")
    assert ohne["quellen"][0]["betrag"] == 10.49  # „Visa-5678 €10,49“: die Kartennummer ist kein Betrag
    neu = beleg(alle, "205")
    assert (neu["artikel"], neu["gekuerzt"], neu["haendler"]) == ("Musterapp Plus (Mus", True, "Google Play")
    karte = beleg(alle, "206")
    assert (karte["art"], karte["betrag"], karte["datum"], karte["code"]) == (
        "karte", 8.49, "2026-03-15", "1AA00000000000006")
    teil = beleg(alle, "207")
    assert teil["bank_betrag"] == 4.99
    rueck = beleg(alle, "208")
    assert (rueck["richtung"], rueck["betrag"], rueck["bezug"], rueck["datum"]) == (
        "ein", 5.99, "2026-07-27", "2026-07-30")
    assert not any(b["uid"] == "209" for b in alle)


def test_datum_lesen():
    assert g.datum_lesen("7. Januar 2024") == "2024-01-07"
    assert g.datum_lesen("Order date: Mar 20, 2026 7:45:32 PM CET") == "2026-03-20"
    assert g.datum_lesen("20230710T194553.000 IST") == "2023-07-10"
    assert g.datum_lesen("05.08.2026 10:00:12") == "2026-08-05"


def test_produktname():
    assert g.produkt({"artikel": "Musterapp Plus", "app": "Musterapp - Notizen & Listen"})[0] == "Musterapp Plus"
    assert g.produkt({"artikel": "1 month subscription", "app": "Muster VPN: Schnell & Sicher"})[0] == "Muster VPN"
    assert g.produkt({"artikel": "2 TB", "app": "Muster Cloud"})[0] == "Muster Cloud – 2 TB"
    assert g.produkt({"artikel": "Premium für 1 Jahr", "app": "Muster Rechner - Pro"})[0] == "Muster Rechner"
    assert g.produkt({"artikel": "Muster Video Premium"}) == ("Muster Video Premium", "google:muster video premium")
    # gleiche App, anderer Artikel → derselbe Schlüssel (ein Vertrag)
    assert g.produkt({"artikel": "200 GB", "app": "Muster Cloud"})[1] == g.produkt({"artikel": "2 TB",
                                                                                    "app": "Muster Cloud"})[1]


# ---------------------------------------------------------------- Zusammenführen

def test_zusammenfuehren_play_und_paypal():
    zus = g.zusammenfuehren(belege())
    app = next(b for b in zus if b["uid"] == "101")
    assert app["code"] == "1AA00000000000005" and app["paypal_id"] == "pa205"
    assert not any(b["uid"] == "205" for b in zus)  # der PayPal-Beleg steckt im Play-Beleg
    vpn = next(b for b in zus if b["uid"] == "103")
    assert vpn["code"] == "1AA00000000000006" and vpn["zahlung"] == "PayPal Card"


def test_serie_ergaenzt_beschreibung_und_rueckzahlung_den_kauf():
    zus = g.zusammenfuehren(belege())
    for uid in ("203", "204"):
        b = next(b for b in zus if b["uid"] == uid)
        assert (b["artikel"], b["artikel_quelle"], b["abo"]) == ("Muster Video Premium", "serie", "Monat")
    rueck = next(b for b in zus if b["uid"] == "208")
    assert rueck["artikel"] == "Muster Insel Abenteuer" and "27.07.2026" in rueck["hinweis"]


# ---------------------------------------------------------------- Zuordnung zu Buchungen

def buchungen_roh():
    gp = "Google Play Store"
    return [
        # PayPal-Konto: die echten Zahlungen; Bank: Abbuchung derselben Zahlung (Umbuchung)
        _b("2023-05-12", -9.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="Y1"),
        _b("2023-06-12", -9.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="Y2"),
        _b("2023-07-12", -10.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="Y3"),
        _b("2023-08-12", -10.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="Y4"),
        _b("2023-09-12", -10.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="Y5"),  # Beleg fehlt im Postfach
        _b("2023-07-14", -10.49, "Google Play Store", "1040/PP.1111.PP/. Google, Ihr Einkauf bei Google",
           umbuchung=True, bid="Y3B"),
        _b("2026-08-09", -3.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="M1"),
        _b("2026-09-09", -3.49, "Musterapp", "", konto=PAYPAL, umsatzart="Sonstige", bid="M2"),  # ohne „Google“
        _b("2026-03-16", -8.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="V1"),
        _b("2026-03-17", -8.49, gp, "1052/. GOOGLE.GOOGLE PLAY APP, Ihr Einkauf bei GOOGLE.GOOGLE PLAY APP",
           umbuchung=True, bid="V1B"),
        _b("2026-04-19", -3.29, gp, "Google Play Store", konto=KARTE, umsatzart="Sonstige", bid="F1"),
        _b("2026-07-27", -5.99, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="S1"),
        _b("2026-07-30", 5.99, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid="S2"),
        _b("2026-07-17", -4.99, gp, "1051/PP.1111.PP/. Google, Ihr Einkauf bei Google", bid="T1"),
        _b("2026-01-20", -31.17, gp, "Google", konto=KARTE, umsatzart="Sonstige", bid="C1"),
        # ohne Beleg im Postfach
        _b("2026-10-02", -21.99, gp, "1053/PP.2222.PP/. Google Payment Ireland Ltd.", bid="X1"),
        # anderer Händler bleibt außen vor
        _b("2026-08-09", -3.49, "Bäckerei Muster", "Kartenzahlung", konto=KARTE, umsatzart="Kartenzahlung",
           bid="B1"),
    ]


def vorbereitet(belege_liste=None):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, buchungen_roh(), STAND)
    google = {"belege": g.zusammenfuehren(belege_liste if belege_liste is not None else belege())}
    liste = gesamt.vorbereiten(bu.aktiv(bestand), {}, None, google)
    return {b["id"]: b for b in liste}, google


def test_zuordnung_echte_zahlungen():
    b, google = vorbereitet()
    assert b["Y1"]["_google"]["produkt"] == "Muster Video Premium" and b["Y1"]["_google"]["zuordnung"] == "betrag"
    assert b["Y3"]["_google"]["artikel_quelle"] == "serie"  # Beschreibung aus der Serie
    assert b["M1"]["_google"]["produkt"] == "Musterapp Plus" and b["M1"]["_google"]["code"] == "1AA00000000000005"
    # „Musterapp“ ohne „Google“ im Text: der Name der App genügt
    assert b["M2"]["_google"]["art"] == "verlaengerung"
    assert b["V1"]["_google"]["produkt"] == "Muster VPN" and b["V1"]["_google"]["art"] == "probe_ende"
    assert b["F1"]["_google"]["kaeufer"] == "Mia"  # Kreditkarte bucht am nächsten Tag
    assert b["S1"]["_google"]["produkt"] == "Muster Insel Abenteuer"  # 6,99 € = Rest nach dem Play-Guthaben
    assert b["S2"]["_google"]["art"] == "rueckzahlung" and b["S2"]["_google"]["produkt"] == "Muster Insel Abenteuer"
    assert b["C1"]["_google"]["produkt"] == "Muster Cloud – 1 TB"
    assert "_google" not in b["X1"] and b["X1"]["_google_kandidat"]
    assert "_google" not in b["B1"] and not b["B1"].get("_google_kandidat")
    assert google["zuordnung"] >= 12


def test_zuordnung_serie_umbuchung_und_teilbetrag():
    b, _ = vorbereitet()
    # Beleg fehlt, aber genau ein Monat nach einer belegten Abo-Zahlung im selben Konto
    assert b["Y5"]["_google"]["zuordnung"] == "serie" and b["Y5"]["_google"]["produkt"] == "Muster Video Premium"
    # Abbuchung bei der Bank zur PayPal-Zahlung
    assert b["Y3B"]["_google"]["zuordnung"] == "paar"
    assert b["V1B"]["_google"]["zuordnung"] == "paar" and b["V1B"]["_google"]["produkt"] == "Muster VPN"
    # PayPal-Guthaben deckte 15 €, von der Bank kamen 4,99 €
    assert b["T1"]["_google"]["produkt"] == "Muster Video Premium"


def test_filter_nur_google():
    b, _ = vorbereitet()
    liste = list(b.values())
    mit = {x["id"].split(":")[-1] for x in bu.suchen(liste, {"bestellung": "google", "pro_seite": 500})["buchungen"]}
    ohne = bu.suchen(liste, {"bestellung": "google_ohne"})
    # nur echte Zahlungen: die Umbuchungen derselben Zahlung (Bank) zählen nicht doppelt
    assert "Y1" in mit and "S2" in mit and not mit & {"Y3B", "V1B", "X1", "B1"}
    assert [x["id"].split(":")[-1] for x in ohne["buchungen"]] == ["X1"] and ohne["buchungen"][0]["google_ohne_beleg"]
    assert not bu.kurz(b["Y1"])["google_ohne_beleg"] and not bu.kurz(b["B1"])["google_ohne_beleg"]


def test_zwei_gleiche_buchungen_bekommen_beide_einen_beleg():
    mails = [play_mail("301", "2026-10-14T10:00+02:00", "Du hast bei Google Play ein Abo von Google Commerce Limited "
                       "gekauft.", "GPA.3300-0000-0000-00301", "14.10.2026 10:00:00", "Muster Zähler Plus (Muster "
                       "Zähler) \n(von Muster AG)", "1,99 €/Jahr", "1,99 €/Jahr", "PayPal: erika@example.org"),
             play_mail("302", "2026-10-14T10:02+02:00", "Du hast bei Google Commerce Limited auf Google Play "
                       "eingekauft.", "GPA.3300-0000-0000-00302", "14.10.2026 10:02:00", "Muster Spiel \n(von Muster)",
                       "1,99 €", "1,99 €", "PayPal: erika@example.org", abo=False)]
    zwei = [{"uid": "Z1", "datum": "2026-10-14", "betrag": -1.99, "konto": PAYPAL, "gegenpartei": "Google Play Store",
             "zweck": ""}, {"uid": "Z2", "datum": "2026-10-14", "betrag": -1.99, "konto": PAYPAL,
                            "gegenpartei": "Google Play Store", "zweck": ""}]
    z = g.zuordnen(zwei, g.zusammenfuehren(belege(mails, [])))
    assert {z["Z1"]["produkt"], z["Z2"]["produkt"]} == {"Muster Zähler Plus", "Muster Spiel"}


def test_mehrdeutig_bleibt_ohne_beleg():
    mails = [play_mail("401", "2026-09-04T10:00+02:00", "Du hast bei Google Commerce Limited auf Google Play "
                       "eingekauft.", "GPA.3300-0000-0000-00401", "04.09.2026 10:00:00", "Muster Eins \n(von A)",
                       "4,99 €", "4,99 €", "PayPal: erika@example.org", abo=False),
             play_mail("402", "2026-09-04T11:00+02:00", "Du hast bei Google Commerce Limited auf Google Play "
                       "eingekauft.", "GPA.3300-0000-0000-00402", "04.09.2026 11:00:00", "Muster Zwei \n(von B)",
                       "4,99 €", "4,99 €", "PayPal: erika@example.org", abo=False)]
    eine = [{"uid": "E1", "datum": "2026-09-04", "betrag": -4.99, "konto": PAYPAL, "gegenpartei": "Google Play Store",
             "zweck": ""}]
    assert g.zuordnen(eine, g.zusammenfuehren(belege(mails, []))) == {}


# ---------------------------------------------------------------- Gesamt: Verträge, Suche, Filter, Übersicht

def test_vertraege_je_produkt_suche_und_filter():
    gp = "Google Play Store"
    roh = []
    mails = []
    for i, monat in enumerate(("2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10")):
        roh.append(_b(f"{monat}-03", -4.99, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid=f"A{i}"))
        roh.append(_b(f"{monat}-04", -5.49, gp, "", konto=PAYPAL, umsatzart="Sonstige", bid=f"B{i}"))
        mails.append(play_mail(f"5{i}0", f"{monat}-03T09:00+02:00", "Das Abo, das du über Google Play bei Google "
                               "Commerce Limited abgeschlossen hast, wurde verlängert.",
                               f"GPA.3300-0000-0000-0050..{i}", f"03.{monat[5:]}.{monat[:4]} 09:00:00",
                               "Muster Radio Premium (Muster Radio) \n(von Radio AG)", "4,99 €/Monat", "4,99 €/Monat",
                               "PayPal: erika@example.org"))
        mails.append(play_mail(f"5{i}1", f"{monat}-04T09:00+02:00", "Das Abo, das du über Google Play bei Google "
                               "Commerce Limited abgeschlossen hast, wurde verlängert.",
                               f"GPA.3300-0000-0000-0051..{i}", f"04.{monat[5:]}.{monat[:4]} 09:00:00",
                               "Muster Wetter Pro (Muster Wetter) \n(von Wetter AG)", "5,49 €/Monat", "5,49 €/Monat",
                               "PayPal: erika@example.org"))
    bestand: dict = {}
    bu.zusammenfuehren(bestand, roh, STAND)
    kontext = {**KONTEXT, "google": {"belege": belege(mails, [])}}
    erg = gesamt.berechnen(bestand, copy.deepcopy(kontext))
    namen = sorted(v["name"] for v in erg["vertraege"] if "Muster" in v["name"])
    # ohne Belege wären beide Abos ein Vertrag „Google Play Store“ (Beträge 4,99 € und 5,49 € liegen nah beieinander)
    assert namen == ["Muster Radio Premium (Google Play)", "Muster Wetter Pro (Google Play)"]
    ue = erg["google"]
    assert (ue["buchungen"], ue["zugeordnet"], ue["ohne"], ue["play"]) == (12, 12, 0, 12)
    assert {p["produkt"] for p in ue["produkte"]} == {"Muster Radio Premium", "Muster Wetter Pro"}
    buchungen = erg["_buchungen"]
    treffer = bu.suchen(buchungen, {"suche": "wetter pro"})
    assert treffer["anzahl"] == 6 and treffer["buchungen"][0]["google"]["produkt"] == "Muster Wetter Pro"
    assert bu.suchen(buchungen, {"bestellung": "mit"})["anzahl"] == 12
    assert bu.suchen(buchungen, {"bestellung": "ohne"})["anzahl"] == 0


def test_ohne_belege_bleibt_alles_wie_bisher():
    bestand: dict = {}
    bu.zusammenfuehren(bestand, buchungen_roh(), STAND)
    erg = gesamt.berechnen(bestand, copy.deepcopy(KONTEXT))
    assert erg["google"] is None
    assert not any(b.get("_google") for b in erg["_buchungen"])


def test_neuer_titel_im_store_bleibt_dasselbe_produkt():
    alt = g.produkt({"artikel": "Musterapp Plus", "app": "Musterapp"})
    neu = g.produkt({"artikel": "Musterapp Plus", "app": "Musterapp: Notizen & Listen"})
    assert alt == neu == ("Musterapp Plus", "google:musterapp")


def test_uebersicht_mehrere_artikel_einer_app():
    x1 = {"id": "pl1", "quelle": "play", "datum": "2026-05-01", "betrag": 1.99, "artikel": "Möbelpaket",
          "app": "Musterwelt: Spiele & Spaß", "art": "kauf"}
    x2 = {**x1, "id": "pl2", "datum": "2026-05-09", "artikel": "Gartenpaket", "betrag": 2.99}
    buchungen = [{"uid": "a", "datum": "2026-05-01", "betrag": -1.99, "_google_kandidat": True,
                  "_google": g.info(x1, "betrag")},
                 {"uid": "b", "datum": "2026-05-10", "betrag": -2.99, "_google_kandidat": True,
                  "_google": g.info(x2, "betrag")}]
    p = g.uebersicht(buchungen, [x1, x2], STAND)["produkte"]
    assert [(x["produkt"], x["anzahl"], x["summe"], x["artikel"]) for x in p] == [("Musterwelt", 2, 4.98, 2)]


def test_name_nur_bei_passendem_betrag_pruefen(monkeypatch):
    """Buchungen ohne „Google“ im Text: der Name der App wird nur bei passendem Betrag und Datum geprüft – nicht bei
    jeder Buchung (bei 10 000 Buchungen dauerte die Auswertung sonst eine Minute)."""
    aufrufe = []
    echt = g._woerter
    monkeypatch.setattr(g, "_woerter", lambda b: aufrufe.append(b["uid"]) or echt(b))
    andere = [{"uid": f"x{i}", "datum": f"2026-0{1 + i % 9}-{10 + i % 18}", "betrag": -round(1 + i * 0.37, 2),
               "konto": GIRO, "gegenpartei": "Musterladen", "zweck": f"Einkauf {i}"} for i in range(3000)]
    andere.append({"uid": "M", "datum": "2026-08-10", "betrag": -3.49, "konto": PAYPAL, "gegenpartei": "Musterapp",
                   "zweck": ""})
    z = g.zuordnen(andere, g.zusammenfuehren(belege(MAILS_PLAY[:1], [])))
    assert z["M"]["produkt"] == "Musterapp Plus" and len(aufrufe) <= 3
