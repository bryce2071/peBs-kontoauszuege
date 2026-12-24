"""Gegenprüfungen und Vorschläge: Lücken im Export, doppelte Abbuchungen, Rücklastschriften, ausgebliebene Zahlungen,
Preiserhöhungen, neue und doppelte Verträge, kleine Abos, Gebühren, Dispo, Prognose, Ausreißer, Notgroschen.

Jeder Hinweis hat eine feste ID (für „erledigt“/„ignorieren“), eine Schwere (hoch, mittel, info), einen Bereich und
bei Bedarf eine Quelle aus wissen.py. Gehören bestimmte Buchungen dazu, steht in „filter“, wie der Dienst „buchungen“
sie findet (gleiche Felder: kategorie, von, bis, auswertung, ids, suche …) – damit zeigt die Karte unter dem Hinweis
„Buchungen“. Hinweise zu einem Vertrag haben stattdessen „vertrag“.
"""

from __future__ import annotations

import re
from typing import Any

from . import wissen
from .auswertung import LIQUIDE, fluss
from .hilfen import datum_de as d
from .hilfen import eur, kurz_id, monat, monat_plus, monatsname, plus_tage, prozent, r2, tage, text_norm

# Abgaben, Gebühren und Beiträge: keine Angebote zum Vergleichen, kein Sonderkündigungsrecht
ABGABE = re.compile(r"steuer|abgabe|gemeinde|stadt|landratsamt|finanzamt|bundeskasse|rundfunk|abfall|muell|wasser|"
                    r"abwasser|kita|kindergarten|schule|verein|spende|krankenkasse|sozialversicherung|elternbeitrag|"
                    r"gebuehr|kirche|gewerkschaft|kammer", re.I)
# Vertragsarten, die ein Haushalt meist nur einmal braucht (Art aus Kategorie und Name)
EINMAL_JE_HAUSHALT: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Privathaftpflicht", re.compile(r"haftpflicht(?!.*(kfz|auto|hund|pferd|tier|bauherr|gewaesser))")),
    ("Hausrat", re.compile(r"hausrat")),
    ("Rechtsschutz", re.compile(r"rechtsschutz")),
    ("Wohngebäude", re.compile(r"wohngebaeude|gebaeudeversicherung")),
    ("Video-Streaming", re.compile(r"netflix|disney|prime video|\bsky\b|\bdazn\b|wow tv|rtl\+|\bjoyn\b|paramount|"
                                   r"magenta tv|waipu")),
    ("Musik-Streaming", re.compile(r"spotify|apple music|deezer|tidal|youtube music|amazon music")),
    ("Cloud-Speicher", re.compile(r"google one|google storage|icloud|dropbox|onedrive|magentacloud")),
    ("Internet-Anschluss", re.compile(r"\bdsl\b|glasfaser|kabel internet|festnetz")),
    ("Fitnessstudio", re.compile(r"fitness|mcfit|clever fit")),
)
ABO_KATEGORIEN = re.compile(r"streaming|medien|software|cloud|freizeit|abo|zeitung|zeitschrift|app|spiele|musik|"
                            r"mitglied", re.I)


def _h(art: str, schluessel: Any, schwere: str, bereich: str, titel: str, text: str, **extra: Any) -> dict[str, Any]:
    return {"id": f"{art}:{kurz_id(schluessel, laenge=8)}", "art": art, "schwere": schwere, "bereich": bereich,
            "titel": titel, "text": text, **{k: v for k, v in extra.items() if v is not None}}


def _suchtext(name: Any) -> str:
    """Name als Suchtext für „filter“ – ohne Wörter mit führendem „-“, die in der Suche ausschließen würden."""
    return " ".join(w for w in str(name or "").split() if not w.startswith("-"))


def _vertraege_jahr(liste: list[dict[str, Any]], stand: str) -> dict[str, Any]:
    """„filter“ für Hinweise zu mehreren Verträgen: deren Zahlungen der letzten 12 Monate (Hinweis rechnet „im Jahr“)."""
    return {"vertraege": [v["id"] for v in liste], "von": plus_tage(stand, -365), "bis": stand}


def luecken(salden: dict[str, dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    aus = []
    for konto, s in salden.items():
        for lu in s.get("luecken") or []:
            if tage(lu["bis"], stand) > 730:
                continue
            aus.append(_h("luecke", (konto, lu["bis"]), "mittel", "Prüfung",
                          f"Lücke im Export: {konto}",
                          f"Zwischen {d(lu['nach'])} und {d(lu['bis'])} passt der Kontostand nicht zu den Buchungen – "
                          f"es fehlen Buchungen über {eur(lu['differenz'])}. Finanzguru hat das Konto in dieser Zeit "
                          "vermutlich nicht vollständig abgerufen; die Auswertung ist dort unvollständig.",
                          datum=lu["bis"], betrag=lu["differenz"], konto=konto,
                          # die vorhandenen Buchungen des Kontos rund um die Lücke (letzter passender Tag bis Lücke)
                          filter={"konto": konto, "von": lu["nach"], "bis": lu["bis"]}))
    return aus[-12:]


def _referenz(b: dict[str, Any]) -> str | None:
    """Verwendungszweck mit Rechnungs-/Belegnummer (mindestens 5 Ziffern) – gleiche Referenz heißt gleiche Rechnung."""
    z = re.sub(r"\s+", " ", text_norm(b.get("zweck"))).strip()
    return z if re.search(r"\d{5,}", z) else None


def doppelte(buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    """Gleiche Abbuchung (Konto, Betrag, Gegenpartei, Verwendungszweck) innerhalb von zwei Tagen – oder mit gleicher
    Rechnungsnummer im Verwendungszweck bis 45 Tage auseinander. Kam der Betrag zurück, ist es kein Hinweis."""
    von = plus_tage(stand, -400)
    gutschriften: dict[tuple[Any, ...], list[str]] = {}
    for b in buchungen:
        if b["betrag"] > 0 and b["datum"] >= von:
            gutschriften.setdefault((b.get("_haendler"), round(b["betrag"], 2)), []).append(b["datum"])
    gruppen: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for b in buchungen:
        if b["datum"] < von or b["betrag"] > -10 or b.get("split") in ("Teilbuchung", "Restbetrag"):
            continue
        if b.get("_bargeld") or b.get("_umbuchung") or b.get("_gebuehr"):
            continue
        # nur Lastschriften: doppelte Kartenzahlungen sind fast immer zwei Einkäufe
        if not b.get("mandat") and "lastschrift" not in text_norm(b.get("umsatzart")):
            continue
        zweck = re.sub(r"\d", "", text_norm(b.get("zweck")))[:60]
        gruppen.setdefault((b["konto"], round(b["betrag"], 2), b.get("_haendler"), zweck, b.get("mandat") or ""),
                           []).append(b)
    aus = []
    for (konto, betrag, haendler, _zweck, mandat), liste in gruppen.items():
        liste.sort(key=lambda b: b["datum"])
        for a, b in zip(liste, liste[1:], strict=False):
            abstand = tage(a["datum"], b["datum"])
            ref = _referenz(a)
            gleiche_ref = bool(ref) and ref == _referenz(b)
            if abstand > 2 and not (gleiche_ref and abstand <= 45):
                continue
            if a.get("eref") and b.get("eref") and a["eref"] != b["eref"] and not mandat and not gleiche_ref:
                continue
            bis_erstattung = plus_tage(b["datum"], 60)
            if any(a["datum"] <= g <= bis_erstattung for g in gutschriften.get((haendler, round(-betrag, 2)), [])):
                continue  # Betrag kam zurück
            frist = plus_tage(b["datum"], 56)
            rueckgabe = (f"SEPA-Lastschriften lassen sich 8 Wochen lang zurückgeben – diese bis {d(frist)}."
                         if frist >= stand else "SEPA-Lastschriften lassen sich 8 Wochen lang zurückgeben.")
            grund = (f"gleiche Rechnungsnummer im Verwendungszweck („{(b.get('zweck') or '').strip()[:40]}“)"
                     if gleiche_ref and abstand > 2 else "gleicher Empfänger, gleicher Verwendungszweck")
            aus.append(_h("doppelt", (a["uid"], b["uid"]), "hoch" if gleiche_ref and frist >= stand else "mittel",
                          "Prüfung", f"Doppelt abgebucht? {b.get('_name')}",
                          f"{eur(-betrag)} wurde am {d(a['datum'])} und am {d(b['datum'])} vom Konto „{konto}“ "
                          f"abgebucht – {grund}, keine Erstattung gefunden. Beim Empfänger nachfragen oder "
                          f"zurückgeben lassen: {rueckgabe}",
                          datum=b["datum"], betrag=-betrag, buchungen=[a["uid"], b["uid"]], frist=frist,
                          filter={"ids": [a["uid"], b["uid"]]}))
    return aus[-15:]


def ruecklastschriften(buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    von = plus_tage(stand, -400)
    aus = []
    for b in buchungen:
        if b["datum"] < von or not b.get("_ruecklastschrift"):
            continue
        if b["betrag"] > 0:
            titel = f"Rücklastschrift: {b.get('_name')}"
            text = (f"Am {d(b['datum'])} kamen {eur(b['betrag'])} zurück – eine Lastschrift wurde nicht eingelöst oder "
                    "zurückgegeben. Die Forderung bleibt bestehen: Zahlung klären, damit keine Mahnung oder Kündigung "
                    "folgt.")
            schwere = "hoch"
        else:
            titel = f"Gebühr für Rücklastschrift: {b.get('_name')}"
            text = f"Am {d(b['datum'])} wurden {eur(-b['betrag'])} für eine Rücklastschrift berechnet."
            schwere = "mittel"
        # „Buchungen“: alle Zahlungen dieser Gegenpartei – die Rücklastschrift mit der ursprünglichen Abbuchung
        suche = _suchtext(b.get("_name"))
        aus.append(_h("ruecklastschrift", b["uid"], schwere, "Prüfung", titel, text, datum=b["datum"],
                      betrag=abs(b["betrag"]), buchungen=[b["uid"]], q="ruecklastschrift",
                      filter={"suche": suche} if suche else {"ids": [b["uid"]]}))
    return aus[-10:]


def vertragshinweise(vertraege: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    aus = []
    aktive = [v for v in vertraege if not v.get("ignoriert") and not v.get("umbuchung")]
    for v in aktive:
        if v["status"] == "überfällig" and v["sicherheit"] != "niedrig":
            einnahme = v["richtung"] == "einnahme"
            versicherung = "versicher" in text_norm(f"{v['kategorie']} {v['unterkategorie']} {v['name']}")
            wichtig = (einnahme and v["betrag"] >= 100 and v["sicherheit"] == "hoch") or versicherung
            schwere = "hoch" if wichtig else "mittel" if v["betrag"] >= 20 else "info"
            erwartet = v.get("naechste")
            if einnahme:
                text = (f"{v['name']} kam zuletzt am {d(v['letzte'])} ({eur(v['betrag'])}, {v['zyklus']}). Die nächste "
                        f"Gutschrift war um den {d(erwartet)} erwartet und fehlt im Export.")
            else:
                text = (f"{v['name']} wurde zuletzt am {d(v['letzte'])} abgebucht ({eur(v['betrag'])}, {v['zyklus']}). "
                        f"Die nächste Abbuchung war um den {d(erwartet)} erwartet."
                        + (" Bei Versicherungen kann der Schutz entfallen, wenn der Beitrag nicht bezahlt wird."
                           if versicherung else "")
                        + " Ist der Vertrag beendet, „Beendet“ antippen – dann fehlt er nicht mehr bei den nächsten "
                          "Zahlungen und in der Prognose.")
            aus.append(_h("ausgeblieben", (v["id"], v["letzte"]), schwere, "Verträge",
                          f"{'Gutschrift' if einnahme else 'Abbuchung'} ausgeblieben: {v['name']}", text,
                          datum=erwartet, betrag=v["betrag"], vertrag=v["id"]))
        for p in v.get("preisaenderungen") or []:
            if v["variabel"] or tage(p["datum"], stand) > 365 or p["neu"] <= p["alt"] or v["status"] == "beendet":
                continue
            if v["sicherheit"] == "niedrig" or v.get("sparen") or (p.get("jahr_mehr") or 0) < 2:
                continue
            mehr = p.get("jahr_mehr") or 0
            schwere = "mittel" if (p.get("prozent") or 0) >= 10 or mehr >= 30 else "info"
            if v["richtung"] == "ausgabe" and ABGABE.search(text_norm(f"{v['kategorie']} {v['unterkategorie']} "
                                                                       f"{v['name']}")):
                aus.append(_h("hoeher", (v["id"], p["datum"]), "info", "Verträge",
                              f"Höher: {v['name']} +{str(p.get('prozent')).replace('.', ',')} %",
                              f"Seit {d(p['datum'])} {eur(p['neu'])} statt {eur(p['alt'])} je Zahlung ({v['zyklus']}) "
                              f"– {eur(mehr)} mehr im Jahr. Bescheid prüfen, falls die Erhöhung nicht angekündigt "
                              "war.", datum=p["datum"], betrag=mehr, vertrag=v["id"]))
                continue
            if v["richtung"] == "einnahme":
                aus.append(_h("erhoehung_ein", (v["id"], p["datum"]), "info", "Verträge",
                              f"Mehr Geld: {v['name']}",
                              f"Seit {d(p['datum'])} kommen {eur(p['neu'])} statt {eur(p['alt'])} "
                              f"({'+' if (p.get('prozent') or 0) >= 0 else ''}"
                              f"{str(p.get('prozent')).replace('.', ',')} %"
                              f", {eur(mehr)} im Jahr).", datum=p["datum"], betrag=mehr, vertrag=v["id"]))
                continue
            aus.append(_h("preiserhoehung", (v["id"], p["datum"]), schwere, "Verträge",
                          f"Teurer: {v['name']} +{str(p.get('prozent')).replace('.', ',')} %",
                          f"Seit {d(p['datum'])} {eur(p['neu'])} statt {eur(p['alt'])} je Zahlung ({v['zyklus']}) – "
                          f"{eur(mehr)} mehr im Jahr. Angebote vergleichen; bei Preiserhöhungen gibt es oft ein "
                          "Sonderkündigungsrecht.", datum=p["datum"], betrag=mehr, vertrag=v["id"],
                          q="sonderkuendigung"))
        # anderes Konto bzw. neues Mandat, gleicher Vertrag (vertraege._nachfolger_zusammen, ab 1.32.0) – statt
        # „Neu erkannt“ für den neuen und „keine Abbuchung mehr“ für den alten Teil
        w = (v.get("kontowechsel") or [None])[-1]
        if w and v["status"] != "beendet" and tage(w["datum"], stand) <= 180 and not v["sparen"]:
            einnahme = v["richtung"] == "einnahme"
            verb = "gutgeschrieben" if einnahme else "abgebucht"
            anderes = w.get("von") != w.get("nach")
            titel = f"{'Anderes Konto' if anderes else 'Neues Lastschrift-Mandat'}: {v['name']}"
            if anderes:
                text = (f"{v['name']} ({eur(v['betrag'])} {v['zyklus']}) wird seit {d(w['datum'])} "
                        f"{'auf' if einnahme else 'vom'} Konto „{w.get('nach')}“ {verb}, bis {d(w['bis'])} "
                        f"{'auf' if einnahme else 'von'} „{w.get('von')}“. Der Vertrag läuft weiter, nur das Konto ist "
                        "neu. Hast du das nicht selbst umgestellt, beim Empfänger nachfragen.")
            else:
                text = (f"{v['name']} ({eur(v['betrag'])} {v['zyklus']}) wird seit {d(w['datum'])} mit einem neuen "
                        f"Lastschrift-Mandat {verb} (Konto „{w.get('nach')}“). Der Vertrag läuft weiter. Hast du "
                        "nichts geändert, beim Empfänger nachfragen.")
            aus.append(_h("kontowechsel", (v["id"], w["datum"]), "info", "Verträge", titel, text, datum=w["datum"],
                          betrag=v["betrag"], vertrag=v["id"]))
        if v["status"] != "beendet" and tage(v["erste"], stand) <= 90 and v["richtung"] == "ausgabe" \
                and not v["sparen"] and v["sicherheit"] != "niedrig":
            aus.append(_h("neu", v["id"], "info", "Verträge", f"Neu erkannt: {v['name']}",
                          f"Seit {d(v['erste'])} {eur(v['betrag'])} {v['zyklus']} ({eur(v['jahresbetrag'])} im Jahr). "
                          "Bewusst abgeschlossen? Probe-Abos laufen oft unbemerkt weiter.", datum=v["erste"],
                          betrag=v["jahresbetrag"], vertrag=v["id"]))
        # Zahlung seit Kurzem nicht mehr da – gekündigt oder ein Problem? (nicht, wenn du ihn als beendet markiert hast)
        if v["status"] == "beendet" and not v.get("gekuendigt") and not v.get("beendet_eigen") \
                and v["sicherheit"] != "niedrig" and v["zyklus_tage"] <= 92 and tage(v["letzte"], stand) <= 120:
            einnahme = v["richtung"] == "einnahme"
            versicherung = "versicher" in text_norm(f"{v['kategorie']} {v['unterkategorie']} {v['name']}")
            aus.append(_h("weg", (v["id"], v["letzte"]), "mittel" if einnahme or versicherung else "info", "Verträge",
                          f"Seit {d(v['letzte'])} keine {'Gutschrift' if einnahme else 'Abbuchung'} mehr: {v['name']}",
                          f"{v['name']} lief {v['zyklus']} über {eur(v['betrag'])} und ist seit {d(v['letzte'])} nicht "
                          "mehr gekommen. Gekündigt oder beendet? Dann „Beendet“ antippen – der Hinweis verschwindet."
                          + (" Bei Versicherungen kann der Schutz entfallen, wenn der Beitrag nicht bezahlt wird."
                             if versicherung and not einnahme else ""),
                          datum=v["letzte"], betrag=v["betrag"], vertrag=v["id"]))
        # als beendet markiert, aber danach wieder gebucht – der Vertrag läuft weiter
        if v.get("beendet_aufgehoben"):
            einnahme = v["richtung"] == "einnahme"
            neu = next((x for x in v.get("verlauf") or [] if x[0] > v["beendet_aufgehoben"]), None) \
                or [v["letzte"], v["betrag"]]
            aus.append(_h("wieder_gebucht", (v["id"], v["beendet_aufgehoben"]), "mittel", "Verträge",
                          f"Wieder {'gutgeschrieben' if einnahme else 'abgebucht'}: {v['name']}",
                          f"Du hattest {v['name']} als beendet markiert (letzte Zahlung "
                          f"{d(v['beendet_aufgehoben'])}). Am {d(neu[0])} kam aber wieder eine Zahlung über "
                          f"{eur(neu[1])} – der Vertrag zählt deshalb wieder als laufend. War das eine letzte "
                          "Abrechnung, „Trotzdem beendet“ antippen.",
                          datum=neu[0], betrag=neu[1], vertrag=v["id"]))
        # gekündigt, aber es wird weiter gebucht
        if v.get("weiter_nach_kuendigung"):
            einnahme = v["richtung"] == "einnahme"
            aus.append(_h("nach_kuendigung", (v["id"], v["gekuendigt"]), "mittel" if einnahme else "hoch", "Verträge",
                          f"Trotz Kündigung {'gutgeschrieben' if einnahme else 'abgebucht'}: {v['name']}",
                          f"{v['name']} ist zum {d(v['gekuendigt'])} gekündigt, am {d(v['letzte'])} wurden aber noch "
                          f"{eur(v['betrag'])} {'gutgeschrieben' if einnahme else 'abgebucht'}. Der Vertrag zählt "
                          "deshalb weiter als laufend. Kündigungsbestätigung prüfen – oder das Datum im Vertrag "
                          "korrigieren.", datum=v["letzte"], betrag=v["betrag"], vertrag=v["id"]))
    # Doppelte Verträge gleicher Art
    nach_art: dict[str, list[dict[str, Any]]] = {}
    for v in aktive:
        if v["status"] == "beendet" or v["richtung"] != "ausgabe":
            continue
        text = text_norm(f"{v['kategorie']} {v['unterkategorie']} {v['name']} {v.get('name_erkannt') or ''}")
        art = next((name for name, muster in EINMAL_JE_HAUSHALT if muster.search(text)), None)
        if art:
            nach_art.setdefault(art, []).append(v)
    for art, liste in nach_art.items():
        namen = {text_norm(v["name"]) for v in liste}
        if len(liste) >= 2 and len(namen) >= 2:
            summe = sum(v["jahresbetrag"] for v in liste)
            aus.append(_h("doppelt_vertrag", tuple(sorted(v["id"] for v in liste)), "info", "Verträge",
                          f"Mehrfach: {art}",
                          "Mehrere laufende Verträge gleicher Art: " + ", ".join(
                              f"{v['name']} ({eur(v['betrag'])} {v['zyklus']})" for v in liste)
                          + f" – zusammen {eur(summe)} im Jahr. Alle nötig?", betrag=summe,
                          vertraege=[v["id"] for v in liste], filter=_vertraege_jahr(liste, stand)))
    # Kleine Abos
    klein = [v for v in aktive if v["status"] != "beendet" and v["richtung"] == "ausgabe" and v["monatsbetrag"] < 25
             and v["sicherheit"] != "niedrig"
             and ABO_KATEGORIEN.search(text_norm(f"{v['kategorie']} {v['unterkategorie']}"))]
    if len(klein) >= 3:
        summe = sum(v["jahresbetrag"] for v in klein)
        aus.append(_h("abos", len(klein), "info", "Verträge", f"{len(klein)} kleine Abos: {eur(summe)} im Jahr",
                      "Kleinbeträge summieren sich: " + ", ".join(f"{v['name']} {eur(v['betrag'])}" for v in
                                                                 sorted(klein, key=lambda v: -v["jahresbetrag"])[:8])
                      + ". Welche werden wirklich genutzt?", betrag=summe, vertraege=[v["id"] for v in klein],
                      filter=_vertraege_jahr(klein, stand)))
    return aus


def gebuehren(buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    von = plus_tage(stand, -365)
    je: dict[str, float] = {}
    dispo = 0.0
    ausland = 0.0
    for b in buchungen:
        betrag = b.get("_gebuehr_betrag") or 0.0
        if b["datum"] < von or not betrag or b.get("split") in ("Teilbuchung", "Restbetrag"):
            continue
        je[b["konto"]] = je.get(b["konto"], 0.0) + betrag
        t = text_norm(f"{b.get('gegenpartei')} {b.get('zweck')}")
        if re.search(r"sollzins|dispo|ueberziehung", t):
            dispo += betrag
        if re.search(r"auslandseinsatz|fremdwaehrung", t):
            ausland += betrag
    summe = sum(je.values())
    if summe < 10:
        return []
    teile = ", ".join(f"{k}: {eur(v)}" for k, v in sorted(je.items(), key=lambda x: -x[1]))
    text = f"Bankentgelte und Zinsen der letzten 12 Monate: {teile}."
    if dispo > 0:
        text += f" Davon Dispo-/Sollzinsen {eur(dispo)} – Rücklage auf dem Konto spart diese Zinsen."
    if ausland > 0:
        text += f" Auslandseinsatzentgelte {eur(ausland)}."
    text += " Ein Vergleich der Kontomodelle kann sich lohnen."
    return [_h("gebuehren", stand[:4], "mittel" if summe >= 60 or dispo > 0 else "info", "Vorschlag",
               f"Bankgebühren: {eur(summe)} in 12 Monaten", text, betrag=r2(summe),
               # Buchungen mit Entgelt oder Zinsen – bei Abhebungen mit Entgelt die ganze Abhebung
               filter={"gebuehren": True, "von": von, "bis": stand})]


def konto_hinweise(konten: list[dict[str, Any]], monate: list[dict[str, Any]], puffer: float, stand: str,
                   prognose: dict[str, Any] | None) -> list[dict[str, Any]]:
    aus = []
    for k in konten:
        if k.get("negativ_tage") and k["typ"] == "Girokonto":
            aus.append(_h("minus", (k["name"], stand[:7]), "mittel", "Konten",
                          f"Im Minus: {k['name']} an {k['negativ_tage']} Tagen",
                          f"In den letzten 12 Monaten lag das Konto an {k['negativ_tage']} Tagen im Minus, am tiefsten "
                          f"am {d(k.get('min_datum'))} mit {eur(k.get('min_12m'))}. Dispozinsen sind teuer – "
                          "ein Puffer "
                          "oder ein früherer Übertrag vom Tagesgeld hilft.", konto=k["name"], betrag=k.get("min_12m"),
                          # die 30 Tage bis zum tiefsten Stand: was das Konto so weit ins Minus zog
                          filter={"konto": k["name"], "von": plus_tage(k["min_datum"], -30), "bis": k["min_datum"]}
                          if k.get("min_datum") else {"konto": k["name"], "von": plus_tage(stand, -365), "bis": stand}))
    if prognose and prognose["tiefpunkt"]["saldo"] < puffer:
        tief = prognose["tiefpunkt"]
        schwere = "hoch" if tief["saldo"] < 0 else "mittel"
        aus.append(_h("prognose", (tief["datum"][:7], schwere), schwere, "Konten",
                      f"Kontostand wird knapp: {eur(tief['saldo'])} am {d(tief['datum'])}",
                      f"Nach den regelmäßigen Buchungen und den üblichen Ausgaben sinkt der Stand der Girokonten bis "
                      f"{d(tief['datum'])} auf etwa {eur(tief['saldo'])} (Puffer: {eur(puffer)}). Rechtzeitig "
                      "umbuchen oder Ausgaben verschieben.", datum=tief["datum"], betrag=tief["saldo"]))
    ausgaben = [m["ausgaben"] for m in monate if not m.get("laufend")][-12:]
    if ausgaben and konten:
        je_monat = sum(ausgaben) / len(ausgaben)
        liquide = sum(k["kontostand"] for k in konten if k.get("kontostand") is not None and k["typ"] in LIQUIDE)
        giro = sum(k["kontostand"] for k in konten if k.get("kontostand") is not None and k["typ"] == "Girokonto")
        if je_monat > 0:
            reicht = liquide / je_monat
            if reicht < wissen.NOTGROSCHEN_MONATE[0]:
                aus.append(_h("notgroschen", stand[:7], "mittel", "Vorschlag",
                              f"Rücklage reicht {str(round(reicht, 1)).replace('.', ',')} Monate",
                              f"Auf Giro-, Tagesgeld- und PayPal-Konten liegen {eur(liquide)} – bei Ausgaben von "
                              f"{eur(je_monat)} im Monat. Als Faustregel gelten zwei bis drei Netto-Monatsgehälter "
                              "als Notgroschen.", betrag=r2(liquide), q="notgroschen"))
            elif giro > je_monat * 6:
                aus.append(_h("giro_viel", stand[:7], "info", "Vorschlag",
                              f"Viel Geld auf dem Girokonto: {eur(giro)}",
                              f"Das sind gut {int(giro // je_monat)} Monatsausgaben. Was nicht kurzfristig gebraucht "
                              "wird, könnte auf ein Tagesgeldkonto mit Zinsen.", betrag=r2(giro), q="notgroschen"))
    return aus


def ausreisser(kat: dict[str, Any], buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    aus = []
    vm = monat_plus(monat(stand), -1)
    vm_ende = plus_tage(f"{monat_plus(vm, 1)}-01", -1)
    for t in kat.get("trend") or []:
        if t["abweichung"] is not None and t["abweichung"] >= 0.5 and t["letzter_monat"] - t["schnitt"] >= 100:
            # Buchungen dazu: die Kategorie im Monat, so gezählt wie im Trend (ohne Umbuchungen, Teile statt
            # aufgeteiltem Original) – Abbuchungen minus Gutschriften ergeben genau den Betrag des Hinweises
            aus.append(_h("ausreisser", (t["name"], vm), "info", "Ausgaben",
                          f"Mehr als sonst: {t['name']} im {monatsname(vm)}",
                          f"{eur(t['letzter_monat'])} statt üblich {eur(t['schnitt'])} im Monat "
                          f"(+{prozent(t['abweichung'])}).", datum=f"{vm}-28", betrag=t["letzter_monat"],
                          filter={"kategorie": t["name"], "von": f"{vm}-01", "bis": vm_ende, "auswertung": True}))
    # einzelne große Ausgaben der letzten 45 Tage
    von = plus_tage(stand, -45)
    werte = sorted(-b["betrag"] for b in buchungen if b["betrag"] < 0 and not b.get("_umbuchung")
                   and plus_tage(stand, -365) <= b["datum"])
    grenze = max(500.0, werte[int(len(werte) * 0.98)] if len(werte) >= 50 else 500.0)
    for b in buchungen:
        if b["datum"] >= von and b["betrag"] < -grenze and not b.get("_umbuchung") and not b.get("_vertrag"):
            f = fluss(b)
            if not f or f[0] != "ausgabe":
                continue
            aus.append(_h("gross", b["uid"], "info", "Ausgaben", f"Große Ausgabe: {eur(-b['betrag'])}",
                          f"{b.get('_name')} am {d(b['datum'])} ({b.get('_haupt')}).", datum=b["datum"],
                          betrag=-b["betrag"], buchungen=[b["uid"]], filter={"ids": [b["uid"]]}))
    return aus[-8:]


def export_alt(stand: str | None, heute: str, ablage: str) -> list[dict[str, Any]]:
    if not stand:
        return [_h("kein_export", "start", "hoch", "Import", "Noch kein Finanzguru-Export",
                   f"Bitte den Export aus der Finanzguru-App ablegen: {ablage}.")]
    alter = tage(stand, heute)
    if alter <= 35:
        return []
    return [_h("export_alt", stand, "mittel" if alter > 60 else "info", "Import",
               f"Export ist {alter} Tage alt",
               f"Der letzte Finanzguru-Export ist vom {d(stand)}. Für aktuelle Zahlen einen neuen Export "
               f"ablegen: {ablage}.",
               datum=stand)]


def finanzguru_abgleich(vertraege: list[dict[str, Any]]) -> dict[str, Any]:
    nur_pebs = [v for v in vertraege if v["quelle"] == "peBs" and v["status"] != "beendet" and not v.get("ignoriert")]
    nur_fg = [v for v in vertraege if v["quelle"] == "finanzguru" and v["status"] != "beendet"]
    beide = [v for v in vertraege if v["quelle"] == "beide" and v["status"] != "beendet"]
    return {"nur_pebs": [{"id": v["id"], "name": v["name"], "betrag": v["betrag"], "zyklus": v["zyklus"]}
                         for v in nur_pebs[:40]],
            "nur_finanzguru": [{"id": v["id"], "name": v["name"], "betrag": v["betrag"], "zyklus": v["zyklus"]}
                               for v in nur_fg[:40]],
            "beide": len(beide)}


def antworten_anwenden(hinweise: list[dict[str, Any]], antworten: dict[str, dict[str, Any]], heute: str) -> None:
    for h in hinweise:
        a = antworten.get(h["id"])
        h["offen"] = True
        if not a:
            continue
        h["antwort"] = a
        spaeter = a.get("art") == "spaeter" and a.get("zeit") and tage(a["zeit"][:10], heute) < 30
        if a.get("art") in ("erledigt", "ignorieren") or spaeter:
            h["offen"] = False


def antworten_neu_anwenden(hinweise: list[dict[str, Any]], antworten: dict[str, dict[str, Any]],
                           heute: str) -> list[dict[str, Any]]:
    """Antworten auf die Hinweise des letzten Ergebnisses übernehmen, ohne neu auszuwerten (ab 1.33.0): alte Antworten
    weg, die gespeicherten anwenden, neu sortieren – wie in gesamt.berechnen, nur für die Hinweise."""
    for h in hinweise:
        h.pop("antwort", None)
    antworten_anwenden(hinweise, antworten, heute)
    return sortieren(hinweise)


def gleiche_offene(hinweise: list[dict[str, Any]], hid: str) -> list[dict[str, Any]]:
    """Der offene Hinweis hid und die offenen Hinweise derselben Art mit genau demselben Titel – dieselbe Sache, etwa
    zwei Jahresabos beim selben Händler, die beide gleich teurer wurden. Leer, wenn hid nicht (mehr) offen ist."""
    h = next((x for x in hinweise if x.get("id") == hid), None)
    if h is None or not h.get("offen", True):
        return []
    return [h] + [x for x in hinweise if x is not h and x.get("offen", True) and x.get("art") == h.get("art")
                  and x.get("titel") == h.get("titel")]


SCHWERE = {"hoch": 0, "mittel": 1, "info": 2}


def sortieren(hinweise: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(hinweise, key=lambda h: (not h.get("offen", True), SCHWERE.get(h["schwere"], 3),
                                           -(abs(h.get("betrag") or 0))))


def zweck_unklar(buchungen: list[dict[str, Any]], stand: str) -> list[dict[str, Any]]:
    """Ab 1.43.0: je Monat (laufender und voriger) ein Hinweis mit den Buchungen, deren Zweck sich nicht finden ließ."""
    aus = []
    for m in (monat(stand), monat_plus(monat(stand), -1)):
        liste = [b for b in buchungen if b["datum"][:7] == m and not b.get("_bon_teil") and not b.get("_umbuchung")
                 and (b.get("_zweck_fund") or {}).get("art") == "unklar"]
        if not liste:
            continue
        liste.sort(key=lambda b: (-abs(b["betrag"]), b["uid"]))
        namen = ", ".join(f"{b.get('_paypal_fuer') or b.get('_name') or b.get('gegenpartei') or 'ohne Namen'} "
                          f"({eur(abs(b['betrag']))})" for b in liste[:4])
        aus.append(_h("zweck_unklar", m, "info", "Prüfung",
                      f"Zweck unklar: {len(liste)} {'Buchung' if len(liste) == 1 else 'Buchungen'} im {monatsname(m)}",
                      f"Weder die Bank noch ein Beleg sagt, wofür {'sie war' if len(liste) == 1 else 'sie waren'}: {namen}"
                      f"{' und weitere' if len(liste) > 4 else ''}. Weißt du es, trag es bei der Buchung unter „Notiz“ ein – "
                      "dann steht es dort als Zweck.",
                      datum=max(b["datum"] for b in liste), filter={"ids": [b["uid"] for b in liste]}))
    return aus
