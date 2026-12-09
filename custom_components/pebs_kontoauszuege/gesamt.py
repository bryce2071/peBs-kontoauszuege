"""Alles zusammen: Buchungen einordnen, Verträge erkennen, auswerten, prüfen. Ohne Home Assistant testbar."""

from __future__ import annotations

import re
from typing import Any

from . import auswertung, pruefungen, vertraege, wissen
from .buchungen import aktiv, auszuege_liste, echt, fuer_analyse, salden
from .hilfen import name_norm, plus_tage, r2, tage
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


def vorbereiten(liste: list[dict[str, Any]], anpassungen: dict[str, Any]) -> list[dict[str, Any]]:
    """Kopien der Buchungen mit den abgeleiteten Feldern (_…); der Speicher bleibt unverändert."""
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
    return aus


def berechnen(bestand: dict[str, dict[str, Any]], kontext: dict[str, Any]) -> dict[str, Any]:
    """kontext: heute, stand (neuester Export), anpassungen, antworten, bekannte_vertraege, puffer, ablage."""
    heute = kontext["heute"]
    alle = aktiv(bestand)
    anpassungen = kontext.get("anpassungen") or {}
    stand = kontext.get("stand") or (alle[-1]["datum"] if alle else heute)
    if alle and alle[-1]["datum"] > stand:
        stand = alle[-1]["datum"]
    buchungen = vorbereiten(alle, anpassungen)
    k = {"stand": stand, "heute": heute}

    # Verträge (Bank-Sicht)
    bank = [b for b in buchungen if b["_echt"]]
    liste = vertraege.erkennen(bank, k)
    bekannt = vertraege.ids_vergeben(liste, kontext.get("bekannte_vertraege") or {}, stand)
    vertraege.anpassen(liste, anpassungen.get("vertraege") or {})
    nach_uid: dict[str, dict[str, Any]] = {}
    for v in liste:
        if v.get("ignoriert"):
            continue
        for u in v["uids"]:
            nach_uid[u] = v
    for b in buchungen:
        v = nach_uid.get(b["uid"]) or nach_uid.get(b.get("original_id") and f"fg:{b['original_id']}")
        if v:
            b["_vertrag"], b["_vertrag_name"] = v["id"], v["name"]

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
                + pruefungen.ausreisser(kat, buchungen, stand))
    pruefungen.antworten_anwenden(hinweise, kontext.get("antworten") or {}, heute)
    hinweise = pruefungen.sortieren(hinweise)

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
        ausgabe_vertraege.append({kk: vv for kk, vv in v.items() if kk not in ("uids", "_familie", "schluessel")})
    kategorien_namen = sorted({f"{b['_haupt']}/{b['_unter']}" for b in buchungen})
    return {
        "kennzahlen": kennzahlen,
        "konten": konten,
        "gesamtsaldo": gs,
        "monate": monate,
        "jahre": auswertung.jahre(buchungen),
        "kategorien": kat,
        "kategorien_namen": kategorien_namen,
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
        },
        "steuer": auswertung.steuer(buchungen, stand),
        "erstattungen": auswertung.erstattungen(buchungen, stand),
        "auszuege": auszuege_liste(buchungen),
        "quellen": wissen.QUELLEN,
        "_bekannte_vertraege": bekannt,
        "_buchungen": buchungen,
    }


def _zaehlen(werte: Any) -> dict[str, int]:
    aus: dict[str, int] = {}
    for w in werte:
        aus[w] = aus.get(w, 0) + 1
    return aus
