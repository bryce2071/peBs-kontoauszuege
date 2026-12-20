"""Auswertungen: Monate, Jahre, Kategorien, Händler, Wochentage, Tage, Beträge, Konten, Prognose, Steuer."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from . import wissen
from .buchungen import verlauf
from .hilfen import median, monat, monat_plus, monate_zwischen, plus_tage, r2, tag, tage, text_norm
from .kategorien import konto_typ
from .vertraege import termine

EINNAHME_KAT = re.compile(r"einnahm|einkommen|einkuenfte|gehalt|lohn|rente|kindergeld", re.I)
LIQUIDE = ("Girokonto", "Tagesgeld", "PayPal")
WOCHENTAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
STUFEN = ((0, 10), (10, 25), (25, 50), (50, 100), (100, 250), (250, 500), (500, 1000), (1000, None))


def ist_einnahme(b: dict[str, Any]) -> bool:
    return b["betrag"] > 0 and (bool(EINNAHME_KAT.search(text_norm(b.get("_haupt")))) or
                                text_norm(b.get("_haupt")).startswith("sonstige einnahmen"))


def fluss(b: dict[str, Any]) -> tuple[str, float] | None:
    """Art und Betrag für die Auswertung: einnahme, ausgabe (Erstattungen mindern), sparen; Umbuchungen zählen nicht."""
    if b.get("_umbuchung") or not b.get("_analyse"):
        return None
    if ist_einnahme(b):
        return ("einnahme", b["betrag"])
    if b.get("_sparen"):
        return ("sparen", -b["betrag"])
    return ("ausgabe", -b["betrag"])


def monate(buchungen: list[dict[str, Any]], stand: str, anzahl: int = 36) -> list[dict[str, Any]]:
    letzter = monat(stand)
    erster = monat_plus(letzter, -(anzahl - 1))
    if buchungen:
        erster = max(erster, monat(buchungen[0]["datum"]))
    je = {m: {"monat": m, "einnahmen": 0.0, "ausgaben": 0.0, "sparen": 0.0, "fix": 0.0, "bargeld": 0.0,
              "gebuehren": 0.0, "anzahl": 0} for m in monate_zwischen(erster, letzter)}
    for b in buchungen:
        e = je.get(monat(b["datum"]))
        if e is None:
            continue
        if b.get("_echt"):
            e["gebuehren"] += b.get("_gebuehr_betrag") or 0.0
            if b.get("_bargeld") and b["betrag"] < 0:
                e["bargeld"] += -b["betrag"]
        f = fluss(b)
        if not f:
            continue
        art, betrag = f
        e["anzahl"] += 1
        if art == "einnahme":
            e["einnahmen"] += betrag
        elif art == "sparen":
            e["sparen"] += betrag
        else:
            e["ausgaben"] += betrag
            if b.get("_vertrag"):
                e["fix"] += betrag
    aus = []
    for e in je.values():
        netto = e["einnahmen"] - e["ausgaben"] - e["sparen"]
        aus.append({**{k: (r2(v) if isinstance(v, float) else v) for k, v in e.items()},
                    "variabel": r2(e["ausgaben"] - e["fix"]), "netto": r2(netto),
                    "sparquote": round((e["einnahmen"] - e["ausgaben"]) / e["einnahmen"], 3) if e["einnahmen"] > 0
                    else None, "laufend": e["monat"] == letzter})
    return aus


def jahre(buchungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    je: dict[str, dict[str, Any]] = {}
    for b in buchungen:
        f = fluss(b)
        if not f:
            continue
        e = je.setdefault(b["datum"][:4], {"jahr": b["datum"][:4], "einnahmen": 0.0, "ausgaben": 0.0, "sparen": 0.0,
                                           "kategorien": {}, "anzahl": 0, "von": b["datum"], "bis": b["datum"]})
        art, betrag = f
        e["anzahl"] += 1
        e["bis"] = max(e["bis"], b["datum"])
        e["von"] = min(e["von"], b["datum"])
        key = {"einnahme": "einnahmen", "sparen": "sparen"}.get(art, "ausgaben")
        e[key] += betrag
        if art == "ausgabe":
            e["kategorien"][b["_haupt"]] = e["kategorien"].get(b["_haupt"], 0.0) + betrag
    aus = []
    for e in sorted(je.values(), key=lambda x: x["jahr"]):
        top = sorted(e["kategorien"].items(), key=lambda x: -x[1])[:6]
        aus.append({"jahr": e["jahr"], "von": e["von"], "bis": e["bis"], "anzahl": e["anzahl"],
                    "einnahmen": r2(e["einnahmen"]), "ausgaben": r2(e["ausgaben"]), "sparen": r2(e["sparen"]),
                    "netto": r2(e["einnahmen"] - e["ausgaben"] - e["sparen"]),
                    "sparquote": round((e["einnahmen"] - e["ausgaben"]) / e["einnahmen"], 3) if e["einnahmen"] > 0
                    else None, "top": [[k, r2(v)] for k, v in top]})
    return aus


def _zeitraeume(stand: str) -> dict[str, tuple[str, str]]:
    m = monat(stand)
    vm = monat_plus(m, -1)
    return {
        "monat": (f"{m}-01", stand),
        "vormonat": (f"{vm}-01", plus_tage(f"{m}-01", -1)),
        "12m": (f"{monat_plus(m, -11)}-01", stand),
        "jahr": (f"{stand[:4]}-01-01", stand),
        "vorjahr": (f"{int(stand[:4]) - 1}-01-01", f"{int(stand[:4]) - 1}-12-31"),
    }


def kategorien(buchungen: list[dict[str, Any]], stand: str) -> dict[str, Any]:
    zeitraeume = _zeitraeume(stand)
    aus: dict[str, Any] = {}
    for name, (von, bis) in zeitraeume.items():
        je: dict[str, dict[str, Any]] = {}
        ein: dict[str, float] = {}
        for b in buchungen:
            if not (von <= b["datum"] <= bis):
                continue
            f = fluss(b)
            if not f:
                continue
            art, betrag = f
            if art == "einnahme":
                ein[b["_unter"] or b["_haupt"]] = ein.get(b["_unter"] or b["_haupt"], 0.0) + betrag
                continue
            e = je.setdefault(b["_haupt"], {"name": b["_haupt"], "summe": 0.0, "anzahl": 0, "unter": {},
                                            "sparen": art == "sparen"})
            e["summe"] += betrag
            e["anzahl"] += 1
            e["unter"][b["_unter"]] = e["unter"].get(b["_unter"], 0.0) + betrag
        gesamt = sum(e["summe"] for e in je.values() if not e["sparen"] and e["summe"] > 0)
        liste = []
        for e in sorted(je.values(), key=lambda x: -x["summe"]):
            liste.append({"name": e["name"], "summe": r2(e["summe"]), "anzahl": e["anzahl"], "sparen": e["sparen"],
                          "anteil": round(e["summe"] / gesamt, 3) if gesamt > 0 and not e["sparen"] else None,
                          "unter": sorted(([k, r2(v)] for k, v in e["unter"].items()), key=lambda x: -x[1])[:12]})
        aus[name] = {"von": von, "bis": bis, "summe": r2(gesamt), "kategorien": liste,
                     "einnahmen": sorted(([k, r2(v)] for k, v in ein.items()), key=lambda x: -x[1])}
    # Verlauf der wichtigsten Kategorien über 13 Monate und Vergleich mit dem Schnitt
    m = monat(stand)
    reihe_monate = [monat_plus(m, -i) for i in range(12, -1, -1)]
    top = [k["name"] for k in aus["12m"]["kategorien"] if not k["sparen"]][:8]
    verlauf_kat: dict[str, list[float]] = {k: [0.0] * len(reihe_monate) for k in top}
    index = {mo: i for i, mo in enumerate(reihe_monate)}
    for b in buchungen:
        i = index.get(monat(b["datum"]))
        if i is None or b.get("_haupt") not in verlauf_kat:
            continue
        f = fluss(b)
        if f and f[0] == "ausgabe":
            verlauf_kat[b["_haupt"]][i] += f[1]
    aus["verlauf"] = {"monate": reihe_monate, "reihen": [{"name": k, "werte": [r2(x) for x in v]}
                                                          for k, v in verlauf_kat.items()]}
    trend = []
    for k, werte in verlauf_kat.items():
        voll = werte[:-1]
        schnitt = sum(voll[-12:]) / 12 if voll else 0
        letzter_voll = voll[-1] if voll else 0
        trend.append({"name": k, "schnitt": r2(schnitt), "letzter_monat": r2(letzter_voll), "laufend": r2(werte[-1]),
                      "abweichung": round(letzter_voll / schnitt - 1, 3) if schnitt > 0 else None})
    aus["trend"] = trend
    return aus


def haendler(buchungen: list[dict[str, Any]], stand: str, anzahl: int = 25) -> list[dict[str, Any]]:
    von = plus_tage(stand, -365)
    je: dict[str, dict[str, Any]] = {}
    for b in buchungen:
        if b["datum"] < von:
            continue
        f = fluss(b)
        if not f or f[0] != "ausgabe" or f[1] <= 0:
            continue
        schluessel = b.get("_haendler") or b.get("_name")
        e = je.setdefault(schluessel, {"name": b.get("_name"), "summe": 0.0, "anzahl": 0, "letzte": b["datum"],
                                       "kategorie": b["_haupt"], "fix": bool(b.get("_vertrag"))})
        e["summe"] += f[1]
        e["anzahl"] += 1
        e["letzte"] = max(e["letzte"], b["datum"])
    liste = sorted(je.values(), key=lambda x: -x["summe"])[:anzahl]
    return [{**e, "summe": r2(e["summe"]), "schnitt": r2(e["summe"] / e["anzahl"])} for e in liste]


def muster(buchungen: list[dict[str, Any]], stand: str) -> dict[str, Any]:
    """Wochentage, Tage (für die Kalender-Ansicht) und Betragsstufen der Ausgaben der letzten 12 Monate."""
    von = plus_tage(stand, -364)
    wt = [0.0] * 7
    wt_anzahl = [0] * 7
    tage_summe: dict[str, float] = {}
    stufen = [{"von": a, "bis": b, "anzahl": 0, "summe": 0.0} for a, b in STUFEN]
    for b in buchungen:
        if b["datum"] < von:
            continue
        f = fluss(b)
        if not f or f[0] != "ausgabe" or f[1] <= 0:
            continue
        w = tag(b["datum"]).weekday()
        wt[w] += f[1]
        wt_anzahl[w] += 1
        if not b.get("_vertrag"):
            tage_summe[b["datum"]] = tage_summe.get(b["datum"], 0.0) + f[1]
        for s in stufen:
            if f[1] >= s["von"] and (s["bis"] is None or f[1] < s["bis"]):
                s["anzahl"] += 1
                s["summe"] += f[1]
                break
    return {"wochentage": [{"tag": WOCHENTAGE[i], "summe": r2(wt[i]), "je_woche": r2(wt[i] / 52),
                            "anzahl": wt_anzahl[i]} for i in range(7)],
            "tage": sorted([k, r2(v)] for k, v in tage_summe.items()),
            "stufen": [{**s, "summe": r2(s["summe"])} for s in stufen], "von": von}


def konten(buchungen: list[dict[str, Any]], salden: dict[str, dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    je: dict[str, dict[str, Any]] = {}
    for b in buchungen:
        if b.get("split") in ("Teilbuchung", "Restbetrag"):
            continue
        e = je.setdefault(b["konto"], {"name": b["konto"], "anzahl": 0, "von": b["datum"], "bis": b["datum"],
                                       "ein_30": 0.0, "aus_30": 0.0})
        e["anzahl"] += 1
        e["von"] = min(e["von"], b["datum"])
        e["bis"] = max(e["bis"], b["datum"])
        if tage(b["datum"], stand) < 30:
            if b["betrag"] > 0:
                e["ein_30"] += b["betrag"]
            else:
                e["aus_30"] -= b["betrag"]
    aus = []
    von_24 = plus_tage(stand, -730)
    von_12 = plus_tage(stand, -365)
    for name, e in je.items():
        s = salden.get(name) or {}
        tage_staende = s.get("tage") or {}
        letzter = s.get("letzter")
        eintrag: dict[str, Any] = {"name": name, "typ": konto_typ(name), "anzahl": e["anzahl"], "von": e["von"],
                                   "bis": e["bis"], "ein_30": r2(e["ein_30"]), "aus_30": r2(e["aus_30"]),
                                   "kontostand": letzter[1] if letzter else None,
                                   "stand_datum": letzter[0] if letzter else None,
                                   "luecken": len(s.get("luecken") or [])}
        if tage_staende:
            reihe = verlauf(tage_staende, von_24, stand, schritt=7)
            jahr = verlauf(tage_staende, von_12, stand)
            werte = [w for _, w in jahr]
            eintrag.update({
                "verlauf": reihe,
                "min_12m": min(werte) if werte else None, "max_12m": max(werte) if werte else None,
                "min_datum": min(jahr, key=lambda x: x[1])[0] if jahr else None,
                "negativ_tage": sum(1 for w in werte if w < 0),
                "vor_30": next((w for t, w in reversed(jahr) if tage(t, stand) >= 30), None),
            })
            if eintrag["vor_30"] is not None and eintrag["kontostand"] is not None:
                eintrag["veraenderung_30"] = r2(eintrag["kontostand"] - eintrag["vor_30"])
        aus.append(eintrag)
    return sorted(aus, key=lambda k: (k["kontostand"] is None, -(k["anzahl"])))


def gesamtsaldo(salden: dict[str, dict[str, Any]], stand: str, konten_liste: list[dict[str, Any]]
                ) -> dict[str, Any]:
    """Summe der Kontostände je Woche (nur Konten mit Kontostand im Export)."""
    von = plus_tage(stand, -730)
    reihen = {name: dict(verlauf(s["tage"], von, stand)) for name, s in salden.items() if s.get("tage")}
    if not reihen:
        return {"verlauf": [], "konten": []}
    d = min(min(r) for r in reihen.values() if r) if any(reihen.values()) else stand
    aus = []
    n = tage(von, d)
    letzte: dict[str, float] = {}
    while d <= stand:
        for name, r in reihen.items():
            if d in r:
                letzte[name] = r[d]
        if n % 7 == 0 or d == stand:
            aus.append([d, r2(sum(letzte.values()))])
        d = plus_tage(d, 1)
        n += 1
    typen = {k["name"]: k["typ"] for k in konten_liste}
    liquide = sum(s["letzter"][1] for name, s in salden.items() if s.get("letzter") and typen.get(name) in LIQUIDE)
    return {"verlauf": aus, "konten": sorted(reihen), "liquide": r2(liquide),
            "summe": r2(sum(s["letzter"][1] for s in salden.values() if s.get("letzter")))}


def prognose(salden: dict[str, dict[str, Any]], konten_liste: list[dict[str, Any]], vertraege: list[dict[str, Any]],
             buchungen: list[dict[str, Any]], stand: str, tage_voraus: int = 90) -> dict[str, Any] | None:
    """Kontostand der Girokonten für die nächsten Wochen: wiederkehrende Buchungen plus übliche sonstige Ausgaben."""
    giro = {k["name"] for k in konten_liste if k["typ"] == "Girokonto" and k.get("kontostand") is not None}
    if not giro:
        return None
    start = sum(salden[k]["letzter"][1] for k in giro if salden.get(k, {}).get("letzter"))
    bis = plus_tage(stand, tage_voraus)
    ereignisse: list[dict[str, Any]] = []
    for v in vertraege:
        # ab 1.28.0: Verträge im PayPal-Konto dort, wovon PayPal abbucht (vorher kamen sie über die Gegenbuchungen)
        konto = v.get("konto") if v.get("konto") in giro else v.get("abbuchung_konto")
        if v["status"] == "beendet" or v.get("ignoriert") or konto not in giro or not v.get("naechste"):
            continue
        vorzeichen = 1 if v["richtung"] == "einnahme" else -1
        # gekündigt: nach dem Kündigungstag keine Zahlung mehr
        for d in termine(v["naechste"], v["zyklus"], v.get("tag"), min(bis, v.get("ende") or bis)):
            if d > stand:
                ereignisse.append({"datum": d, "name": v["name"], "betrag": r2(vorzeichen * v["betrag"]),
                                   "vertrag": v["id"]})
    # übliche sonstige Ausgaben je Tag (letzte 6 Monate, ohne Verträge und Umbuchungen)
    von = plus_tage(stand, -182)
    sonst = sum(-b["betrag"] for b in buchungen
                if b["datum"] >= von and b["konto"] in giro and b["betrag"] < 0 and not b.get("_vertrag")
                and not b.get("_umbuchung") and b.get("split") not in ("Teilbuchung", "Restbetrag"))
    sonst_ein = sum(b["betrag"] for b in buchungen
                    if b["datum"] >= von and b["konto"] in giro and b["betrag"] > 0 and not b.get("_vertrag")
                    and not b.get("_umbuchung") and b.get("split") not in ("Teilbuchung", "Restbetrag"))
    je_tag = max(0.0, (sonst - sonst_ein) / 182)
    ereignisse.sort(key=lambda e: e["datum"])
    punkte = [[stand, r2(start)]]
    saldo = start
    tief = {"datum": stand, "saldo": r2(start)}
    d = stand
    i = 0
    while d < bis:
        d = plus_tage(d, 1)
        saldo -= je_tag
        while i < len(ereignisse) and ereignisse[i]["datum"] <= d:
            saldo += ereignisse[i]["betrag"]
            i += 1
        punkte.append([d, r2(saldo)])
        if saldo < tief["saldo"]:
            tief = {"datum": d, "saldo": r2(saldo)}
    return {"start": r2(start), "ende": r2(saldo), "tiefpunkt": tief, "je_tag_sonstiges": r2(je_tag),
            "verlauf": punkte, "ereignisse": ereignisse[:80], "konten": sorted(giro), "bis": bis}


def monatsverlauf(buchungen: list[dict[str, Any]], stand: str) -> dict[str, Any]:
    """Ausgaben im laufenden Monat Tag für Tag, verglichen mit dem Schnitt der letzten sechs Monate."""
    m = monat(stand)
    vorige = [monat_plus(m, -i) for i in range(1, 7)]
    je: dict[str, list[float]] = {mo: [0.0] * 31 for mo in [m, *vorige]}
    for b in buchungen:
        mo = monat(b["datum"])
        if mo not in je:
            continue
        f = fluss(b)
        if f and f[0] == "ausgabe":
            je[mo][int(b["datum"][8:10]) - 1] += f[1]

    def kumuliert(werte: list[float]) -> list[float]:
        aus, s = [], 0.0
        for w in werte:
            s += w
            aus.append(r2(s))
        return aus

    vorhanden = [mo for mo in vorige if any(je[mo])]
    schnitt = [r2(sum(kumuliert(je[mo])[i] for mo in vorhanden) / len(vorhanden)) if vorhanden else None
               for i in range(31)]
    heute = int(stand[8:10])
    return {"monat": m, "aktuell": kumuliert(je[m])[:heute], "schnitt": schnitt, "tag": heute,
            "monate_im_schnitt": len(vorhanden)}


def steuer(buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    """Steuerlich interessante Zahlungen je Jahr (die letzten drei Jahre). Nur Hinweise – das Finanzamt entscheidet."""
    jahr = int(stand[:4])
    aus = []
    for j in (jahr, jahr - 1, jahr - 2):
        je: dict[str, dict[str, Any]] = {}
        for b in buchungen:
            if b["datum"][:4] != str(j) or b["betrag"] >= 0:
                continue
            if b.get("_gebuehr_betrag") and b.get("_echt"):
                art, betrag = "kontofuehrung", b["_gebuehr_betrag"]
            elif b.get("_umbuchung") or not b.get("_analyse"):
                continue
            else:
                art, betrag = b.get("_steuer"), -b["betrag"]
                if not art and text_norm(b.get("_haupt")).startswith("versicherung"):
                    art = "versicherung"
            if not art:
                continue
            e = je.setdefault(art, {"art": art, "summe": 0.0, "anzahl": 0, "posten": []})
            e["summe"] += betrag
            e["anzahl"] += 1
            if len(e["posten"]) < 25:
                e["posten"].append({"id": b["uid"], "datum": b["datum"], "name": b.get("_name_eigen") or b.get("_name"),
                                    "betrag": r2(betrag), "zweck": (b.get("zweck") or "")[:90]})
        arten = []
        for e in je.values():
            e["summe"] = r2(e["summe"])
            info: dict[str, Any] = {}
            if e["art"] == "handwerker":
                info = {"max_ermaessigung": r2(min(e["summe"] * wissen.HANDWERKER_SATZ, wissen.HANDWERKER_MAX)),
                        "text": "20 % der Arbeits-, Fahrt- und Maschinenkosten, höchstens 1.200 € Steuerermäßigung. "
                                "Der Betrag enthält auch Material – den Anteil zeigt die Rechnung.", "q": "35a"}
            elif e["art"] == "haushaltsnah":
                info = {"max_ermaessigung": r2(min(e["summe"] * wissen.HAUSHALTSNAH_SATZ, wissen.HAUSHALTSNAH_MAX)),
                        "text": "20 % der Arbeitskosten, höchstens 4.000 € Steuerermäßigung.", "q": "35a"}
            elif e["art"] == "kinderbetreuung":
                info = {"sonderausgaben": r2(e["summe"] * wissen.KINDERBETREUUNG_SATZ),
                        "text": "80 % als Sonderausgaben, höchstens 4.800 € je Kind und Jahr (bis 14 Jahre).",
                        "q": "kinderbetreuung"}
            elif e["art"] == "spende":
                klein = [p for p in e["posten"] if p["betrag"] <= wissen.SPENDE_VEREINFACHT]
                info = {"bis_300": len(klein), "ueber_300": len(e["posten"]) - len(klein),
                        "text": "Bis 300 € je Spende genügt der Kontoauszug, darüber die Zuwendungsbestätigung.",
                        "q": "spende"}
            elif e["art"] == "krankheit":
                info = {"text": "Außergewöhnliche Belastung – zählt erst über der zumutbaren Belastung; "
                                "Erstattungen der Kasse abziehen."}
            elif e["art"] == "kirchensteuer":
                info = {"text": "Gezahlte Kirchensteuer (z. B. auf Kapitalerträge) als Sonderausgabe."}
            elif e["art"] == "versicherung":
                info = {"text": "Vorsorgeaufwendungen (Kranken-, Pflege-, Haftpflicht-, Unfallversicherung …) "
                                "– welche zählen, hängt von der Versicherung ab."}
            elif e["art"] == "kontofuehrung":
                info = {"text": "Bankentgelte – bei Arbeitnehmern teils als Werbungskosten absetzbar."}
            arten.append({**e, **info})
        reihenfolge = ("handwerker", "haushaltsnah", "kinderbetreuung", "spende", "krankheit", "kirchensteuer",
                       "versicherung", "kontofuehrung")
        arten.sort(key=lambda e: reihenfolge.index(e["art"]) if e["art"] in reihenfolge else 99)
        if arten:
            aus.append({"jahr": str(j), "arten": arten, "laufend": j == jahr})
    return aus


def erstattungen(buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    """Gutschriften von Händlern und Firmen mit dem passenden Kauf davor (gleicher Händler, gleicher Betrag)."""
    von = plus_tage(stand, -365)
    kaeufe: dict[str, list[dict[str, Any]]] = {}
    for b in buchungen:
        if b["betrag"] < 0 and b.get("_haendler") and not b.get("_umbuchung"):
            kaeufe.setdefault(b["_haendler"], []).append(b)
    aus = []
    benutzt: set[str] = set()
    for b in buchungen:
        if b["datum"] < von or b["betrag"] <= 0 or b.get("_umbuchung") or b.get("_ruecklastschrift"):
            continue
        if ist_einnahme(b) and not re.search(
                r"erstatt|gutschrift|retour|refund|storno", text_norm(f"{b.get('_unter')} {b.get('zweck')}")):
            continue
        if not b.get("_haendler") or b["_haendler"] not in kaeufe:
            continue
        kandidaten = [k for k in kaeufe[b["_haendler"]] if k["uid"] not in benutzt and k["datum"] <= b["datum"]
                      and tage(k["datum"], b["datum"]) <= 180]
        passend = next((k for k in reversed(kandidaten) if abs(-k["betrag"] - b["betrag"]) < 0.01), None)
        if passend:
            benutzt.add(passend["uid"])
        aus.append({"id": b["uid"], "datum": b["datum"], "name": b.get("_name_eigen") or b.get("_name"),
                    "betrag": r2(b["betrag"]),
                    "kauf": {"id": passend["uid"], "datum": passend["datum"], "betrag": r2(-passend["betrag"]),
                             "tage": tage(passend["datum"], b["datum"])} if passend else None,
                    "konto": b["konto"]})
    return sorted(aus, key=lambda e: e["datum"], reverse=True)[:100]


def kalender_termine(vertraege: list[dict[str, Any]], stand: str, heute: str, tage_voraus: int = 400
                     ) -> list[dict[str, Any]]:
    """Erwartete Buchungen der laufenden Verträge (für den Kalender). ``ausgeblieben``: Der Tag ist vorbei und die
    Zahlung fehlt (Vertrag „überfällig“) – die Karte bietet dort „Beendet“ an. ``nicht_gebucht`` (ab 1.28.0): Der Tag
    liegt vor dem Export, die Zahlung steht aber noch nicht darin – der Vertrag ist noch in der Toleranz seines Zyklus
    (bei jährlichen über einen Monat), also nicht ausgeblieben, aber auch keine kommende Zahlung. ``ueber``: Konto, von
    dem PayPal abbucht (Verträge im PayPal-Konto)."""
    ab = max(stand, heute)
    bis = plus_tage(ab, tage_voraus)
    aus = []
    for v in vertraege:
        if v["status"] == "beendet" or v.get("ignoriert") or not v.get("naechste"):
            continue
        fehlt = v["status"] == "überfällig"
        for d in termine(v["naechste"], v["zyklus"], v.get("tag"), min(bis, v.get("ende") or bis)):
            aus.append({"datum": d, "vertrag": v["id"], "name": v["name"], "richtung": v["richtung"],
                        "betrag": v["betrag"], "variabel": v["variabel"], "zyklus": v["zyklus"], "konto": v["konto"],
                        "ueber": v.get("abbuchung_konto"), "ausgeblieben": fehlt and d < ab,
                        "nicht_gebucht": not fehlt and d < stand})
    return sorted(aus, key=lambda e: (e["datum"], e["name"]))


def wochen_seit(iso: str, bis: str) -> int:
    return max(0, (dt.date.fromisoformat(bis) - dt.date.fromisoformat(iso)).days // 7)


def schnitt_monate(liste: list[dict[str, Any]], feld: str, anzahl: int = 12) -> float | None:
    voll = [m[feld] for m in liste if not m.get("laufend")][-anzahl:]
    return r2(sum(voll) / len(voll)) if voll else None


def median_monate(liste: list[dict[str, Any]], feld: str, anzahl: int = 12) -> float | None:
    voll = [m[feld] for m in liste if not m.get("laufend")][-anzahl:]
    return r2(median(voll)) if voll else None
