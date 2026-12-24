"""Alles zusammen: Buchungen einordnen, Verträge erkennen, auswerten, prüfen. Ohne Home Assistant testbar."""

from __future__ import annotations

import re
from typing import Any

from . import auswertung, bestellungen, einkaeufe, google as google_belege, haendler_belege, paare, paypal_belege, pruefungen, verbund, \
    vertraege, wissen, zweck
from .buchungen import aktiv, auszuege_liste, echt, empfaenger_namen, fuer_analyse, salden
from .hilfen import name_norm, plus_tage, r2, tage, text_norm
from .kategorien import (
    anzeigename,
    einordnen,
    gebuehr_betrag,
    gegenpartei_schluessel,
    haendler,
    ist_bargeld,
    ist_gebuehr,
    ist_ruecklastschrift,
    ist_sparen,
    ist_umbuchung,
    konto_name_rein,
    konto_typ,
    steuer_art,
)


def _kategorie_setzen(b: dict[str, Any], kat: dict[str, str]) -> None:
    """Kategorie einer vorbereiteten Buchung ändern – samt der Felder, die davon abhängen."""
    b["_haupt"], b["_unter"], b["_kat_quelle"] = kat["haupt"], kat["unter"], kat["quelle"]
    b["_sparen"] = ist_sparen(kat, b)
    b["_gebuehr"] = ist_gebuehr(b) or kat["haupt"] == "Bankgebühren"
    b["_gebuehr_betrag"] = gebuehr_betrag(b) if b["_gebuehr"] or b["_bargeld"] else 0.0


def bestellungen_anwenden(aus: list[dict[str, Any]], anpassungen: dict[str, Any], bestell: dict[str, Any]) -> None:
    """Buchungen von Amazon & Co. mit peBs Bestellliste abgleichen (bestellungen.py): Kategorie aus der Warengruppe
    der Bestellung (eigene Kategorie der Buchung geht vor). ``bestell``: zeilen (frisch aus der Bestellliste oder
    None) und alt (letzte Zuordnung, falls die Bestellliste gerade nicht erreichbar ist). Schreibt neu, kategorien
    und unzuverlaessig zurück."""
    eigene_wg = anpassungen.get("warengruppen") or []
    vorhanden = {b["uid"] for b in aus}
    unbekannt: dict[str, str] = {}
    if bestell.get("zeilen") is not None:
        zuordnung = bestellungen.zuordnen(aus, bestell["zeilen"], eigene_wg, unbekannt)
        # ab wann die Bestellliste Bestellungen kennt – davor fehlen Nummern zwangsläufig (für „wessen Konto?“)
        daten = [z["datum"] for z in bestellungen.zeilen_lesen(bestell["zeilen"])]
        bestell["ab_neu"] = min(daten) if daten else None
    else:
        zuordnung = {u: i for u, i in (bestell.get("alt") or {}).items() if u in vorhanden and isinstance(i, dict)}
        unbekannt = {u: n for u, n in (bestell.get("alt_unbekannt") or {}).items()
                     if u in vorhanden and isinstance(n, str)}
        bestell["ab_neu"] = bestell.get("alt_ab")
    bestell["neu"] = zuordnung
    bestell["unbekannt_neu"] = unbekannt
    kategorien: dict[str, str | None] = {}
    for b in aus:
        h = bestellungen.haendler_buchung(b)
        if h:
            b["_shop"] = h
            nummern = bestellungen.nummern_im_text(b) if h == "amazon" else []
            if nummern:
                b["_bestellnr"] = nummern[0]
            if b["uid"] in unbekannt:
                b["_bestellnr_fremd"] = unbekannt[b["uid"]]
            if bestellungen.ist_beitrag(b):
                b["_beitrag"] = True
        info = zuordnung.get(b["uid"])
        if not info:
            continue
        k = bestellungen.kategorie_info(info, eigene_wg)
        b["_bestellung"] = {**{kk: vv for kk, vv in info.items() if kk != "posten"}, **k,
                            "warengruppen": sorted({str(p.get("g")) for p in info.get("posten") or [] if p.get("g")})}
        kategorien[b["uid"]] = k["kategorie"]
        if k["kategorie"] and b["_kat_quelle"] != "eigen":
            haupt, _, unter = k["kategorie"].partition("/")
            _kategorie_setzen(b, {"haupt": haupt, "unter": unter or haupt, "quelle": "bestellung"})
    # Passt die Finanzguru-Kategorie eines Händlers bei den zugeordneten Buchungen meist nicht (z. B. alles
    # „Aquarium“ bei Amazon), gilt sie auch bei seinen übrigen Buchungen nicht – dort die allgemeine Kategorie.
    unzuv = bestellungen.unzuverlaessig(aus, kategorien)
    if unzuv:
        regeln = anpassungen.get("regeln") or []
        eigene_buchungen = anpassungen.get("buchungen") or {}
        for b in aus:
            if b["uid"] in zuordnung or b["_kat_quelle"] != "finanzguru" or not b.get("_shop"):
                continue
            fg = bestellungen.fg_kategorie(b)
            if (b["_shop"], fg) not in unzuv:
                continue
            kat = einordnen({**b, "haupt": "", "unter": ""}, regeln, eigene_buchungen.get(b["uid"]) or {})
            if kat["quelle"] not in ("eigen", "regel"):  # auch Erstattungen: Gegenbuchung zum Einkauf, keine Einnahme
                haupt, _, unter = bestellungen.UNBEKANNT.partition("/")
                kat = {"haupt": haupt, "unter": unter, "quelle": "peBs"}
            _kategorie_setzen(b, kat)
            b["_kat_hinweis"] = (f"Finanzguru: {fg.replace('/', ' / ')} – passt bei "
                                 f"{bestellungen.haendler_name(b['_shop'])} meist nicht zur Bestellung. Ohne passende "
                                 "Bestellung in der Bestellliste gilt deshalb die allgemeine Kategorie.")
        # PayPal-Aufladung zu so einem Kauf (gleiches Konto und gleicher Betrag): dieselbe Kategorie wie der Kauf
        allgemein = [b for b in aus if b.get("_kat_hinweis")]
        for b in aus:
            if (b["uid"] in zuordnung or not b.get("_umbuchung") or b["_kat_quelle"] != "finanzguru" or b.get("_shop")
                    or not bestellungen.AUFLADUNG.search(text_norm(f"{b.get('gegenpartei') or ''} "
                                                                   f"{b.get('zweck') or ''}"))):
                continue
            kauf = next((x for x in allgemein if x["konto"] == b["konto"] and not x.get("_umbuchung")
                         and abs(abs(x["betrag"]) - abs(b["betrag"])) < 0.005
                         and abs(tage(x["datum"], b["datum"])) <= bestellungen.FENSTER_PAAR), None)
            if kauf:
                _kategorie_setzen(b, {"haupt": kauf["_haupt"], "unter": kauf["_unter"], "quelle": kauf["_kat_quelle"]})
                b["_kat_hinweis"] = kauf["_kat_hinweis"]
    bestell["kategorien"] = kategorien
    bestell["unzuverlaessig"] = unzuv


def google_anwenden(aus: list[dict[str, Any]], google: dict[str, Any]) -> None:
    """Google-Buchungen mit den Belegen aus dem Postfach abgleichen (google.py): was gekauft wurde – für Anzeige, Suche
    und Verträge (je Produkt statt alles „Google Play Store“). Die Kategorie bleibt. ``google``: belege (schon
    zusammengeführt); schreibt zuordnung (Anzahl) zurück."""
    zuordnung = google_belege.zuordnen(aus, google.get("belege") or [])
    for b in aus:
        if google_belege.ist_google(b):
            b["_google_kandidat"] = True
        i = zuordnung.get(b["uid"])
        if not i:
            continue
        b["_google"] = i
        b["_google_kandidat"] = True
        if not b.get("_umbuchung"):
            play = i.get("quelle") == "play" or i.get("haendler") == "Google Play"
            b["_google_vertrag"] = (i["schluessel"], f"{i['produkt']} ({'Google Play' if play else 'Google'})")
    google["zuordnung"] = len(zuordnung)


def einkaeufe_anwenden(aus: list[dict[str, Any]], einkauf: dict[str, Any]) -> None:
    """Kassenzettel aus peBs Einkäufe (einkaeufe.py): Bon der Kartenzahlung zuordnen und die Buchung für die Auswertung
    nach den Kategorien der Artikel aufteilen (Teile werden an ``aus`` angehängt). ``einkauf``: bons (frisch oder None)
    und alt (letzte Zuordnung, falls peBs Einkäufe gerade nicht antwortet); schreibt neu zurück. Eine eigene Kategorie
    der Buchung geht vor – dann wird nicht aufgeteilt."""
    if einkauf.get("bons") is not None:
        zuordnung = einkaeufe.zuordnen(aus, einkauf["bons"])
    else:
        vorhanden = {b["uid"] for b in aus}
        zuordnung = {u: i for u, i in (einkauf.get("alt") or {}).items() if u in vorhanden and isinstance(i, dict)}
    einkauf["neu"] = zuordnung
    teile_alle: list[dict[str, Any]] = []
    for b in aus:
        bon = zuordnung.get(b["uid"])
        if not bon:
            continue
        info = einkaeufe.bon_kurz(bon)
        b["_einkauf"] = info
        if b["_kat_quelle"] == "eigen":  # eigene Kategorie: Bon nur anzeigen
            info["eigen"] = True
            continue
        teile = einkaeufe.teile_berechnen(b["betrag"], bon.get("aufteilung") or [], bon.get("summe"),
                                          f"{b['_haupt']}/{b['_unter']}")
        info["teile"] = teile
        if not teile:
            continue
        b["_analyse"] = False  # für die Auswertung zählen die Teile
        b["_bon_aufgeteilt"] = True
        for nr, t in enumerate(teile, start=1):
            haupt, _, unter = t["kategorie"].partition("/")
            teil = dict(b)
            teil.update(uid=f"{b['uid']}{einkaeufe.TEIL_TRENNER}{nr}", betrag=t["betrag"], split="Teilbuchung",
                        _analyse=True, _echt=False, _bon_aufgeteilt=False, _einkauf=None,
                        _bon_teil={"von": b["uid"], "nr": nr, "anzahl": len(teile), "bon": bon["id"],
                                   "haendler": bon.get("haendler") or ""})
            _kategorie_setzen(teil, {"haupt": haupt, "unter": unter or haupt, "quelle": "kassenzettel"})
            teile_alle.append(teil)
    aus.extend(teile_alle)


def bestell_uebersicht(buchungen: list[dict[str, Any]], bestell: dict[str, Any], anpassungen: dict[str, Any],
                       stand: str) -> dict[str, Any]:
    """Für die Karte (Tab „Kategorien“): wie viele Buchungen von Amazon & Co. zugeordnet sind und die Zuordnung
    der Warengruppen zu Kategorien."""
    shop = [b for b in buchungen if b.get("_shop")]
    mit = [b for b in buchungen if b.get("_bestellung")]  # auch PayPal-Aufladungen ohne Händlernamen
    ohne = [b for b in shop if not b.get("_bestellung") and not b.get("_umbuchung")]
    vorhanden: dict[str, dict[str, Any]] = {}
    for b in mit:
        g = b["_bestellung"].get("warengruppe")
        if b.get("_umbuchung") or not g:
            continue
        v = vorhanden.setdefault(g, {"anzahl": 0, "summe": 0.0})
        v["anzahl"] += 1
        v["summe"] += -b["betrag"]
    seit = plus_tage(stand, -365)
    return {
        "frisch": bestell.get("zeilen") is not None,
        "zeilen": len(bestell.get("zeilen") or []),
        "quelle": bestell.get("quelle"), "zeit": bestell.get("zeit"),
        "buchungen": len(shop), "zugeordnet": sum(1 for b in mit if not b.get("_umbuchung")),
        "umbuchungen": sum(1 for b in mit if b.get("_umbuchung")),
        "mit_kategorie": sum(1 for b in mit if b["_kat_quelle"] == "bestellung"),
        "ohne": len(ohne), "ohne_12m": sum(1 for b in ohne if b["datum"] >= seit),
        "allgemein": sum(1 for b in shop if b.get("_kat_hinweis")),
        "haendler": sorted({bestellungen.haendler_name(b["_shop"]) for b in shop}),
        "warengruppen": bestellungen.warengruppen_tabelle(anpassungen.get("warengruppen"), vorhanden),
        "unzuverlaessig": [{"haendler": bestellungen.haendler_name(h), "kategorie": k, **v}
                           for (h, k), v in (bestell.get("unzuverlaessig") or {}).items()],
    }


def vorbereiten(liste: list[dict[str, Any]], anpassungen: dict[str, Any],
                bestell: dict[str, Any] | None = None, google: dict[str, Any] | None = None,
                einkauf: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Kopien der Buchungen mit den abgeleiteten Feldern (_…); der Speicher bleibt unverändert.
    ``bestell``: Abgleich mit peBs Bestellliste (siehe bestellungen_anwenden), None = ohne.
    ``google``: Belege aus dem Postfach (siehe google_anwenden), None = ohne.
    ``einkauf``: Kassenzettel aus peBs Einkäufe (siehe einkaeufe_anwenden), None = ohne."""
    regeln = anpassungen.get("regeln") or []
    eigene_buchungen = anpassungen.get("buchungen") or {}
    # Eigene Namen „für alle Buchungen von …“: Gegenpartei → Name (der Name einer einzelnen Buchung geht vor)
    namen = {s: r["name"] for r in anpassungen.get("namen") or []
             if r.get("name") and (s := gegenpartei_schluessel(r.get("gegenpartei")))}
    eigene_konten = {b.get("konto_kennung") for b in liste if b.get("konto_kennung")}
    kontonamen = {b["konto"] for b in liste}
    eigene_namen = {n for n in (name_norm(konto_name_rein(k), 6) for k in kontonamen) if len(n) >= 6}
    # Werden Bargeld-Konten in Finanzguru geführt, ist eine Abhebung nur ein Übertrag in die Geldbörse
    bargeld_konten = {k for k in kontonamen if konto_typ(k) == "Bargeld"}
    aus = []
    for roh in liste:
        b = dict(roh)
        anp = eigene_buchungen.get(b["uid"]) or {}
        kat = einordnen(b, regeln, anp)
        b["_haupt"], b["_unter"], b["_kat_quelle"] = kat["haupt"], kat["unter"], kat["quelle"]
        b["_bargeld"] = ist_bargeld(b)
        if "umbuchung" in anp:
            b["_umbuchung"] = bool(anp.get("umbuchung"))
            b["_umbuchung_eigen"] = True  # eigene Angabe: paare.py ändert daran nichts
        else:
            b["_umbuchung"] = ist_umbuchung(b, eigene_konten, eigene_namen) or bool(bargeld_konten) and (
                (b["_bargeld"] and b["konto"] not in bargeld_konten)
                or (b["konto"] in bargeld_konten and b["betrag"] > 0 and kat["quelle"] != "eigen"
                    and not re.search(r"einnahm|einkommen|gehalt|lohn", kat["haupt"].lower())))
        b["_sparen"] = ist_sparen(kat, b)
        b["_gebuehr"] = ist_gebuehr(b) or kat["haupt"] == "Bankgebühren"
        b["_gebuehr_betrag"] = gebuehr_betrag(b) if b["_gebuehr"] or b["_bargeld"] else 0.0
        b["_ruecklastschrift"] = ist_ruecklastschrift(b)
        b["_steuer"] = steuer_art(b) if b["betrag"] < 0 else None
        b["_name"] = anzeigename(b)
        b["_haendler"] = haendler(b)
        b["_analyse"] = fuer_analyse(b)
        b["_echt"] = echt(b)
        if anp.get("notiz"):
            b["_notiz"] = anp["notiz"]
        if anp.get("belege"):  # Rechnungen aus dem peBs Assistenten u. ä. – nur zur Anzeige und Suche
            b["_belege"] = [dict(x) for x in anp["belege"]]
        # Eigener Name nur für die Anzeige der Buchung – Verträge und Händler rechnen mit dem Original weiter
        if anp.get("name"):
            b["_name_eigen"], b["_name_quelle"] = anp["name"], "buchung"
        elif namen and (n := namen.get(gegenpartei_schluessel(b.get("gegenpartei")))):
            b["_name_eigen"], b["_name_quelle"] = n, "alle"
        aus.append(b)
    sammelmandate_markieren(aus)
    # PayPal: Abbuchung bei Karte bzw. Bank zur Zahlung im PayPal-Konto, die Finanzguru nicht als Umbuchung markiert
    # hat – vor Bestellungen und Google-Belegen, damit sie die Abbuchung als Umbuchung derselben Zahlung sehen
    # (ab 1.38.0 vorher: Abbuchungen über das Mandat eines anderen PayPal-Kontos, z. B. des Partners, gehören nie dazu)
    paare.fremde_mandate(aus, anpassungen.get("paypal_konten"))
    paare.erkennen(aus)
    # ab 1.29.0: Abbuchung von PayPal, die Finanzguru als Umbuchung führt, ohne Zahlung im PayPal-Konto (dort nur die
    # Aufladung) – der einzige Beleg des Einkaufs, zählt als Ausgabe; vor Bestellungen und Google wie eine echte Zahlung
    paare.ausgaben_ohne_zahlung(aus)
    if bestell is not None:
        bestellungen_anwenden(aus, anpassungen, bestell)
    if google is not None:
        google_anwenden(aus, google)
    # Abbuchungen zu Zahlungen an Google im PayPal-Konto: laut Beleg, ohne Beleg nur mit engem Abstand
    paare.google_paare(aus)
    # ab 1.27.0: Empfänger einer Abbuchung durch PayPal ist das PayPal-Konto (der Händler bekommt es von dort)
    paare.empfaenger_setzen(aus)
    # ab 1.28.0: Lastschrift von PayPal ohne Zahlung im PayPal-Konto → für Verträge der Händler aus dem PayPal-Konto
    paare.haendler_angleichen(aus)
    if einkauf is not None:  # zuletzt: die Teile übernehmen die fertig eingeordnete Buchung
        einkaeufe_anwenden(aus, einkauf)
    return aus


def sammelmandate_markieren(buchungen: list[dict[str, Any]]) -> None:
    """Ab 1.28.0: ``_sammelmandat`` für Lastschriften über das SEPA-Mandat von PayPal, das für alle Einkäufe mit PayPal
    gilt: „PayPal“ im Text – oder dasselbe Mandat wie solche Lastschriften (Finanzguru nennt bei PayPal den Händler, der
    Text heißt dann oft nur „…/. HÄNDLER, Ihr Einkauf bei HÄNDLER“). So ein Mandat kennzeichnet keinen Vertrag: Die
    Erkennung gruppiert dort nach Händler (vertraege._mandat). Viele Namen unter einem Mandat genügen nicht – ein
    Versicherer zieht alle Verträge über ein Mandat ein, und Finanzguru nennt sie oft je Vertrag verschieden."""
    paypal = {(str(b["glaeubiger"]), str(b["mandat"])) for b in buchungen
              if b.get("mandat") and b.get("glaeubiger") and paare.ist_paypal_abbuchung(b)}
    for b in buchungen:
        b["_sammelmandat"] = bool(b.get("mandat")) and (
            paare.ist_paypal_abbuchung(b) or (str(b.get("glaeubiger")), str(b.get("mandat"))) in paypal)


def abbuchungskonten(liste: list[dict[str, Any]], bank: list[dict[str, Any]]) -> None:
    """Ab 1.28.0: Verträge im PayPal-Konto bekommen ``abbuchung_konto`` – von welchem Konto PayPal zuletzt abgebucht
    hat (paare.abbuchung_konto). Die Prognose des Girokontos rechnet sie dort ein, die Karte zeigt „bezahlt über …“."""
    je_uid = {b["uid"]: b for b in bank}
    for v in liste:
        if konto_typ(str(v.get("konto") or "")) != "PayPal":
            continue
        if konto := paare.abbuchung_konto([je_uid[u] for u in v["uids"] if u in je_uid]):
            v["abbuchung_konto"] = konto


def berechnen(bestand: dict[str, dict[str, Any]], kontext: dict[str, Any]) -> dict[str, Any]:
    """kontext: heute, stand (neuester Export), anpassungen, antworten, bekannte_vertraege, puffer, ablage."""
    heute = kontext["heute"]
    alle = aktiv(bestand)
    anpassungen = kontext.get("anpassungen") or {}
    stand = kontext.get("stand") or (alle[-1]["datum"] if alle else heute)
    if alle and alle[-1]["datum"] > stand:
        stand = alle[-1]["datum"]
    bestell = kontext.get("bestellungen")
    # Google-Belege aus dem Postfach: Play- und PayPal-Beleg derselben Zahlung zusammenführen, dann zuordnen
    google = None
    if kontext.get("google") is not None:
        google = {"belege": google_belege.zusammenfuehren(kontext["google"].get("belege") or [])}
    einkauf = None
    if kontext.get("einkaeufe") is not None:
        einkauf = dict(kontext["einkaeufe"])
    buchungen = vorbereiten(alle, anpassungen, bestell, google, einkauf)
    # ab 1.40.0: PayPal-Belege aus dem Postfach – wofür die Zahlung war (nur Anzeige und Suche, nach allen anderen)
    # ab 1.41.0 dazu die Belege von GitHub (haendler_belege.py), aus demselben Abruf
    mails = kontext.get("paypal") or []
    pp = [x for x in mails if x.get("art") != haendler_belege.ART]
    paypal = paypal_belege.anwenden(buchungen, pp) if pp else None
    haendler_belege.anwenden(buchungen, [x for x in mails if x.get("art") == haendler_belege.ART])
    k = {"stand": stand, "heute": heute}

    # Verträge (Bank-Sicht). Ab 1.28.0 ohne die Gegenbuchungen von Zahlungen mit PayPal (paare.spiegel): Den Vertrag
    # trägt die Zahlung beim Händler im PayPal-Konto – sonst wurde aus jedem Abo über PayPal ein zweiter Vertrag beim
    # Girokonto mit eigenen „nächsten Zahlungen“.
    bank = [b for b in buchungen if b["_echt"] and not paare.spiegel(b)]
    liste = vertraege.erkennen(bank, k)
    abbuchungskonten(liste, bank)
    bekannt = vertraege.ids_vergeben(liste, kontext.get("bekannte_vertraege") or {}, stand)
    vertraege.anpassen(liste, anpassungen.get("vertraege") or {}, stand)
    nach_uid: dict[str, dict[str, Any]] = {}
    for v in liste:
        if v.get("ignoriert"):
            continue
        for u in v["uids"]:
            nach_uid[u] = v
    for b in buchungen:
        v = nach_uid.get(b["uid"]) or nach_uid.get(b.get("original_id") and f"fg:{b['original_id']}") or \
            nach_uid.get((b.get("_bon_teil") or {}).get("von"))
        if v:
            b["_vertrag"], b["_vertrag_name"] = v["id"], v["name"]

    zweck.setzen(buchungen)  # ab 1.43.0: wofür war die Buchung – nach Belegen, Kategorien und Verträgen

    # Auswertungen
    s = salden(buchungen)
    konten = auswertung.konten(buchungen, s, stand)
    gs = auswertung.gesamtsaldo(s, stand, konten)
    monate = auswertung.monate(buchungen, stand)
    kat = auswertung.kategorien(buchungen, stand)
    zus = vertraege.zusammenfassung(liste)
    prog = auswertung.prognose(s, konten, liste, buchungen, stand)
    kalender = auswertung.kalender_termine(liste, stand, heute)

    # Prüfungen und Hinweise
    puffer = float(kontext.get("puffer") or 0)
    hinweise = (pruefungen.export_alt(kontext.get("stand"), heute, kontext.get("ablage") or "")
                + pruefungen.ruecklastschriften(buchungen, stand)
                + pruefungen.vertragshinweise(liste, stand)
                + pruefungen.doppelte(buchungen, stand)
                + pruefungen.luecken(s, stand)
                + pruefungen.konto_hinweise(konten, monate, puffer, stand, prog)
                + pruefungen.gebuehren(buchungen, stand)
                + pruefungen.ausreisser(kat, buchungen, stand)
                + pruefungen.zweck_unklar(buchungen, stand))
    pruefungen.antworten_anwenden(hinweise, kontext.get("antworten") or {}, heute)
    hinweise = pruefungen.sortieren(hinweise)
    # peBs-Verbund (ab 1.32.0): Angaben unter dem Hinweis (Deutung, wessen Konto) und Bezüge für die Zentrale
    verbund.vertrag_extras(liste, buchungen, bestell.get("ab_neu") if bestell is not None else None)
    verbund.hinweis_bezuege(hinweise, liste, buchungen)

    # Kennzahlen
    laufend = monate[-1] if monate else {}
    vormonat = monate[-2] if len(monate) >= 2 else {}
    voll = [m for m in monate if not m.get("laufend")][-12:]
    ein12 = sum(m["einnahmen"] for m in voll)
    aus12 = sum(m["ausgaben"] for m in voll)
    schnitt_aus = auswertung.schnitt_monate(monate, "ausgaben")
    ab = max(stand, heute)
    laufend_ids = {v["id"] for v in liste if v["status"] == "aktiv" and not v.get("umbuchung")}
    naechste_ab = next((t for t in kalender if t["datum"] >= ab and t["richtung"] == "ausgabe"
                        and t["vertrag"] in laufend_ids), None)
    naechste_ein = next((t for t in kalender if t["datum"] >= ab and t["richtung"] == "einnahme"
                         and t["vertrag"] in laufend_ids), None)
    abos = [v for v in liste if v["status"] != "beendet" and vertraege.ohne_interne(v) and v["richtung"] == "ausgabe"
            and pruefungen.ABO_KATEGORIEN.search(f"{v['kategorie']} {v['unterkategorie']}".lower())]
    kennzahlen = {
        "stand": stand, "heute": heute, "export_alter_tage": tage(kontext.get("stand") or stand, heute),
        "buchungen": len(alle), "konten": len(konten), "von": alle[0]["datum"] if alle else None,
        "bis": alle[-1]["datum"] if alle else None,
        "kontostand_gesamt": gs.get("summe"), "liquide": gs.get("liquide"),
        "einnahmen_monat": laufend.get("einnahmen"), "ausgaben_monat": laufend.get("ausgaben"),
        "sparen_monat": laufend.get("sparen"),
        "einnahmen_vormonat": vormonat.get("einnahmen"), "ausgaben_vormonat": vormonat.get("ausgaben"),
        "netto_vormonat": vormonat.get("netto"), "sparquote_vormonat": vormonat.get("sparquote"),
        "schnitt_einnahmen": auswertung.schnitt_monate(monate, "einnahmen"), "schnitt_ausgaben": schnitt_aus,
        "schnitt_sparen": auswertung.schnitt_monate(monate, "sparen"),
        "median_variabel": auswertung.median_monate(monate, "variabel"),
        "sparquote_12m": round((ein12 - aus12) / ein12, 3) if ein12 > 0 else None,
        "fixkosten_monat": zus["fixkosten_monat"], "fixkosten_jahr": zus["fixkosten_jahr"],
        "fixe_einnahmen_monat": zus["fixe_einnahmen_monat"], "sparraten_monat": zus["sparraten_monat"],
        "frei_verfuegbar": r2(zus["fixe_einnahmen_monat"] - zus["fixkosten_monat"] - zus["sparraten_monat"]),
        "vertraege_aktiv": zus["aktiv"], "vertraege_ueberfaellig": zus["ueberfaellig"],
        "abos_anzahl": len(abos), "abos_jahr": r2(sum(v["jahresbetrag"] for v in abos)),
        "naechste_abbuchung": naechste_ab, "naechste_gutschrift": naechste_ein,
        "hinweise_offen": sum(1 for h in hinweise if h.get("offen")),
        "hinweise_hoch": sum(1 for h in hinweise if h.get("offen") and h["schwere"] == "hoch"),
        "liquiditaet_monate": round(gs["liquide"] / schnitt_aus, 1) if gs.get("liquide") is not None and schnitt_aus
        else None,
        "prognose_tief": prog["tiefpunkt"] if prog else None,
    }

    ausgabe_vertraege = []
    for v in sorted(liste, key=lambda v: (v["status"] == "beendet", v["richtung"] != "ausgabe", -v["jahresbetrag"])):
        if v["status"] == "beendet" and tage(v["letzte"], stand) > 730:
            continue
        ausgabe_vertraege.append({kk: vv for kk, vv in v.items()
                                  if kk not in ("uids", "schluessel") and not kk.startswith("_")})
    kategorien_namen = sorted({f"{b['_haupt']}/{b['_unter']}" for b in buchungen})
    return {
        "kennzahlen": kennzahlen,
        "konten": konten,
        "gesamtsaldo": gs,
        "monate": monate,
        "jahre": auswertung.jahre(buchungen),
        "kategorien": kat,
        "kategorien_namen": kategorien_namen,
        # Vorschläge für den Filter „Empfänger“ (Karte, Eigener Zeitraum; ab 1.30.0)
        "empfaenger_namen": empfaenger_namen(buchungen),
        "haendler": auswertung.haendler(buchungen, stand),
        "muster": auswertung.muster(buchungen, stand),
        "monatsverlauf": auswertung.monatsverlauf(buchungen, stand),
        "prognose": prog,
        "vertraege": ausgabe_vertraege,
        "vertraege_zusammenfassung": zus,
        "termine": [t for t in kalender if t["datum"] <= plus_tage(ab, 62)],
        "kalender": kalender,
        "hinweise": hinweise,
        "pruefungen": {
            "luecken": [lu for x in s.values() for lu in x.get("luecken") or []][-30:],
            "abgleich": pruefungen.finanzguru_abgleich(liste),
            "entfernt": sum(1 for b in bestand.values() if b.get("entfernt")),
            "ohne_kontostand": [k["name"] for k in konten if k.get("kontostand") is None],
            "kategorie_quellen": _zaehlen(b["_kat_quelle"] for b in buchungen),
            "paypal_paare": paare.uebersicht(buchungen),
            "zweck": zweck.uebersicht(buchungen, stand),
        },
        "steuer": auswertung.steuer(buchungen, stand),
        "erstattungen": auswertung.erstattungen(buchungen, stand),
        "auszuege": auszuege_liste(buchungen),
        "quellen": wissen.QUELLEN,
        "bestellungen": bestell_uebersicht(buchungen, bestell, anpassungen, stand) if bestell is not None else None,
        "google": google_belege.uebersicht(buchungen, google["belege"], stand) if google is not None else None,
        "paypal": paypal,
        "einkaeufe": {"zuordnung": einkaeufe.zuordnung_fuer_einkaeufe(buchungen, einkauf.get("neu") or {}),
                      **einkaeufe.uebersicht(buchungen, einkauf.get("bons") or list((einkauf.get("alt") or {}).values()),
                                             einkauf.get("neu") or {}, stand),
                      "frisch": einkauf.get("bons") is not None, "zeit": einkauf.get("zeit")}
        if einkauf is not None else None,
        "_einkauf_zuordnung": einkauf.get("neu") if einkauf is not None else None,
        "_bekannte_vertraege": bekannt,
        "_bestell_zuordnung": bestell.get("neu") if bestell is not None else None,
        "_bestell_unbekannt": bestell.get("unbekannt_neu") if bestell is not None else None,
        "_bestell_ab": bestell.get("ab_neu") if bestell is not None else None,
        "_buchungen": buchungen,
    }


def _zaehlen(werte: Any) -> dict[str, int]:
    aus: dict[str, int] = {}
    for w in werte:
        aus[w] = aus.get(w, 0) + 1
    return aus
