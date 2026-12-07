"""Erfundener Haushalt für die Tests (Musterstadt, Musterdorf): zwei Jahre Buchungen in der Form, die
finanzguru.lesen liefert. Keine echten Daten."""

from __future__ import annotations

import datetime as dt
import random

STAND = "2026-12-01"
GIRO = "Musterbank Giro"
TAGESGELD = "Musterbank Tagesgeld"
PAYPAL = "PayPal Erika"


def _b(datum, betrag, gegen, zweck="", haupt="", unter="", konto=GIRO, umsatzart="Lastschrift", mandat="", gl="",
       umbuchung=False, vertrag=False, turnus="", vid="", bid=None, split=""):
    return {"datum": datum, "betrag": round(betrag, 2), "konto": konto, "kontostand": None, "gegenpartei": gegen,
            "zweck": zweck, "glaeubiger": gl, "haupt": haupt, "unter": unter, "vertrag": vertrag, "turnus": turnus,
            "vertrag_id": vid, "umbuchung": umbuchung, "umsatzart": umsatzart, "split": split, "id": bid or "",
            "original_id": "", "mandat": mandat, "eref": "", "waehrung": "EUR", "ausgeschlossen": False,
            "analyse_betrag": None, "analyse_art": "", "tags": "", "notiz": "", "gegen_kennung": "",
            "konto_kennung": ""}


def _monate(von: str, bis: str):
    d = dt.date.fromisoformat(von)
    ende = dt.date.fromisoformat(bis)
    while d <= ende:
        yield d
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _tag(jahr, monat, tag):
    letzter = (dt.date(jahr + (monat == 12), monat % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(jahr, monat, min(tag, letzter)).isoformat()


def haushalt(mit_luecke: bool = True) -> list[dict]:
    r = random.Random(7)
    aus: list[dict] = []
    for m in _monate("2025-01-01", "2026-11-01"):
        j, mo = m.year, m.month
        gehalt = 3200.0 if (j, mo) < (2026, 4) else 3350.0
        aus.append(_b(_tag(j, mo, 28), gehalt, "Muster GmbH", "Gehalt", "Einnahmen", "Gehalt", umsatzart="Gutschrift"))
        aus.append(_b(_tag(j, mo, 5), 255.0, "Familienkasse Musterstadt", "Kindergeld", "Einnahmen", "Kindergeld",
                      umsatzart="Gutschrift"))
        aus.append(_b(_tag(j, mo, 1), -900.0, "Musterbausparkasse AG", "Darlehen 0000", "Wohnen", "Kredit",
                      mandat="MD-DARLEHEN", gl="DE00ZZZ00000000001"))
        strom = -120.0 if (j, mo) < (2026, 3) else -150.0
        aus.append(_b(_tag(j, mo, 3), strom, "Stadtwerke Musterstadt", "Abschlag Strom", "Wohnen", "Strom",
                      mandat="MD-STROM", gl="DE00ZZZ00000000002"))
        netflix = -13.99 if (j, mo) < (2026, 6) else -17.99
        aus.append(_b(_tag(j, mo, 12), netflix, "NETFLIX.COM", "Kartenzahlung", "Freizeit", "Streaming",
                      umsatzart="Kartenzahlung"))
        aus.append(_b(_tag(j, mo, 9), -10.99, "Spotify AB", "Spotify Premium", "Freizeit", "Streaming",
                      konto=PAYPAL, umsatzart="Zahlung"))
        aus.append(_b(_tag(j, mo, 9), -10.99, "PayPal Europe", "PayPal Abbuchung", "", "", umbuchung=True))
        aus.append(_b(_tag(j, mo, 15), -round(r.uniform(19.99, 34.99), 2), "Mustermobil GmbH", "Mobilfunk Rechnung",
                      "Wohnen", "Mobilfunk", mandat="MD-MOBIL", gl="DE00ZZZ00000000003"))
        aus.append(_b(_tag(j, mo, 21), -100.0, "Coinbase Germany GmbH", "Sparplan Bitcoin", "Sparen", "Krypto"))
        aus.append(_b(_tag(j, mo, 2), -200.0, "Erika Mustermann", "Umbuchung Tagesgeld", "", "", umbuchung=True,
                      umsatzart="Dauerauftrag"))
        aus.append(_b(_tag(j, mo, 2), 200.0, "Erika Mustermann", "Umbuchung Tagesgeld", "", "", konto=TAGESGELD,
                      umbuchung=True, umsatzart="Gutschrift"))
        aus.append(_b(_tag(j, mo, 10), -180.0, "Gemeinde Musterdorf", "Elternbeitrag Kita", "Kinder", "Kita",
                      mandat="MD-KITA", gl="DE00ZZZ00000000004"))
        aus.append(_b(_tag(j, mo, 30), -4.95, "", "Entgelt Kontoführung", "", "", umsatzart="Entgelt"))
        if (j, mo) <= (2026, 9):
            aus.append(_b(_tag(j, mo, 1), -25.0, "Beispiel Unfallversicherung AG", "Beitrag Unfall", "Versicherungen",
                          "Unfallversicherung", mandat="MD-UNFALL", gl="DE00ZZZ00000000005"))
        if mo in (2, 5, 8, 11):
            aus.append(_b(_tag(j, mo, 15), -75.0, "Gemeindewerke Musterdorf", "Wasser Abschlag", "Wohnen", "Wasser",
                          mandat="MD-WASSER", gl="DE00ZZZ00000000006"))
        if mo == 1:
            aus.append(_b(_tag(j, mo, 15), -89.0, "Musterversicherung AG", "Privathaftpflicht", "Versicherungen",
                          "Haftpflichtversicherung", mandat="MD-HAFT", gl="DE00ZZZ00000000007"))
        if mo == 4:
            aus.append(_b(_tag(j, mo, 20), -60.0, "Andere Haftpflicht AG", "Haftpflicht Jahresbeitrag",
                          "Versicherungen", "Haftpflichtversicherung", mandat="MD-HAFT2", gl="DE00ZZZ00000000008"))
        # Alltag
        for w in range(4):
            aus.append(_b(_tag(j, mo, 3 + 7 * w), -round(r.uniform(35, 120), 2), "REWE Markt", "Kartenzahlung",
                          "Lebensmittel", "Supermarkt", umsatzart="Kartenzahlung"))
        aus.append(_b(_tag(j, mo, 17), -round(r.uniform(50, 80), 2), "ARAL Station", "Kartenzahlung", "Mobilität",
                      "Tanken", umsatzart="Kartenzahlung"))
        if mo % 2 == 0:
            aus.append(_b(_tag(j, mo, 24), -round(r.uniform(15, 90), 2), "Amazon EU S.a.r.l.", f"Bestellung {mo}",
                          "Shopping", "Online", umsatzart="Lastschrift"))
    # Einmaliges
    aus.append(_b("2026-05-12", -1250.0, "Sanitär Muster GmbH", "Rechnung Heizungsreparatur", "Wohnen", "Handwerker",
                  umsatzart="Überweisung"))
    aus.append(_b("2025-12-10", -50.0, "Musterhilfe e.V.", "Spende Weihnachten", "Spenden", "Spenden",
                  umsatzart="Überweisung"))
    aus.append(_b("2026-10-10", -49.90, "Musterverlag GmbH", "Jahresabo Zeitschrift", "Freizeit", "Zeitschrift"))
    aus.append(_b("2026-10-11", -49.90, "Musterverlag GmbH", "Jahresabo Zeitschrift", "Freizeit", "Zeitschrift"))
    aus.append(_b("2026-11-18", 75.0, "Gemeindewerke Musterdorf", "Rücklastschrift Wasser", "Wohnen", "Wasser",
                  umsatzart="Rücklastschrift"))
    aus.append(_b("2026-10-24", -64.5, "Amazon EU S.a.r.l.", "Bestellung Kopfhörer", "Shopping", "Online"))
    aus.append(_b("2026-11-05", 64.5, "Amazon EU S.a.r.l.", "Erstattung Retoure", "Shopping", "Online",
                  umsatzart="Gutschrift"))
    # Finanzguru kennt einen Jahresvertrag, der nur einmal im Zeitraum vorkommt
    aus.append(_b("2026-03-01", -480.0, "Muster Kfz-Versicherung", "Kfz-Versicherung MU-XX 1", "Versicherungen",
                  "Kfz-Versicherung", vertrag=True, turnus="jährlich", vid="FG-KFZ-1"))
    aus.sort(key=lambda b: (b["datum"], b["konto"], b["betrag"]))
    # Kontostände für Giro und Tagesgeld (fortlaufend), PayPal ohne Kontostand
    staende = {GIRO: 2500.0, TAGESGELD: 5000.0}
    for i, b in enumerate(aus):
        b["id"] = f"T{i:05d}"
        if b["konto"] in staende:
            staende[b["konto"]] = round(staende[b["konto"]] + b["betrag"], 2)
            b["kontostand"] = staende[b["konto"]]
    if mit_luecke:
        # eine Buchung fehlt im Export (Kontostand läuft weiter) → Lücke
        weg = next(b for b in aus if b["datum"] == "2026-07-17" and b["konto"] == GIRO)
        aus.remove(weg)
    return aus
