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
