"""Anderes PayPal-Konto (ab 1.38.0, paare.fremde_mandate): Ein zweites PayPal-Konto, z. B. das des Partners, bucht vom
selben Girokonto ab. Erfundene Buchungen, keine echten Daten."""

from beispiel import GIRO, PAYPAL, _b
from test_paypal_ausgaben import GL_PAYPAL, _lauf, _zahlung

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import paare


def _ab(tag, betrag, haendler, bid, mandat, kennung):
    text = f"100{bid}/PP.{kennung}.PP/. {haendler}, Ihr Einkauf bei {haendler}"
    return _b(f"2026-05-{tag:02d}", -betrag, haendler, text, "Freizeit", "Ausflug", konto=GIRO,
              umsatzart="SEPA-Lastschrift", mandat=mandat, gl=GL_PAYPAL, umbuchung=True, bid=bid)


def _roh(eigene=12, fremde=12):
    roh = []
    for i in range(eigene):
        roh.append(_zahlung(f"2026-05-{i + 1:02d}", 10 + i, f"Musterladen{'abcdefghijkl'[i]}", f"P{i}"))
        roh.append(_ab(i + 2, 10 + i, f"Musterladen{'abcdefghijkl'[i]}", f"E{i}", "MD-EIGEN", "1111"))
    for i in range(fremde):
        roh.append(_ab(i + 2, 50.5 + i, "Musterpark GmbH", f"F{i}", "MD-FREMD", "2222"))
    return roh


def test_anderes_paypal_konto_am_mandat_erkannt():
    # ohne Mandat, aber mit der Kennung des fremden bzw. eigenen Mandats im Zweck
    roh = [*_roh(), _ab(20, 77.7, "Musterkino", "OF", "", "2222"), _ab(20, 88.8, "Musterkino", "OE", "", "1111")]
    erg, b = _lauf(roh, {"paypal_konten": {"MD-FREMD": "Erika"}})
    f = bu.kurz(b["fg:F1"])
    assert f["paypal_fremd"] == {"mandat": "MD-FREMD", "name": "Erika"}
    assert f["empfaenger"] == "PayPal (Erika)" and f["paypal_fuer"] == "Musterpark GmbH"
    assert not f["umbuchung"] and f["paar"] is None
    assert b["fg:OF"]["_paypal_fremd"] and not b["fg:OE"].get("_paypal_fremd")
    e = bu.kurz(b["fg:E1"])
    assert e["paypal_fremd"] is None and e["empfaenger"] == f"PayPal ({PAYPAL})" and e["paar"]
    x, = erg["pruefungen"]["paypal_paare"]["fremd"]
    assert (x["mandat"], x["name"], x["anzahl"], x["umbuchung"]) == ("MD-FREMD", "Erika", 13, 0)
    assert x["haendler"][0] == "Musterpark GmbH"
    assert bu.kurz(_lauf(roh)[1]["fg:F1"])["empfaenger"] == "PayPal (anderes PayPal-Konto)"


def test_zufaellig_gleicher_betrag_wird_kein_paar():
    roh = [*_roh(fremde=24)[:24], *[_ab(i % 20 + 2, 50.5 + i, "Musterpark GmbH", f"F{i}", "MD-FREMD", "2222")
                                    for i in range(24)], _zahlung("2026-05-03", 51.5, "Anderer Laden", "PZ")]
    # „PayPal“ im Text und gleicher Betrag: ohne die Erkennung wäre es ein Paar
    _, b = _lauf(roh)
    assert b["fg:F1"]["_paypal_fremd"] and not b["fg:F1"].get("_paar") and not b["fg:PZ"].get("_paar")
    assert not b["fg:F1"]["_umbuchung"]


def test_ohne_haendler_zaehlt_nur_beim_anderen_konto_als_ausgabe():
    """Ab 1.39.0: Geld an Personen oder Raten – beim anderen PayPal-Konto die einzige Spur, beim eigenen Umbuchung."""
    roh = [*_roh(), _ab(21, 33.0, "", "FX", "MD-FREMD", "2222"), _ab(21, 44.0, "", "EX", "MD-EIGEN", "1111"),
           _ab(22, 35.0, "PayPal (Europe) S.a r.l.", "FP", "MD-FREMD", "2222")]
    erg, b = _lauf(roh)
    x, k = bu.kurz(b["fg:FX"]), erg["pruefungen"]["paypal_paare"]
    assert not x["umbuchung"] and x["paypal_ausgabe"] and x["paypal_bleibt"] is None and x["paypal_fuer"] == ""
    assert not b["fg:FP"]["_umbuchung"] and b["fg:FP"]["_paypal_ausgabe"]["fuer"] == ""
    assert b["fg:EX"]["_umbuchung"] and b["fg:EX"]["_paypal_bleibt"] == {"grund": "paypal"}
    assert k["fremd"][0]["umbuchung"] == 0 and k["ausgabe"] == 0 and k["bleibt"] == 1
    # eine eigene Angabe geht vor
    erg, b = _lauf(roh, {"buchungen": {"fg:FX": {"umbuchung": True}}})
    assert b["fg:FX"]["_umbuchung"] and erg["pruefungen"]["paypal_paare"]["fremd"][0]["summe_umbuchung"] == 33.0


def test_nicht_ohne_eigenes_mandat_und_nicht_bei_wenigen():
    for roh in (_roh(eigene=3), _roh(fremde=9)):
        erg, b = _lauf(roh)
        assert not any(x.get("_paypal_fremd") for x in b.values())
        assert erg["pruefungen"]["paypal_paare"]["fremd"] == []


def test_namen_setzen():
    n = paare.namen_setzen(None, "MD-FREMD", "  Erika   M ")
    assert n == {"MD-FREMD": "Erika M"} and paare.namen_setzen(n, "MD-FREMD", "") == {}
