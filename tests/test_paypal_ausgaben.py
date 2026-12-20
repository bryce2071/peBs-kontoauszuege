"""Abbuchungen von PayPal ohne Zahlung im PayPal-Konto (ab 1.29.0, paare.ausgaben_ohne_zahlung): Finanzguru führt sie
als Umbuchung ins PayPal-Konto, dort steht aber nur die „Automatische Aufladung“ – dann zählt die Abbuchung als
Ausgabe. Raten, „Später bezahlen“ und Geld ohne Händler bleiben Umbuchung, damit nichts doppelt zählt. Erfundene
Buchungen, keine echten Daten."""

from beispiel import GIRO, PAYPAL, TAGESGELD, _b

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, paare

GL_PAYPAL = "LU00ZZZ0000000000000000001"
GIRO2 = "Beispielbank Giro"
STAND = HEUTE = "2026-06-30"


def _lastschrift(datum, betrag, zweck, bid, konto=GIRO, gegen="", haupt="Freizeit", unter="Ausflug", umbuchung=True):
    """Lastschrift von PayPal beim Girokonto, wie Finanzguru sie liefert (Mandat von PayPal, oft als Umbuchung)."""
    return _b(datum, -betrag, gegen, zweck, haupt, unter, konto=konto, umsatzart="SEPA-Lastschrift",
              mandat="MD-PAYPAL-1", gl=GL_PAYPAL, umbuchung=umbuchung, bid=bid)


def _aufladung(datum, betrag, bid, von=GIRO):
    return _b(datum, betrag, f"{von} 1234567", "Automatische Aufladung", "Sonstiges", "Sonstiges", konto=PAYPAL,
              umsatzart="Sonstige", umbuchung=True, bid=bid)


def _zahlung(datum, betrag, haendler, bid, haupt="Shopping", unter="Online"):
    """Zahlung beim Händler im PayPal-Konto."""
    return _b(datum, -betrag, haendler, "", haupt, unter, konto=PAYPAL, umsatzart="Sonstige", bid=bid)


def _lauf(roh, anpassungen=None):
    bestand: dict = {}
    bu.zusammenfuehren(bestand, [dict(x) for x in roh], STAND)
    erg = gesamt.berechnen(bestand, {"heute": HEUTE, "stand": STAND, "anpassungen": anpassungen or {}})
    return erg, {x["uid"]: x for x in erg["_buchungen"]}


def test_nur_aufladung_im_paypal_konto_zaehlt_als_ausgabe():
    """Im PayPal-Konto steht zur Abbuchung nur die Aufladung: Die Abbuchung ist der einzige Beleg des Einkaufs und zählt
    als Ausgabe – die Aufladung bleibt Umbuchung (keine Einnahme). Zusammen zählt der Einkauf genau einmal."""
    roh = [_lastschrift("2026-05-04", 27.50, "10600000000001/. MUSTERPARK GMBH, Ihr Einkauf bei MUSTERPARK GMBH", "G1",
                        gegen="Musterpark GmbH"),
           _aufladung("2026-05-04", 27.50, "A1")]
    erg, b = _lauf(roh)
    g = b["fg:G1"]
    assert not g["_umbuchung"] and not g.get("_paar")
    assert g["_paypal_ausgabe"] == {"fuer": "MUSTERPARK GMBH", "aufladung": "2026-05-04", "konto": PAYPAL}
    assert g["_empfaenger"] == f"PayPal ({PAYPAL})" and g["_paypal_fuer"] == "MUSTERPARK GMBH"
    assert b["fg:A1"]["_umbuchung"]
    s = bu.suchen(erg["_buchungen"], {})
    assert (s["summe_aus"], s["summe_ein"]) == (27.5, 0.0)
    u = erg["pruefungen"]["paypal_paare"]
    assert (u["ausgabe"], u["summe_ausgabe"], u["ausgabe_ids"], u["bleibt"]) == (1, 27.5, ["fg:G1"], 0)
    k = bu.kurz(g)
    assert k["paypal_ausgabe"]["aufladung"] == "2026-05-04" and k["paypal_bleibt"] is None and not k["umbuchung"]


def test_raten_spaeter_bezahlen_und_ohne_haendler_bleiben_umbuchung():
    """Raten und „Später bezahlen“ bucht PayPal selbst ab („Ihr Einkauf bei PayPal (Europe) …“), Geld an Personen
    ohne Händler („Ihr Einkauf bei“ und nichts dahinter). Den Einkauf trägt die Zahlung im PayPal-Konto – zählten die
    Abbuchungen mit, wäre er doppelt. Nennt die Abbuchung von „Später bezahlen“ den Händler, findet sie die Zahlung
    im PayPal-Konto mit demselben Betrag einen Monat vorher."""
    raten = "PP.1234.PP . PayPal (Europe) S.a r.l. et Cie, SCA, Ihr Einkauf bei PayPal (Europe) S.a r.l. et Cie, SCA"
    roh = [_zahlung("2026-02-02", 300.0, "Mustermöbel", "P1", "Wohnen", "Möbel")]
    for i, d in enumerate(("2026-03-03", "2026-04-03", "2026-05-04")):
        roh += [_lastschrift(d, 100.0, f"1060000000010{i} {raten}", f"R{i}", gegen="PayPal Mustermöbel",
                             haupt="Wohnen", unter="Möbel"),
                _aufladung(d, 100.0, f"AR{i}")]
    roh += [_zahlung("2026-04-02", 64.90, "Musterversand", "P2"),
            _lastschrift("2026-05-04", 64.90, "10600000000020/. MUSTERVERSAND, Ihr Einkauf bei MUSTERVERSAND", "S1",
                         gegen="Musterversand", haupt="Shopping", unter="Online"),
            _aufladung("2026-05-04", 64.90, "AS1"),
            _lastschrift("2026-05-11", 35.0, "10600000000030/PP.4321.PP/. , Ihr Einkauf bei", "L1", gegen="PayPal",
                         haupt="Sonstiges", unter="Sonstiges"),
            _aufladung("2026-05-11", 35.0, "AL1")]
    erg, b = _lauf(roh)
    for uid in ("fg:R0", "fg:R1", "fg:R2", "fg:L1"):
        assert b[uid]["_umbuchung"] and b[uid]["_paypal_bleibt"] == {"grund": "paypal"}, uid
        assert b[uid]["_empfaenger"] == f"PayPal ({PAYPAL})" and "_paypal_fuer" not in b[uid]  # nicht „für PayPal …“
    s1 = b["fg:S1"]
    assert s1["_umbuchung"] and s1["_paypal_bleibt"]["grund"] == "zahlung" and s1["_paypal_bleibt"]["id"] == "fg:P2"
    assert not any(x.get("_paypal_ausgabe") for x in erg["_buchungen"])
    assert bu.suchen(erg["_buchungen"], {})["summe_aus"] == 364.9  # nur die Zahlungen im PayPal-Konto
    u = erg["pruefungen"]["paypal_paare"]
    assert (u["ausgabe"], u["bleibt"], u["bleibt_gruende"]) == (0, 5, {"paypal": 4, "zahlung": 1})


def test_anderer_betrag_beim_selben_haendler_ist_dieselbe_zahlung():
    """Umrechnung aus einer anderen Währung: Im PayPal-Konto 38,00 €, abgebucht 39,30 € beim selben Händler – dieselbe
    Zahlung, die Abbuchung bleibt Umbuchung. Ein anderer Händler mit demselben Betrag am selben Tag zählt dagegen."""
    roh = [_zahlung("2026-03-10", 38.0, "Musterladen", "P1"),
           _lastschrift("2026-03-11", 39.30, "10600000000040/PP.1234.PP/. MUSTERLADEN PTY. LTD., Ihr Einkauf bei "
                        "MUSTERLADEN PTY. LTD.", "G1", gegen="Musterladen"),
           _aufladung("2026-03-11", 39.30, "A1"),
           _lastschrift("2026-03-11", 39.30, "10600000000041/. BEISPIELKINO, Ihr Einkauf bei BEISPIELKINO", "G2",
                        gegen="Beispielkino", unter="Kino"),
           _aufladung("2026-03-11", 39.30, "A2")]
    _erg, b = _lauf(roh)
    assert b["fg:G1"]["_umbuchung"] and b["fg:G1"]["_paypal_bleibt"]["id"] == "fg:P1"
    assert not b["fg:G2"]["_umbuchung"] and b["fg:G2"]["_paypal_ausgabe"]["fuer"] == "BEISPIELKINO"


def test_zahlung_mit_eigener_abbuchung_gehoert_nicht_dazu():
    """Zwei Käufe zu je 21,99 € bei derselben App, abgebucht von zwei Girokonten: Im PayPal-Konto steht nur einer, und
    der hat schon seine Abbuchung (Paar). Die zweite Abbuchung ist ein eigener Einkauf und zählt."""
    roh = [_zahlung("2026-01-29", 21.99, "Musterplay", "P1", "Freizeit", "Apps"),
           _lastschrift("2026-02-02", 21.99, "10600000000050/PP.1234.PP/. MUSTERPLAY APP, Ihr Einkauf bei "
                        "MUSTERPLAY APP",
                        "G1", gegen="Musterplay", unter="Apps"),
           _aufladung("2026-02-02", 21.99, "A1"),
           _lastschrift("2026-02-02", 21.99, "10600000000051/PP.5678.PP/. MUSTERPLAY APP, Ihr Einkauf bei "
                        "MUSTERPLAY APP",
                        "G2", konto=GIRO2, gegen="Musterplay", unter="Apps"),
           _aufladung("2026-02-02", 21.99, "A2", von=GIRO2)]
    erg, b = _lauf(roh)
    gepaart = [u for u in ("fg:G1", "fg:G2") if (b[u].get("_paar") or {}).get("id") == "fg:P1"]
    ausgabe = [u for u in ("fg:G1", "fg:G2") if b[u].get("_paypal_ausgabe")]
    assert len(gepaart) == 1 and len(ausgabe) == 1 and gepaart != ausgabe
    assert bu.suchen(erg["_buchungen"], {})["summe_aus"] == 43.98


def test_eigene_angabe_und_umbuchungen_ohne_paypal_bleiben():
    """Eine eigene Angabe (Umbuchung ja) geht vor; eine Umbuchung zwischen eigenen Konten ohne PayPal bleibt, wie sie
    ist."""
    roh = [_lastschrift("2026-05-04", 27.50, "10600000000060/. MUSTERPARK GMBH, Ihr Einkauf bei MUSTERPARK GMBH", "G1",
                        gegen="Musterpark GmbH"),
           _aufladung("2026-05-04", 27.50, "A1"),
           _b("2026-05-05", -500.0, "Erika Muster", "Sparen", "Sparen", "Tagesgeld", umbuchung=True, bid="U1"),
           _b("2026-05-05", 500.0, "Erika Muster", "Sparen", "Sparen", "Tagesgeld", konto=TAGESGELD, umbuchung=True,
              bid="U2")]
    _erg, b = _lauf(roh, {"buchungen": {"fg:G1": {"umbuchung": True}}})
    assert b["fg:G1"]["_umbuchung"] and not b["fg:G1"].get("_paypal_ausgabe") and not b["fg:G1"].get("_paypal_bleibt")
    for uid in ("fg:U1", "fg:U2"):
        assert b[uid]["_umbuchung"] and not b[uid].get("_paypal_ausgabe") and not b[uid].get("_paypal_bleibt")


def test_spaeter_gefundenes_paar_macht_wieder_umbuchung():
    """Findet der Abgleich der Google-Belege später doch die Zahlung im PayPal-Konto, gilt wieder Finanzguru."""
    f = {"uid": "fg:G1", "datum": "2026-05-04", "betrag": -9.99, "konto": GIRO, "gegenpartei": "Musterapp",
         "_umbuchung": False, "_paypal_ausgabe": {"fuer": "Musterapp", "aufladung": None, "konto": None},
         "_google_vertrag": "Musterapp"}
    p = {"uid": "fg:P1", "datum": "2026-05-03", "betrag": -9.99, "konto": PAYPAL, "gegenpartei": "Musterapp"}
    paare.verbinden(f, p, "google")
    assert f["_umbuchung"] and f["_paar"]["herkunft"] == "finanzguru" and not f["_paar"]["beide_zaehlen"]
    assert "_paypal_ausgabe" not in f and "_google_vertrag" not in f


def test_monatsabo_ohne_zahlung_im_paypal_konto_wird_vertrag_beim_girokonto():
    """Ein Monatsabo über PayPal, dessen Zahlungen im PayPal-Konto fehlen: Der Vertrag beim Girokonto zählt als
    Ausgabe (bisher als Umbuchung), mit den nächsten Terminen."""
    roh = []
    for m in range(1, 7):
        d = f"2026-{m:02d}-19"
        roh += [_lastschrift(d, 7.99, f"1060000001{m:04d}/. MUSTERSTREAM, Ihr Einkauf bei MUSTERSTREAM", f"G{m}",
                             gegen="Musterstream", unter="Streaming"),
                _aufladung(d, 7.99, f"A{m}")]
    erg, _b2 = _lauf(roh)
    (v,) = [v for v in erg["vertraege"] if v["name"].startswith("Musterstream")]
    assert (v["konto"], v["zyklus"], v["anzahl"], v["umbuchung"], v["naechste"]) == (GIRO, "monatlich", 6, False,
                                                                                       "2026-07-19")
    assert not any(x["konto"] == PAYPAL for x in erg["vertraege"])  # aus den Aufladungen wird keiner
