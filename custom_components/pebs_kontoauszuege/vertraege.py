"""Wiederkehrende Buchungen finden und als Verträge anlegen: Zyklus, Betrag, Jahressumme, nächste Buchung, Status,
Preisänderungen.

Gruppiert wird nach SEPA-Mandat (Gläubiger-ID + Mandatsreferenz), sonst nach Gegenpartei (bei PayPal der Händler).
In jeder Gruppe werden Beträge zusammengefasst, die nah beieinanderliegen (Preisänderungen bis 12 % je Schritt);
größere Sprünge werden als Nachfolger erkannt, wenn der alte Betrag endet, wo der neue beginnt. Gruppen mit
schwankenden Beträgen (z. B. Telefonrechnung) zählen als „variabel“, wenn der Abstand regelmäßig ist.
Finanzguru-Verträge, die die eigene Erkennung nicht findet, werden ergänzt.
"""

from __future__ import annotations

from typing import Any

from .finanzguru import TURNUS
from .hilfen import kurz_id, median, plus_monate, plus_tage, r2, tag, tage, zweck_norm

# Name, Tage, Toleranz (Tage), je Jahr, Mindestanzahl, Monate (für Kalenderrechnung)
ZYKLEN: tuple[tuple[str, float, int, int, int, int], ...] = (
    ("wöchentlich", 7.0, 2, 52, 5, 0),
    ("14-täglich", 14.0, 3, 26, 4, 0),
    ("monatlich", 30.44, 6, 12, 3, 1),
    ("zweimonatlich", 60.9, 9, 6, 3, 2),
    ("vierteljährlich", 91.3, 12, 4, 3, 3),
    ("halbjährlich", 182.6, 20, 2, 2, 6),
    ("jährlich", 365.25, 30, 1, 2, 12),
)
_ZYKLUS = {z[0]: z for z in ZYKLEN}
# Kategorien, in denen regelmäßige Käufe eine Gewohnheit sind, kein Vertrag (außer mit festem Betrag)
GEWOHNHEIT = ("lebensmittel", "supermarkt", "tanken", "essen", "restaurant", "drogerie", "shopping", "bargeld",
              "laden", "lifestyle", "kleidung", "bekleidung", "baumarkt", "haushalt", "baecker", "imbiss", "kiosk")
KLEINSTBETRAG = 0.5


def zyklus_erkennen(daten: list[str]) -> dict[str, Any] | None:
    """Regelmäßigen Abstand finden; ein ausgelassener Termin dazwischen ist erlaubt."""
    if len(daten) < 2:
        return None
    abst = [tage(a, b) for a, b in zip(daten, daten[1:], strict=False)]
    if min(abst) < 3:
        return None
    med = median(abst) or 0
    for name, t, tol, je, mind, _monate in ZYKLEN:
        if len(daten) < mind or abs(med - t) > tol * 1.6:
            continue
        passend = sum(1 for x in abst if abs(x - t) <= tol or (len(abst) >= 3 and abs(x - 2 * t) <= tol * 1.5))
        anteil = passend / len(abst)
        if anteil >= (0.75 if len(abst) < 6 else 0.66):
            return {"name": name, "tage": t, "toleranz": tol, "je_jahr": je, "anteil": round(anteil, 2)}
    return None


def naechster_termin(letzte: str, zyklus: str, tag_im_monat: int | None) -> str:
    name, t, _tol, _je, _mind, monate = _ZYKLUS[zyklus]
    if monate:
        return plus_monate(letzte, monate, tag_im_monat)
    return plus_tage(letzte, int(round(t)))


def termine(start: str, zyklus: str, tag_im_monat: int | None, bis: str) -> list[str]:
    aus, d = [], start
    while d <= bis and len(aus) < 400:
        aus.append(d)
        d = naechster_termin(d, zyklus, tag_im_monat)
    return aus


def _cluster(liste: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Beträge, die nah am letzten Betrag eines Clusters liegen, zusammenfassen (erlaubt schrittweise Änderungen)."""
    cluster: list[dict[str, Any]] = []
    for b in liste:
        betrag = abs(b["betrag"])
        best = None
        for c in cluster:
            ref = c["ref"]
            if abs(betrag - ref) <= max(0.10, ref * 0.12) and (
                    best is None or abs(betrag - ref) < abs(betrag - best["ref"])):
                best = c
        if best:
            best["b"].append(b)
            best["ref"] = betrag
        else:
            cluster.append({"b": [b], "ref": betrag})
    return [c["b"] for c in cluster]


def _ketten(liste: list[dict[str, Any]], abstand: int) -> list[list[dict[str, Any]]]:
    """Parallele Reihen trennen (z. B. zwei gleiche Daueraufträge an denselben Empfänger)."""
    ketten: list[list[dict[str, Any]]] = []
    for b in liste:
        ziel = next((k for k in ketten if tage(k[-1]["datum"], b["datum"]) >= abstand), None)
        if ziel is None:
            ketten.append([b])
        else:
            ziel.append(b)
    return ketten


def _teilreihen(liste: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Mehrere Buchungen je Zeitraum: erst nach Verwendungszweck trennen, sonst in parallele Ketten."""
    if len(liste) < 4:
        return [liste]
    if zyklus_erkennen([b["datum"] for b in liste]):
        return [liste]
    nach_zweck: dict[str, list[dict[str, Any]]] = {}
    for b in liste:
        nach_zweck.setdefault(zweck_norm(b.get("zweck"), 3), []).append(b)
    if len(nach_zweck) > 1 and all(len(v) >= 3 for v in nach_zweck.values()):
        return list(nach_zweck.values())
    for abstand in (20, 75):
        ketten = _ketten(liste, abstand)
        if 1 < len(ketten) <= 4 and all(zyklus_erkennen([b["datum"] for b in k]) for k in ketten):
            return ketten
    return [liste]


def _ohne_zusatz(reihe: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Einzelne Buchungen kurz nach der vorigen (doppelte Abbuchung, Nachbuchung) für die Zykluserkennung abtrennen."""
    if len(reihe) < 4:
        return reihe, []
    abst = [tage(a["datum"], b["datum"]) for a, b in zip(reihe, reihe[1:], strict=False)]
    grenze = max(5.0, (median(abst) or 0) * 0.35)
    kern, zusatz = [reihe[0]], []
    for b in reihe[1:]:
        (zusatz if tage(kern[-1]["datum"], b["datum"]) < grenze else kern).append(b)
    if not zusatz or len(zusatz) > max(1, len(reihe) * 0.15) or len(kern) < 3:
        return reihe, []
    return kern, zusatz


def _glaubwuerdig(reihe: list[dict[str, Any]], z: dict[str, Any]) -> bool:
    """Regelmäßigkeit allein reicht nicht: gleiche Beträge beim selben Händler gibt es auch zufällig.

    Mit SEPA-Mandat oder Finanzguru-Vertrag genügt der Zyklus. Sonst: wöchentlich nur als Dauerauftrag, Gewohnheits-
    käufe (Supermarkt, Tanken …) nur monatlich mit festem Betrag, halbjährlich/jährlich mindestens dreimal mit fast
    gleichem Betrag, Kartenzahlungen mindestens viermal.
    """
    if any(b.get("mandat") for b in reihe) or any(b.get("vertrag") for b in reihe):
        return True
    arten = " ".join(str(b.get("umsatzart") or "").lower() for b in reihe[-4:])
    dauerauftrag = "dauerauftrag" in arten or "überweisung" in arten or "ueberweisung" in arten or "gutschrift" in arten
    betraege = [abs(b["betrag"]) for b in reihe]
    fest = (max(betraege[-6:]) - min(betraege[-6:])) <= max(0.02, max(betraege[-6:]) * 0.02)
    kat = f"{reihe[-1].get('_haupt')} {reihe[-1].get('_unter')}".lower()
    if z["name"] in ("wöchentlich", "14-täglich"):
        return dauerauftrag and fest
    if any(g in kat for g in GEWOHNHEIT):
        return z["name"] == "monatlich" and len(reihe) >= 6 and fest
    if z["name"] in ("halbjährlich", "jährlich"):
        return len(reihe) >= 3 and (max(betraege[-3:]) - min(betraege[-3:])) <= max(betraege[-3:]) * 0.05
    return dauerauftrag or len(reihe) >= 4


def _name(liste: list[dict[str, Any]]) -> str:
    name = _haeufigste([b.get("_name") for b in liste]) or "Unbekannt"
    if name.lower().split(" ")[0] in ("gutschrift", "abbuchung", "lastschrift", "überweisung", "zahlung", "unbekannt"):
        zweck = _haeufigste([zweck_norm(b.get("zweck"), 4) for b in liste])
        if zweck:
            return zweck.title()
    return name


def _haeufigste(werte: list[Any]) -> Any:
    zaehl: dict[Any, int] = {}
    for w in werte:
        if w:
            zaehl[w] = zaehl.get(w, 0) + 1
    return max(zaehl, key=lambda k: (zaehl[k], str(k))) if zaehl else None


def _preisaenderungen(liste: list[dict[str, Any]], zyklus: str) -> list[dict[str, Any]]:
    je = _ZYKLUS[zyklus][3]
    aus: list[dict[str, Any]] = []
    stufe = abs(liste[0]["betrag"])
    for i, b in enumerate(liste[1:], start=1):
        betrag = abs(b["betrag"])
        if abs(betrag - stufe) <= max(0.01, stufe * 0.003):
            continue
        naechster = abs(liste[i + 1]["betrag"]) if i + 1 < len(liste) else None
        bestaetigt = naechster is not None and abs(naechster - betrag) <= max(0.01, betrag * 0.003)
        if bestaetigt or (naechster is None and je <= 4):
            aus.append({"datum": b["datum"], "alt": r2(stufe), "neu": r2(betrag),
                        "prozent": round((betrag / stufe - 1) * 100, 1) if stufe else None,
                        "jahr_mehr": r2((betrag - stufe) * je)})
            stufe = betrag
    return aus


def _vertrag(liste: list[dict[str, Any]], z: dict[str, Any], art: str, kontext: dict[str, Any],
             variabel: bool) -> dict[str, Any]:
    stand = kontext["stand"]
    liste = sorted(liste, key=lambda b: b["datum"])
    letzte = liste[-1]
    betraege = [abs(b["betrag"]) for b in liste]
    typisch = median(betraege[-3:]) or betraege[-1]
    betrag = typisch if variabel else betraege[-1]
    tage_im_monat = [tag(b["datum"]).day for b in liste[-4:]]
    tag_im_monat = int(round(median(tage_im_monat) or tag(letzte["datum"]).day)) if z["name"] not in (
        "wöchentlich", "14-täglich") else None
    naechste = naechster_termin(letzte["datum"], z["name"], tag_im_monat)
    toleranz = z["toleranz"] + 4
    verspaetung = tage(naechste, stand)
    if verspaetung <= toleranz:
        status = "aktiv"
    elif verspaetung <= max(45, min(120, z["tage"] * 0.5)) + toleranz:
        status = "überfällig"
    else:
        status = "beendet"
    richtung = "einnahme" if letzte["betrag"] > 0 else "ausgabe"
    kat = _haeufigste([f"{b.get('_haupt')}/{b.get('_unter')}" for b in liste]) or "Sonstiges/Sonstiges"
    haupt, _, unter = kat.partition("/")
    mandat = any(b.get("mandat") for b in liste)
    umsatzart = _haeufigste([b.get("umsatzart") for b in liste]) or ""
    if richtung == "einnahme":
        zahlart = "Gutschrift"
    elif mandat or "lastschrift" in umsatzart.lower():
        zahlart = "Lastschrift"
    elif "karte" in umsatzart.lower():
        zahlart = "Karte"
    elif "dauerauftrag" in umsatzart.lower():
        zahlart = "Dauerauftrag"
    elif "ueberweisung" in umsatzart.lower().replace("ü", "ue"):
        zahlart = "Überweisung"
    else:
        zahlart = umsatzart or "Abbuchung"
    fg = [b for b in liste if b.get("vertrag")]
    anzahl = len(liste)
    if mandat and anzahl >= 3 or anzahl >= 6 and z["anteil"] >= 0.9 or fg:
        sicherheit = "hoch"
    elif anzahl >= 3:
        sicherheit = "mittel"
    else:
        sicherheit = "niedrig"
    sparen = all(b.get("_sparen") for b in liste[-3:])
    umbuchung = all(b.get("_umbuchung") for b in liste[-3:])
    je = z["je_jahr"]
    return {
        "schluessel": art,
        "name": _name(liste),
        "richtung": richtung,
        "kategorie": haupt, "unterkategorie": unter,
        "zahlart": zahlart,
        "zyklus": z["name"], "zyklus_tage": z["tage"], "je_jahr": je,
        "betrag": r2(betrag), "betrag_typisch": r2(typisch), "variabel": variabel,
        "spanne": [r2(min(betraege[-12:])), r2(max(betraege[-12:]))] if variabel else None,
        "jahresbetrag": r2(betrag * je), "monatsbetrag": r2(betrag * je / 12),
        "erste": liste[0]["datum"], "letzte": letzte["datum"], "anzahl": anzahl,
        "summe": r2(sum(betraege)), "naechste": naechste if status != "beendet" else None,
        "tag": tag_im_monat, "status": status,
        "beendet_seit": letzte["datum"] if status == "beendet" else None,
        "preisaenderungen": [] if variabel else _preisaenderungen(liste, z["name"]),
        "konto": _haeufigste([b["konto"] for b in liste]), "mandat": mandat,
        "sicherheit": sicherheit, "regelmaessig": z["anteil"],
        "sparen": sparen, "umbuchung": umbuchung,
        "finanzguru": bool(fg), "quelle": "beide" if fg else "peBs",
        "verlauf": [[b["datum"], r2(abs(b["betrag"]))] for b in liste[-36:]],
        "uids": [b["uid"] for b in liste],
    }


def _nachfolger_zusammen(kandidaten: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gleiche Familie (Gläubiger/Händler), gleicher Zyklus: endet A, wo B beginnt, ist B die Fortsetzung von A."""
    kandidaten.sort(key=lambda v: v["erste"])
    aus: list[dict[str, Any]] = []
    for v in kandidaten:
        vorgaenger = next((a for a in aus if a["_familie"] == v["_familie"] and a["zyklus"] == v["zyklus"]
                           and a["richtung"] == v["richtung"] and a["status"] != "aktiv" and a["letzte"] < v["erste"]
                           and tage(a["letzte"], v["erste"]) <= a["zyklus_tage"] * 1.6 + 5), None)
        if vorgaenger and not vorgaenger.get("variabel") and not v.get("variabel"):
            aenderung = {"datum": v["erste"], "alt": vorgaenger["betrag"], "neu": v["verlauf"][0][1],
                         "prozent": round((v["verlauf"][0][1] / vorgaenger["betrag"] - 1) * 100, 1)
                         if vorgaenger["betrag"] else None,
                         "jahr_mehr": r2((v["verlauf"][0][1] - vorgaenger["betrag"]) * v["je_jahr"])}
            v["preisaenderungen"] = [*vorgaenger["preisaenderungen"], aenderung, *v["preisaenderungen"]]
            v["erste"] = vorgaenger["erste"]
            v["anzahl"] += vorgaenger["anzahl"]
            v["summe"] = r2(v["summe"] + vorgaenger["summe"])
            v["verlauf"] = (vorgaenger["verlauf"] + v["verlauf"])[-36:]
            v["uids"] = vorgaenger["uids"] + v["uids"]
            v["finanzguru"] = v["finanzguru"] or vorgaenger["finanzguru"]
            v["quelle"] = "beide" if v["finanzguru"] else "peBs"
            if v["sicherheit"] != "hoch" and v["anzahl"] >= 4:
                v["sicherheit"] = "mittel" if v["sicherheit"] == "niedrig" else v["sicherheit"]
            aus.remove(vorgaenger)
        aus.append(v)
    return aus


def _gruppenschluessel(b: dict[str, Any]) -> tuple[str, str] | None:
    richtung = "ein" if b["betrag"] > 0 else "aus"
    if b.get("mandat") and b.get("glaeubiger"):
        return (f"m|{b['glaeubiger']}|{b['mandat']}|{richtung}", f"g|{b['glaeubiger']}|{richtung}")
    name = b.get("_haendler")
    if not name:
        return None
    return (f"n|{name}|{richtung}", f"n|{name}|{richtung}")


def erkennen(buchungen: list[dict[str, Any]], kontext: dict[str, Any]) -> list[dict[str, Any]]:
    """Alle wiederkehrenden Zahlungen (Bank-Sicht, ohne Bargeld). Buchungen tragen _haupt/_unter/_name/_haendler."""
    gruppen: dict[str, list[dict[str, Any]]] = {}
    familie: dict[str, str] = {}
    for b in buchungen:
        if abs(b["betrag"]) < KLEINSTBETRAG or b.get("_bargeld"):
            continue
        s = _gruppenschluessel(b)
        if not s:
            continue
        gruppen.setdefault(s[0], []).append(b)
        familie[s[0]] = s[1]
    kandidaten: list[dict[str, Any]] = []
    for schluessel, liste in gruppen.items():
        liste.sort(key=lambda b: b["datum"])
        gefunden = False
        for cluster in _cluster(liste):
            for reihe in _teilreihen(cluster):
                z = zyklus_erkennen([b["datum"] for b in reihe])
                zusatz: list[dict[str, Any]] = []
                if not z:
                    reihe, zusatz = _ohne_zusatz(reihe)
                    z = zyklus_erkennen([b["datum"] for b in reihe]) if zusatz else None
                if not z or not _glaubwuerdig(reihe, z):
                    continue
                v = _vertrag(reihe, z, schluessel, kontext, variabel=False)
                if zusatz:
                    # gehört zum Vertrag, zählt aber nicht für Zyklus und Betrag (Hinweis kommt aus den Prüfungen)
                    v["uids"] += [b["uid"] for b in zusatz]
                    v["zusatz"] = [[b["datum"], r2(abs(b["betrag"]))] for b in zusatz]
                    v["summe"] = r2(v["summe"] + sum(abs(b["betrag"]) for b in zusatz))
                v["_familie"] = familie[schluessel]
                kandidaten.append(v)
                gefunden = True
        if gefunden or len(liste) < 4:
            continue
        # schwankende Beträge mit regelmäßigem Abstand (eine Buchung je Zeitraum)
        z = zyklus_erkennen([b["datum"] for b in liste])
        if not z or z["name"] in ("wöchentlich", "14-täglich"):
            continue
        kat = f"{liste[-1].get('_haupt')} {liste[-1].get('_unter')}".lower()
        mandat_oder_fg = any(b.get("mandat") or b.get("vertrag") for b in liste)
        if any(g in kat for g in GEWOHNHEIT) and not mandat_oder_fg:
            continue
        if z["name"] in ("halbjährlich", "jährlich") and not mandat_oder_fg:
            continue
        # eine Buchung je Zeitraum – sonst sind es Einkäufe, keine Rechnung
        if len(liste) > (tage(liste[0]["datum"], liste[-1]["datum"]) / z["tage"] + 1) * 1.25:
            continue
        v = _vertrag(liste, z, schluessel, kontext, variabel=True)
        v["_familie"] = familie[schluessel]
        kandidaten.append(v)
    vertraege = _nachfolger_zusammen(kandidaten)
    vertraege += _finanzguru_ergaenzen(buchungen, vertraege, kontext)
    return vertraege


def _finanzguru_ergaenzen(buchungen: list[dict[str, Any]], vertraege: list[dict[str, Any]],
                          kontext: dict[str, Any]) -> list[dict[str, Any]]:
    """Finanzguru-Verträge, deren Buchungen die eigene Erkennung nicht erfasst hat (z. B. jährlich, nur einmal)."""
    nach_uid = {u: v for v in vertraege for u in v["uids"]}
    je: dict[str, list[dict[str, Any]]] = {}
    for b in buchungen:
        if b.get("vertrag") and b.get("vertrag_id") and not b.get("_bargeld"):
            je.setdefault(b["vertrag_id"], []).append(b)
    aus = []
    for vid, liste in je.items():
        liste.sort(key=lambda b: b["datum"])
        # schon (teilweise) gefunden: den eigenen Vertrag als „beide“ kennzeichnen statt ihn doppelt anzulegen
        treffer = [nach_uid[b["uid"]] for b in liste if b["uid"] in nach_uid]
        if treffer:
            for v in {id(v): v for v in treffer}.values():
                v["finanzguru"] = True
                v["quelle"] = "beide"
            continue
        turnus = TURNUS.get(liste[-1].get("turnus") or "", liste[-1].get("turnus") or "")
        z = None
        if turnus in _ZYKLUS:
            name, t, tol, je_jahr, _mind, _m = _ZYKLUS[turnus]
            z = {"name": name, "tage": t, "toleranz": tol, "je_jahr": je_jahr, "anteil": 1.0}
        else:
            z = zyklus_erkennen([b["datum"] for b in liste])
        if not z:
            continue
        betraege = [abs(b["betrag"]) for b in liste]
        variabel = len(liste) >= 3 and (max(betraege[-6:]) - min(betraege[-6:])) > max(1.0, median(betraege) * 0.12)
        v = _vertrag(liste, z, f"fg|{vid}", kontext, variabel=variabel)
        v.update({"finanzguru": True, "quelle": "finanzguru", "_familie": f"fg|{vid}"})
        aus.append(v)
    return aus


def ids_vergeben(vertraege: list[dict[str, Any]], bekannt: dict[str, dict[str, Any]], stand: str
                 ) -> dict[str, dict[str, Any]]:
    """Stabile Kennungen: ein bekannter Vertrag wird an gemeinsamen Buchungen wiedererkannt.

    Gibt die neue Liste der bekannten Verträge zurück ({id: {erstmals, uids, name}})."""
    uid_zu_id: dict[str, str] = {}
    for vid, info in bekannt.items():
        for u in info.get("uids") or []:
            uid_zu_id[u] = vid
    vergeben: set[str] = set()
    neu_bekannt: dict[str, dict[str, Any]] = {}
    for v in sorted(vertraege, key=lambda v: (-v["anzahl"], v["erste"])):
        treffer: dict[str, int] = {}
        for u in v["uids"]:
            vid = uid_zu_id.get(u)
            if vid and vid not in vergeben:
                treffer[vid] = treffer.get(vid, 0) + 1
        if treffer:
            vid = max(treffer, key=lambda k: treffer[k])
        else:
            vid = "v" + kurz_id(v["schluessel"], v["erste"], v["betrag"], laenge=10)
            while vid in vergeben or vid in bekannt and vid not in treffer:
                vid = "v" + kurz_id(vid, laenge=10)
        vergeben.add(vid)
        v["id"] = vid
        erstmals = (bekannt.get(vid) or {}).get("erstmals") or stand
        v["erkannt_seit"] = erstmals
        neu_bekannt[vid] = {"erstmals": erstmals, "uids": v["uids"][-6:], "name": v["name"]}
    # nicht mehr gefundene Verträge noch ein Jahr merken (falls sie wieder auftauchen)
    for vid, info in bekannt.items():
        if vid not in neu_bekannt and tage(info.get("erstmals") or stand, stand) < 730:
            neu_bekannt[vid] = info
    return neu_bekannt


def anpassen(vertraege: list[dict[str, Any]], anpassungen: dict[str, dict[str, Any]]) -> None:
    """Eigene Angaben übernehmen: Name, Kategorie, ignorieren, Notiz, Kündigungsfrist, Laufzeitende."""
    for v in vertraege:
        a = anpassungen.get(v["id"]) or {}
        v["angepasst"] = bool(a)
        v["anpassung"] = dict(a)
        if a.get("name"):
            v["name_erkannt"] = v["name"]
            v["name"] = a["name"]
        if a.get("kategorie"):
            haupt, _, unter = str(a["kategorie"]).partition("/")
            v["kategorie"], v["unterkategorie"] = haupt.strip(), (unter.strip() or haupt.strip())
        for feld in ("notiz", "kuendigungsfrist", "laufzeit_bis", "kuendigen_bis"):
            if a.get(feld):
                v[feld] = a[feld]
        v["ignoriert"] = bool(a.get("ignorieren"))
        if a.get("gekuendigt"):
            v["gekuendigt"] = a["gekuendigt"]


def ohne_interne(v: dict[str, Any]) -> bool:
    return not v.get("ignoriert") and not v.get("umbuchung")


def zusammenfassung(vertraege: list[dict[str, Any]]) -> dict[str, Any]:
    aktiv = [v for v in vertraege if v["status"] != "beendet" and ohne_interne(v)]
    fix = [v for v in aktiv if v["richtung"] == "ausgabe" and not v["sparen"]]
    spar = [v for v in aktiv if v["richtung"] == "ausgabe" and v["sparen"]]
    ein = [v for v in aktiv if v["richtung"] == "einnahme"]
    je_zyklus: dict[str, float] = {}
    je_kategorie: dict[str, float] = {}
    for v in fix:
        je_zyklus[v["zyklus"]] = je_zyklus.get(v["zyklus"], 0) + v["jahresbetrag"]
        je_kategorie[v["kategorie"]] = je_kategorie.get(v["kategorie"], 0) + v["jahresbetrag"]
    return {
        "aktiv": len(aktiv), "fixkosten_monat": r2(sum(v["monatsbetrag"] for v in fix)),
        "fixkosten_jahr": r2(sum(v["jahresbetrag"] for v in fix)),
        "sparraten_monat": r2(sum(v["monatsbetrag"] for v in spar)),
        "fixe_einnahmen_monat": r2(sum(v["monatsbetrag"] for v in ein)),
        "anzahl_fix": len(fix), "anzahl_spar": len(spar), "anzahl_einnahmen": len(ein),
        "ueberfaellig": sum(1 for v in aktiv if v["status"] == "überfällig"),
        "je_zyklus": {k: r2(x) for k, x in sorted(je_zyklus.items(), key=lambda x: -x[1])},
        "je_kategorie": {k: r2(x) for k, x in sorted(je_kategorie.items(), key=lambda x: -x[1])},
    }
