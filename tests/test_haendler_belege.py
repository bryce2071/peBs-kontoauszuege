"""Belege von GitHub aus dem Postfach (ab 1.41.0, haendler_belege.py). Erfundene Mails und Buchungen."""

from custom_components.pebs_kontoauszuege import haendler_belege as hb, paypal_belege as pb


def _mail(uid, tag, posten="Sponsorships:\nmusterprojekt - $10 a month\nSponsorship Amount: $10.00 USD", von=None):
    return {"uid": uid, "datum": f"{tag}T20:00+02:00", "von": von or "GitHub <noreply@github.com>",
            "betreff": "[GitHub] Payment Receipt for muster",
            "text": f"We received payment.\n-----\nGITHUB RECEIPT - PERSONAL SUBSCRIPTION - muster \n{posten}\n"
                    "Total: $10.00 USD*\nCharged to: Card\nTransaction ID: ch_MUSTER1\nDate: 1 Jan 2026\nGitHub, Inc."}


def _b(uid, tag, betrag=-9.0, name="GitHub", **mehr):
    return {"uid": uid, "datum": tag, "betrag": betrag, "gegenpartei": name, "zweck": "", **mehr}


def test_lesen():
    x = hb.lesen(_mail("1", "2026-05-17"))
    assert (x["artikel"], x["dollar"], x["nr"], x["id"]) == (
        "Sponsoring musterprojekt – 10 $ im Monat", 10.0, "ch_MUSTER1", "hb1")
    assert hb.lesen(_mail("2", "2026-05-17", "Musterplan - month: $10.00 USD\nTax: $0.00 USD"))["artikel"] == \
        "Musterplan – month: 10.00 $"
    assert hb.lesen(_mail("3", "2026-05-17", von="service@paypal.de")) is None
    assert pb.lesen(_mail("4", "2026-05-17")) is None


def test_zahlung_abbuchung_und_fehlender_monat():
    b = [_b("a", "2026-05-18"), _b("a2", "2026-05-20", _paar={"rolle": "abbuchung", "id": "a"}),
         _b("b", "2026-06-18"), _b("c", "2026-07-18"), _b("d", "2026-05-18", name="Musterladen"),
         _b("e", "2026-05-18", betrag=-90.0)]
    hb.anwenden(b, [hb.lesen(_mail("1", "2026-05-17")), hb.lesen(_mail("2", "2026-07-17"))])
    assert [(x.get("_haendler_beleg") or {}).get("zuordnung") for x in b] == ["datum", "paar", "serie", "datum", None, None]
    assert "nr" not in b[2]["_haendler_beleg"]


def test_zwei_verschiedene_am_selben_tag_bleiben_offen():
    b = [_b("a", "2026-05-18")]
    hb.anwenden(b, [hb.lesen(_mail("1", "2026-05-17")), hb.lesen(_mail("2", "2026-05-17", "Musterplan"))])
    assert "_haendler_beleg" not in b[0]


def _amazon():
    return {"uid": "9", "datum": "2026-05-10T10:00+02:00", "von": "Amazon.de <bestellbestaetigung@amazon.de>", "betreff": "x",
            "text": """Bestellung # 301-1111111-1111111
Bestellung # 301-2222222-2222222
Guten Tag,
Bestellnummer # 301-1111111-1111111
Endbetrag:
EUR 12,40
Gewählte Zahlungsart:
Bankeinzug
Musterlampe rot
Zustand: Neu
Verkauft von: Muster
EUR 12,40
Bestellnummer # 301-2222222-2222222
Endbetrag inkl. USt.:
EUR 30,00
2 x Musterkabel
Verkauft von: Muster
EUR 5,00
Musterregal
Zustand: Neu
Verkauft von: Muster
EUR 20,00
Wenn du ein mobiles Gerät verwendest"""}


def test_amazon_lesen_und_zuordnen():
    x = hb.lesen(_amazon())
    assert [(o["nr"][-1], o["summe"], [p[0] for p in o["posten"]]) for o in x["bestellungen"]] == [
        ("1", 12.4, ["Musterlampe rot"]), ("2", 30.0, ["2 x Musterkabel", "Musterregal"])]
    neu = hb.lesen({**_amazon(), "text": "Bestellung #\n301-3333333-3333333\nBestelldetails anzeigen\nMusterbuch...\n"
                    "Verkauft von: Muster\nMenge: 1\nEUR 17,99\nEndbetrag inkl. USt.:\nEUR 16,99\nGewählte Zahlungsart:"})
    assert neu["bestellungen"] == [{"nr": "301-3333333-3333333", "summe": 16.99, "posten": [["Musterbuch...", 17.99]]}]
    b = [_b("a", "2026-05-12", -20.0, "Amazon", zweck="301-2222222-2222222 AMZN Mktp DE"),
         _b("b", "2026-05-13", -12.4, "Amazon"), _b("c", "2026-05-13", -12.4, "Musterladen"),
         _b("d", "2026-05-12", -7.0, "Amazon", zweck="301-9999999-9999999 AMZN")]
    hb.anwenden(b, [x])
    assert [(y.get("_haendler_beleg") or {}).get("artikel") for y in b] == ["Musterregal", "Musterlampe rot", None, None]
    assert b[0]["_haendler_beleg"]["zuordnung"] == "nummer" and b[1]["_haendler_beleg"]["zuordnung"] == "betrag"


def test_amazon_neues_format():
    x = hb.lesen({**_amazon(), "text": "Bestellt: „Musterlampe...“\nBestellnr. \u202b301-4444444-4444444\nBestellung ansehen oder ändern\n"
                  "Musterlampe rot...\nVerkauf durch Muster\nZustand: Neu\nMenge: 1\n1.007\n99\n€\n1.007 99 €\n"
                  "Musterkabel\nVerkauf durch Muster\nZustand: Neu\nMenge: 2\n5\n00\n€\n5 00 €\nSumme\n1,017.99€\nAmazon.de ist"})
    assert x["bestellungen"] == [{"nr": "301-4444444-4444444", "summe": 1017.99,
                                  "posten": [["Musterlampe rot...", 1007.99], ["Musterkabel", 5.0]]}]
