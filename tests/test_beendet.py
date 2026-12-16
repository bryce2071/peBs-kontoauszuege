"""Verträge als beendet markieren und „gekündigt zum“ (ab 1.24) – am erfundenen Haushalt aus beispiel.py."""

import beispiel

from custom_components.pebs_kontoauszuege import buchungen as bu
from custom_components.pebs_kontoauszuege import gesamt, vertraege

KONTEXT = {"heute": "2026-12-07", "stand": beispiel.STAND, "puffer": 300, "ablage": "Drive › finanzguru export"}
# Die Kita-Abbuchung vom November fehlt → der Vertrag ist „überfällig“ (Zahlung ausgeblieben)
KITA_NOV = ("Gemeinde Musterdorf", "2026-11-10")


def _lauf(ohne=(), anp=None, bekannt=None):
    liste = [b for b in beispiel.haushalt() if (b["gegenpartei"], b["datum"]) not in ohne]
    bestand: dict = {}
    bu.zusammenfuehren(bestand, liste, beispiel.STAND)
    return gesamt.berechnen(bestand, {**KONTEXT, "anpassungen": {"vertraege": anp or {}},
                                      "bekannte_vertraege": bekannt or {}})


def _mit(erg0, name, anpassung, ohne=()):
    """Noch einmal rechnen – mit eigener Angabe für den Vertrag ``name`` aus ``erg0`` (gleiche IDs)."""
    v0 = _vertrag(erg0, name)
    erg = _lauf(ohne, {v0["id"]: anpassung}, erg0["_bekannte_vertraege"])
    v = next(v for v in erg["vertraege"] if v["id"] == v0["id"])
    return erg, v


def _vertrag(erg, name):
    return next(v for v in erg["vertraege"] if v["name"].startswith(name))


def _termine(erg, v):
    return [t["datum"] for t in erg["kalender"] if t["vertrag"] == v["id"]]


def _hinweise(erg, v, *arten):
    return [h for h in erg["hinweise"] if h.get("vertrag") == v["id"] and h["art"] in arten]


def test_ausgeblieben_in_den_naechsten_zahlungen():
    erg = _lauf(ohne=(KITA_NOV,))
    kita = _vertrag(erg, "Gemeinde Musterdorf")
    assert (kita["status"], kita["naechste"], kita["letzte"]) == ("überfällig", "2026-11-10", "2026-10-10")
    termine = [t for t in erg["termine"] if t["vertrag"] == kita["id"]]
    # vorbei und nicht gekommen = ausgeblieben; ab heute (7.12.) wieder erwartet
    assert [t["datum"] for t in termine if t["ausgeblieben"]] == ["2026-11-10"]
    assert [t["datum"] for t in termine if not t["ausgeblieben"]][0] == "2026-12-10"
    ueberfaellig = {v["id"] for v in erg["vertraege"] if v["status"] == "überfällig"}
    assert all(t["vertrag"] in ueberfaellig for t in erg["kalender"] if t["ausgeblieben"])
    assert _hinweise(erg, kita, "ausgeblieben")


def test_beendet_markiert():
    erg0 = _lauf(ohne=(KITA_NOV,))
    kita0 = _vertrag(erg0, "Gemeinde Musterdorf")
    erg, kita = _mit(erg0, "Gemeinde Musterdorf", {"beendet": kita0["letzte"]}, ohne=(KITA_NOV,))
    assert (kita["status"], kita["naechste"], kita["beendet_seit"]) == ("beendet", None, "2026-10-10")
    assert kita["beendet_eigen"] and not kita.get("beendet_aufgehoben")
    # fällt aus nächsten Zahlungen, Kalender, Prognose, Fixkosten und Hinweisen
    assert not _termine(erg, kita) and not any(t["vertrag"] == kita["id"] for t in erg["termine"])
    assert not any(e["vertrag"] == kita["id"] for e in erg["prognose"]["ereignisse"])
    assert any(e["vertrag"] == kita["id"] for e in erg0["prognose"]["ereignisse"])
    assert not _hinweise(erg, kita, "ausgeblieben", "weg")
    kz0, kz = erg0["kennzahlen"], erg["kennzahlen"]
    assert round(kz0["fixkosten_monat"] - kz["fixkosten_monat"], 2) == 180.0
    assert kz["vertraege_ueberfaellig"] == kz0["vertraege_ueberfaellig"] - 1
    assert kz["vertraege_aktiv"] == kz0["vertraege_aktiv"] - 1


def test_beendet_aber_wieder_gebucht():
    """Kommt nach der Markierung noch eine Zahlung, läuft der Vertrag weiter – mit Hinweis."""
    erg0 = _lauf()
    erg, kita = _mit(erg0, "Gemeinde Musterdorf", {"beendet": "2026-09-10"})
    assert (kita["status"], kita["naechste"], kita["beendet_aufgehoben"]) == ("aktiv", "2026-12-10", "2026-09-10")
    assert not kita.get("beendet_eigen")
    assert _termine(erg, kita)[0] == "2026-12-10"
    h = _hinweise(erg, kita, "wieder_gebucht")
    assert len(h) == 1 and h[0]["datum"] == "2026-10-10" and "10.10.2026" in h[0]["text"]
    # erneut markiert (neue letzte Zahlung) → beendet, Hinweis weg
    erg2, kita2 = _mit(erg0, "Gemeinde Musterdorf", {"beendet": kita["letzte"]})
    assert kita2["status"] == "beendet" and kita2["beendet_eigen"] and not _hinweise(erg2, kita2, "wieder_gebucht")


def test_selbst_beendet_bestaetigt():
    """Ein Vertrag, der von selbst als beendet gilt: „Beendet“ bestätigt ihn, der Hinweis „weg“ verschwindet."""
    erg0 = _lauf()
    unfall0 = _vertrag(erg0, "Beispiel Unfall")
    assert unfall0["status"] == "beendet" and _hinweise(erg0, unfall0, "weg")
    erg, unfall = _mit(erg0, "Beispiel Unfall", {"beendet": unfall0["letzte"]})
    assert unfall["status"] == "beendet" and unfall["beendet_eigen"] and unfall["beendet_seit"] == "2026-09-01"
    assert not _hinweise(erg, unfall, "weg")


def test_gekuendigt_tag_vorbei():
    """Gekündigt zum 31.10., die Zahlung am 10.11. fehlt → beendet, kein „ausgeblieben“ mehr."""
    erg0 = _lauf(ohne=(KITA_NOV,))
    erg, kita = _mit(erg0, "Gemeinde Musterdorf", {"gekuendigt": "2026-10-31"}, ohne=(KITA_NOV,))
    assert (kita["status"], kita["naechste"], kita["ende"]) == ("beendet", None, "2026-10-31")
    assert not kita.get("beendet_eigen") and not kita.get("weiter_nach_kuendigung")
    assert not _termine(erg, kita)
    assert not _hinweise(erg, kita, "ausgeblieben", "weg", "nach_kuendigung")


def test_gekuendigt_in_der_zukunft():
    """Gekündigt zum 31.01.: Zahlungen bis dahin erwartet, danach keine – in Kalender und Prognose."""
    erg0 = _lauf()
    strom0 = _vertrag(erg0, "Stadtwerke")
    assert strom0["naechste"] == "2026-12-03" and "2027-02-03" in _termine(erg0, strom0)
    erg, strom = _mit(erg0, "Stadtwerke", {"gekuendigt": "2027-01-31"})
    assert (strom["status"], strom["naechste"], strom["ende"]) == ("aktiv", "2026-12-03", "2027-01-31")
    assert _termine(erg, strom) == ["2026-12-03", "2027-01-03"]
    assert [e["datum"] for e in erg["prognose"]["ereignisse"] if e["vertrag"] == strom["id"]] == \
           ["2026-12-03", "2027-01-03"]
    # gekündigt zu einem Tag vor der nächsten Zahlung, der noch nicht erreicht ist: läuft ohne weitere Zahlung
    erg, strom = _mit(erg0, "Stadtwerke", {"gekuendigt": "2026-12-02"})
    assert (strom["status"], strom["naechste"]) == ("aktiv", None) and not _termine(erg, strom)


def test_gekuendigt_letzte_zahlung_kurz_danach():
    """Eine Zahlung bis etwa einen halben Zyklus nach dem Kündigungstag zählt noch als letzte."""
    erg0 = _lauf()
    erg, strom = _mit(erg0, "Stadtwerke", {"gekuendigt": "2026-10-31"})
    assert strom["letzte"] == "2026-11-03" and vertraege.nachfrist(strom) == 22
    assert (strom["status"], strom["naechste"]) == ("beendet", None)
    assert not strom.get("weiter_nach_kuendigung") and not _hinweise(erg, strom, "nach_kuendigung")


def test_trotz_kuendigung_weiter_abgebucht():
    erg0 = _lauf()
    erg, strom = _mit(erg0, "Stadtwerke", {"gekuendigt": "2026-06-30"})
    assert strom["weiter_nach_kuendigung"] and "ende" not in strom
    assert (strom["status"], strom["naechste"]) == ("aktiv", "2026-12-03")
    assert "2027-02-03" in _termine(erg, strom)
    h = _hinweise(erg, strom, "nach_kuendigung")
    assert len(h) == 1 and h[0]["schwere"] == "hoch" and "30.06.2026" in h[0]["text"]
