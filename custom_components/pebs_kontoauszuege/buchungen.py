"""Buchungen dauerhaft halten: zusammenführen (ohne Doppelte), suchen, Monatsauszüge, Kontostand-Verlauf."""

from __future__ import annotations

import datetime as dt
import math
import re
from collections import Counter
from typing import Any

from .finanzguru import ohne_iban
from . import zweck
from .hilfen import kurz_id, monat, monate_zwischen, r2, text_norm
from .verbund import deutung

# Felder, die eine Buchung im Speicher hat (alles andere aus dem Export wird nicht gespeichert)
FELDER = ("datum", "betrag", "konto", "kontostand", "gegenpartei", "zweck", "glaeubiger", "haupt", "unter", "vertrag",
          "turnus", "vertrag_id", "umbuchung", "umsatzart", "split", "id", "original_id", "mandat", "eref", "waehrung",
          "ausgeschlossen", "analyse_betrag", "analyse_art", "tags", "notiz", "gegen_kennung", "konto_kennung")
# Ändert Finanzguru diese Felder (z. B. neue Kategorie), wird die gespeicherte Buchung angepasst
VERAENDERLICH = ("kontostand", "haupt", "unter", "vertrag", "turnus", "vertrag_id", "umbuchung", "umsatzart", "split",
                 "ausgeschlossen", "analyse_betrag", "analyse_art", "tags", "notiz", "gegenpartei", "zweck")


def konto_schluessel(b: dict[str, Any]) -> str:
    return b.get("konto_kennung") or text_norm(b.get("konto"))


def uid_fuer(b: dict[str, Any]) -> str:
    """Stabile Kennung: Buchungs-ID aus dem Export, sonst Prüfsumme aus Konto, Tag, Betrag und Text."""
    if b.get("id"):
        return "fg:" + str(b["id"])
    return "h:" + kurz_id(konto_schluessel(b), b["datum"], f"{b['betrag']:.2f}", b.get("gegenpartei"),
                          (b.get("zweck") or "")[:120], laenge=16)


def inhalt(b: dict[str, Any]) -> str:
    """Inhalt einer Buchung ohne Kennung – erkennt dieselbe Buchung, wenn Finanzguru die Buchungs-ID ändert."""
    zweck = re.sub(r"[^a-z]", "", text_norm(b.get("zweck")))[:60]
    return kurz_id(konto_schluessel(b), b["datum"], f"{b['betrag']:.2f}", text_norm(b.get("gegenpartei"))[:40], zweck,
                   laenge=16)


def zusammenfuehren(bestand: dict[str, dict[str, Any]], neu: list[dict[str, Any]], stand: str) -> dict[str, Any]:
    """Neue Buchungen in den Bestand übernehmen; gibt Zahlen zum Import zurück.

    Erkannt wird eine Buchung an der Buchungs-ID, sonst am Inhalt (Konto, Tag, Betrag, Texte) – so bleiben eigene
    Angaben erhalten, auch wenn Finanzguru Kennungen neu vergibt. Buchungen, die im Zeitraum des neuen Exports
    (je Konto) fehlen, werden als entfernt markiert – etwa wenn Finanzguru eine vorgemerkte Buchung ersetzt hat. Sie
    bleiben gespeichert, zählen aber nicht mehr mit.
    """
    gesehen: dict[str, int] = {}
    neue_uids: set[str] = set()
    bereiche: dict[str, list[str]] = {}
    nach_inhalt: dict[str, list[str]] = {}
    for u, alt in sorted(bestand.items(), key=lambda x: bool(x[1].get("entfernt"))):
        nach_inhalt.setdefault(inhalt(alt), []).append(u)
    zahlen = {"neu": 0, "geaendert": 0, "entfernt": 0, "wieder": 0, "gesamt": len(neu)}
    for roh in neu:
        b = {f: roh.get(f) for f in FELDER}
        basis = uid_fuer(b)
        n = gesehen.get(basis, 0) + 1
        gesehen[basis] = n
        uid = basis if n == 1 else f"{basis}#{n}"
        if uid not in bestand or uid in neue_uids:
            frei = [u for u in nach_inhalt.get(inhalt(b), []) if u not in neue_uids]
            if frei:
                uid = frei[0]
        neue_uids.add(uid)
        ks = konto_schluessel(b)
        von_bis = bereiche.setdefault(ks, [b["datum"], b["datum"]])
        von_bis[0] = min(von_bis[0], b["datum"])
        von_bis[1] = max(von_bis[1], b["datum"])
        alt = bestand.get(uid)
        if alt is None:
            bestand[uid] = {**b, "uid": uid, "erstmals": stand}
            zahlen["neu"] += 1
            continue
        if alt.get("entfernt"):
            alt.pop("entfernt", None)
            zahlen["wieder"] += 1
        if any(alt.get(f) != b.get(f) for f in (*VERAENDERLICH, "konto", "id")):
            for f in (*VERAENDERLICH, "konto", "id", "konto_kennung"):
                alt[f] = b.get(f)
            zahlen["geaendert"] += 1
    for uid, b in bestand.items():
        if uid in neue_uids or b.get("entfernt"):
            continue
        von_bis = bereiche.get(konto_schluessel(b))
        if von_bis and von_bis[0] <= b["datum"] <= von_bis[1]:
            b["entfernt"] = stand
            zahlen["entfernt"] += 1
    return zahlen


def aktiv(bestand: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Alle gültigen Buchungen nach Datum."""
    return sorted((b for b in bestand.values() if not b.get("entfernt")), key=lambda b: (b["datum"], b["uid"]))


def echt(b: dict[str, Any]) -> bool:
    """Sicht der Bank: Teile aufgeteilter Buchungen weglassen (das Original zählt)."""
    return b.get("split") not in ("Teilbuchung", "Restbetrag")


def fuer_analyse(b: dict[str, Any]) -> bool:
    """Sicht der Auswertung: statt des aufgeteilten Originals zählen die Teile (mit eigenen Kategorien)."""
    return b.get("split") != "Original"


# ---------------------------------------------------------------- Kontostand

def kette(tag_buchungen: list[dict[str, Any]], start: float | None) -> list[dict[str, Any]]:
    """Buchungen eines Tages in die Reihenfolge bringen, in der die Kontostände aufeinander folgen."""
    rest = [b for b in tag_buchungen]
    if start is None or not all(b.get("kontostand") is not None for b in rest):
        return rest
    aus: list[dict[str, Any]] = []
    aktuell = start
    while rest:
        treffer = next((b for b in rest if abs(b["kontostand"] - b["betrag"] - aktuell) < 0.005), None)
        if treffer is None:
            aus.extend(rest)
            break
        aus.append(treffer)
        rest.remove(treffer)
        aktuell = treffer["kontostand"]
    return aus


def salden(buchungen: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Je Konto: Tagesendstände {Tag: Stand} aus der Spalte „Kontostand“, dazu Lücken in der Kette.

    Eine Lücke heißt: Der Stand vor einer Buchung passt zu keinem Stand danach – im Export fehlen Buchungen.
    """
    je: dict[str, list[dict[str, Any]]] = {}
    for b in buchungen:
        if echt(b) and b.get("kontostand") is not None:
            je.setdefault(b["konto"], []).append(b)
    aus: dict[str, dict[str, Any]] = {}
    for konto, liste in je.items():
        liste.sort(key=lambda b: b["datum"])
        tage: dict[str, float] = {}
        luecken: list[dict[str, Any]] = []
        nach_tag: dict[str, list[dict[str, Any]]] = {}
        for b in liste:
            nach_tag.setdefault(b["datum"], []).append(b)
        stand: float | None = None
        for t in sorted(nach_tag):
            gruppe = nach_tag[t]
            summe = round(sum(b["betrag"] for b in gruppe), 2)
            if stand is None:
                # erster Tag: Ende = der Stand, von dem aus die Summe des Tages aufgeht
                kandidaten = [b["kontostand"] for b in gruppe]
                ende = next((k for k in kandidaten if any(abs(k - summe - (x["kontostand"] - x["betrag"])) < 0.005
                                                          for x in gruppe)), kandidaten[-1])
            else:
                erwartet = round(stand + summe, 2)
                ende = next((b["kontostand"] for b in gruppe if abs(b["kontostand"] - erwartet) < 0.005), None)
                if ende is None:
                    geordnet = kette(gruppe, stand)
                    ende = geordnet[-1]["kontostand"]
                    differenz = round(ende - erwartet, 2)
                    if abs(differenz) >= 0.01:
                        luecken.append({"konto": konto, "nach": max(tage) if tage else t, "bis": t,
                                        "differenz": differenz})
            tage[t] = round(ende, 2)
            stand = tage[t]
        aus[konto] = {"tage": tage, "luecken": luecken, "letzter": (max(tage), tage[max(tage)]) if tage else None}
    return aus


def verlauf(tage: dict[str, float], von: str, bis: str, schritt: int = 1) -> list[list[Any]]:
    """Tagesendstände lückenlos (der letzte bekannte Stand gilt weiter), optional jeden n-ten Tag."""
    if not tage:
        return []
    erster = min(tage)
    d = max(dt.date.fromisoformat(von), dt.date.fromisoformat(erster))
    ende = dt.date.fromisoformat(bis)
    aus: list[list[Any]] = []
    stand = None
    sortiert = sorted(tage)
    i = 0
    vorher = [t for t in sortiert if t < d.isoformat()]
    if vorher:
        stand = tage[vorher[-1]]
        i = len(vorher)
    n = (d - dt.date.fromisoformat(von)).days  # alle Reihen auf denselben Starttag ausrichten
    while d <= ende:
        iso = d.isoformat()
        while i < len(sortiert) and sortiert[i] <= iso:
            stand = tage[sortiert[i]]
            i += 1
        if stand is not None and (n % schritt == 0 or d == ende):
            aus.append([iso, stand])
        d += dt.timedelta(days=1)
        n += 1
    return aus


# ---------------------------------------------------------------- Suche und Auszug

# Kurze Suchwörter (bis zu so vielen Zeichen, ohne Ziffern) finden nur Wortanfänge: „ruck“ findet die App „Ruck“ und
# „Ruckwerk“, aber nicht den Ort „Bruckheim“ im Verwendungszweck einer Kartenzahlung. Längere Wörter finden auch Teile
# zusammengesetzter Wörter („versicherung“ in „Hausratversicherung“), Wörter mit Ziffern (Beträge, Nummern) alles.
# Ein * davor („*zins“) sucht auch ein kurzes Wort mitten im Wort.
KURZ_WORT = 4
_KEIN_BUCHSTABE_DAVOR = r"(?<![^\W\d_])"  # Ziffern und Zeichen trennen – Kartenzahlungen kleben Wörter an Nummern


def suchwoerter(suche: Any) -> list[tuple[bool, str, re.Pattern[str] | None]]:
    """Suchtext → je Wort (ausschließen?, Wort, Muster nur für Wortanfänge – None: überall im Text)."""
    aus: list[tuple[bool, str, re.Pattern[str] | None]] = []
    for w in text_norm(suche).replace(".", ",").split():
        nicht = w.startswith("-") and len(w) > 1  # -wort schließt aus
        if nicht:
            w = w[1:]
        ueberall = w.startswith("*")
        w = w.lstrip("*")
        if not w:
            continue
        muster = None
        if not ueberall and len(w) <= KURZ_WORT and not any(z.isdigit() for z in w):
            # am Wortanfang, Leerzeichen dazwischen erlaubt (wie die Suche ohne Leerzeichen bei langen Wörtern)
            muster = re.compile(_KEIN_BUCHSTABE_DAVOR + r"\s*".join(map(re.escape, w)))
        aus.append((nicht, w, muster))
    return aus


def _woerter_passen(text: str, woerter: list[tuple[bool, str, re.Pattern[str] | None]]) -> bool:
    """Alle Suchwörter im Text (ausgeschlossene nicht); lange Wörter auch ohne Leerzeichen."""
    kompakt = None  # ohne Leerzeichen: „imbissmuster“ findet „Imbiss Muster“
    for nicht, w, muster in woerter:
        if muster is not None:
            drin = muster.search(text) is not None
        elif w in text:
            drin = True
        else:
            kompakt = text.replace(" ", "") if kompakt is None else kompakt
            drin = w in kompakt
        if drin == nicht:
            return False
    return True


# Filter „Empfänger“ (ab 1.30.0, Karte: „Eigener Zeitraum“): sucht nur in den Namen einer Buchung – nicht im
# Verwendungszweck, dafür ist die Suche da. Bei Gutschriften ist es der Absender.
_EMPFAENGER_FELDER = ("gegenpartei", "_name_eigen", "_name", "_empfaenger", "_paypal_fuer")
EMPFAENGER_NAMEN_MAX = 600  # Vorschläge im Feld „Empfänger“ der Karte, häufigste zuerst


def empfaenger_text(b: dict[str, Any]) -> str:
    """Gegenpartei, eigener Name, Anzeigename (bei PayPal mit dem Händler) und bei Abbuchungen für PayPal Empfänger und
    Händler – so normalisiert wie die Suchwörter."""
    return text_norm(" ".join(str(b.get(k) or "") for k in _EMPFAENGER_FELDER)).replace(".", ",")


def empfaenger_namen(buchungen: list[dict[str, Any]], anzahl: int = EMPFAENGER_NAMEN_MAX) -> list[str]:
    """Namen für die Vorschläge im Feld „Empfänger“: eigener Name bzw. Anzeigename, je Name die häufigste Schreibweise,
    die häufigsten Namen zuerst. Teile eines Kassenzettels zählen nicht extra."""
    haeufig: Counter[str] = Counter()
    schreibweisen: dict[str, Counter[str]] = {}
    for b in buchungen:
        if b.get("_bon_teil"):
            continue
        name = re.sub(r"\s+", " ", str(b.get("_name_eigen") or b.get("_name") or "")).strip()
        if not name or name == "Unbekannt":
            continue
        schluessel = text_norm(name)
        haeufig[schluessel] += 1
        schreibweisen.setdefault(schluessel, Counter())[name] += 1
    return [schreibweisen[k].most_common(1)[0][0] for k, _ in sorted(haeufig.items(), key=lambda x: (-x[1], x[0]))
            [:anzahl]]


def _passt(b: dict[str, Any], f: dict[str, Any], woerter: list[tuple[bool, str, re.Pattern[str] | None]],
           empfaenger: list[tuple[bool, str, re.Pattern[str] | None]] | None = None) -> bool:
    if f.get("ids") is not None and b["uid"] not in f["ids"]:  # nur diese Buchungen (leere Liste: keine)
        return False
    # auswertung: nur was in die Auswertung zählt (wie auswertung.fluss) – ohne Umbuchungen, bei aufgeteilten
    # Buchungen die Teile statt des Originals; so ergibt die Liste dieselbe Summe wie Kategorien und Hinweise
    if f.get("auswertung") and (b.get("_umbuchung") or not b.get("_analyse", True)):
        return False
    # Teile einer nach dem Kassenzettel aufgeteilten Buchung (ab 1.26.0): in der Sicht der Auswertung und beim Filter
    # nach Kategorie (dann ohne die aufgeteilte Buchung) – sonst steht die Buchung selbst mit ihrem Bon da; mit ids
    # genau die genannten
    if f.get("ids") is None and not f.get("auswertung"):
        if b.get("_bon_teil") and not f.get("kategorie"):
            return False
        if b.get("_bon_aufgeteilt") and f.get("kategorie"):
            return False
    if f.get("einkauf") == "mit" and not b.get("_einkauf") or f.get("einkauf") == "teile" and not b.get("_bon_teil"):
        return False
    if f.get("konto") and b["konto"] != f["konto"]:
        return False
    if f.get("von") and b["datum"] < f["von"]:
        return False
    if f.get("bis") and b["datum"] > f["bis"]:
        return False
    richtung = f.get("richtung")
    if richtung == "ein" and b["betrag"] <= 0 or richtung == "aus" and b["betrag"] >= 0:
        return False
    betrag = abs(b["betrag"])
    if f.get("min") is not None and betrag < float(f["min"]):
        return False
    if f.get("max") is not None and betrag > float(f["max"]):
        return False
    if f.get("kategorie"):
        haupt, _, unter = str(f["kategorie"]).partition("/")
        if b.get("_haupt") != haupt or unter and b.get("_unter") != unter:
            return False
    if f.get("vertrag") and b.get("_vertrag") != f["vertrag"]:
        return False
    if f.get("vertraege") is not None and b.get("_vertrag") not in f["vertraege"]:  # Zahlungen mehrerer Verträge
        return False
    # gebuehren: Buchungen mit Bankentgelt oder Zinsen, Sicht der Bank wie pruefungen.gebuehren – bei Abhebungen mit
    # Entgelt im Text die ganze Abhebung (der Hinweis zählt davon nur das Entgelt)
    if f.get("gebuehren") and not (b.get("_gebuehr_betrag") and echt(b)):
        return False
    if f.get("steuer") and b.get("_steuer") != f["steuer"]:
        return False
    if not f.get("umbuchungen", True) and b.get("_umbuchung"):
        return False
    if f.get("zweck") == "unklar" and zweck.fund(b)["art"] != "unklar":
        return False
    if f.get("beleg") == "mit" and not b.get("_belege") or f.get("beleg") == "ohne" and b.get("_belege"):
        return False
    # Amazon & Co.: mit = einer Bestellung aus peBs Bestellliste zugeordnet, ohne = Einkauf ohne passende Bestellung;
    # Google: mit = Beleg aus dem Postfach zugeordnet, ohne = Google-Buchung ohne Beleg
    bestellung = f.get("bestellung")
    if bestellung == "mit" and not b.get("_bestellung") and not b.get("_google"):
        return False
    if bestellung == "ohne" and (b.get("_umbuchung") or not (b.get("_shop") and not b.get("_bestellung")
                                                              or b.get("_google_kandidat") and not b.get("_google"))):
        return False
    # nur Google (ohne Umbuchungen derselben Zahlung): google = mit Beleg, google_ohne = ohne Beleg
    if bestellung in ("google", "google_ohne") and (b.get("_umbuchung") or not b.get("_google_kandidat")
                                                     or bool(b.get("_google")) != (bestellung == "google")):
        return False
    if empfaenger and not _woerter_passen(empfaenger_text(b), empfaenger):
        return False
    if woerter:
        belege = " ".join(f"{x.get('art') or ''} {x.get('titel') or ''}" for x in b.get("_belege") or [])
        bon = b.get("_einkauf") or {}
        if bon:  # Artikel vom Kassenzettel: „milch“ findet den Einkauf
            belege += " kassenzettel " + " ".join(str(x) for x in bon.get("artikel") or [])
        best = b.get("_bestellung") or {}
        g = b.get("_google") or {}
        artikel = " ".join([*(best.get("artikel") or []), str(best.get("nr") or ""), str(best.get("warengruppe") or ""),
                            *(str(g.get(k) or "") for k in ("produkt", "artikel", "app", "entwickler", "nr", "code"))])
        pp = b.get("_paypal_beleg") or {}  # ab 1.40.0: Händler, Artikel und Mitteilung aus dem PayPal-Beleg
        artikel += " ".join(["", *(str(pp.get(k) or "") for k in ("haendler", "artikel", "mitteilung", "nr", "code")),
                             *((pp.get("kauf") or {}).get("artikel") or []),
                             *(str((b.get("_haendler_beleg") or {}).get(k) or "") for k in ("artikel", "nr")),
                             zweck.such_text(b)])
        text = text_norm(f"{b.get('gegenpartei')} {b.get('_name_eigen') or ''} {b.get('zweck')} {b.get('_haupt')} "
                         f"{b.get('_unter')} {b.get('notiz')} {b.get('_notiz')} {b.get('konto')} {b.get('tags')} "
                         f"{belege} {artikel} {b['betrag']:.2f}".replace(".", ","))
        if not _woerter_passen(text, woerter):
            return False
    return True


# Platzhalter der Banken für eine fehlende Referenz (klein, nur Buchstaben)
_OHNE_REFERENZ = {"notprovided", "nichtangegeben", "keineangabe", "keine", "none"}


def sepa_angaben(b: dict[str, Any]) -> dict[str, str]:
    """Mandatsreferenz, Gläubiger-ID und End-to-End-Referenz zum Anzeigen – nur die vorhandenen (ab 1.31.0).

    Sie gehören zum Buchungstext, wie ihn die Bank zeigt; Finanzguru führt sie in eigenen Spalten statt im
    Verwendungszweck. IBANs darin werden verdeckt wie im Verwendungszweck.
    """
    aus: dict[str, str] = {}
    for feld, name in (("mandat", "mandatsreferenz"), ("glaeubiger", "glaeubiger_id"), ("eref", "eref")):
        wert = ohne_iban(str(b.get(feld) or "").strip())
        if wert and re.sub(r"[^a-z]", "", wert.lower()) not in _OHNE_REFERENZ:
            aus[name] = wert
    return aus


def kurz(b: dict[str, Any]) -> dict[str, Any]:
    """Buchung für Karte und andere Integrationen (ohne Kennungen)."""
    return {"id": b["uid"], "datum": b["datum"], "konto": b["konto"], "betrag": b["betrag"],
            "kontostand": b.get("kontostand"), "gegenpartei": b.get("gegenpartei") or "", "zweck": b.get("zweck") or "",
            # eigener Name (Überschrift) – aus der Buchung selbst oder „für alle Buchungen“ der Gegenpartei
            "name_eigen": b.get("_name_eigen") or "", "name_quelle": b.get("_name_quelle") or "",
            "kategorie": b.get("_haupt") or "", "unterkategorie": b.get("_unter") or "",
            "kategorie_quelle": b.get("_kat_quelle") or "", "umsatzart": b.get("umsatzart") or "",
            "umbuchung": bool(b.get("_umbuchung")), "vertrag": b.get("_vertrag"),
            "vertrag_name": b.get("_vertrag_name"),
            "steuer": b.get("_steuer"), "notiz": b.get("_notiz") or b.get("notiz") or "", "split": b.get("split") or "",
            "mandat": bool(b.get("mandat")), "waehrung": b.get("waehrung") or "EUR",
            # ab 1.31.0: mandatsreferenz, glaeubiger_id, eref – nur, wenn die Bank sie mitgibt (Lastschriften u. Ä.)
            **sepa_angaben(b),
            # Rechnungen bzw. Belege, die andere peBs-Integrationen dieser Buchung zugeordnet haben (peBs Assistent)
            "belege": [dict(x) for x in b.get("_belege") or []],
            # Amazon & Co.: zugeordnete Bestellung aus peBs Bestellliste (Artikel, Warengruppe, Kategorie daraus)
            "bestellung": dict(b["_bestellung"]) if b.get("_bestellung") else None,
            # Google: was laut Beleg aus dem Postfach gekauft wurde (Play- bzw. PayPal-Beleg)
            "google": dict(b["_google"]) if b.get("_google") else None,
            "google_ohne_beleg": bool(b.get("_google_kandidat") and not b.get("_google")),
            "kategorie_hinweis": b.get("_kat_hinweis") or "",
            # PayPal: dieselbe Zahlung im PayPal-Konto bzw. ihre Abbuchung bei Karte oder Bank (paare.py)
            "paar": dict(b["_paar"]) if b.get("_paar") else None,
            # ab 1.27.0: wer das Geld wirklich bekommt, wenn es nicht die Gegenpartei ist (PayPal bucht bei Bank oder
            # Karte ab – Empfänger ist das PayPal-Konto, paypal_fuer der Händler, der es von dort bekommt)
            "empfaenger": b.get("_empfaenger") or "", "paypal_fuer": b.get("_paypal_fuer") or "",
            # ab 1.29.0: Abbuchung von PayPal, die Finanzguru als Umbuchung führt, ohne Zahlung im PayPal-Konto –
            # zählt als Ausgabe (paypal_ausgabe) bzw. bleibt Umbuchung mit Grund (paypal_bleibt, paare.py)
            "paypal_ausgabe": dict(b["_paypal_ausgabe"]) if b.get("_paypal_ausgabe") else None,
            "paypal_bleibt": dict(b["_paypal_bleibt"]) if b.get("_paypal_bleibt") else None,
            # ab 1.38.0: abgebucht über das Mandat eines anderen PayPal-Kontos {mandat, name} (paare.fremde_mandate)
            "paypal_fremd": dict(b["_paypal_fremd"]) if b.get("_paypal_fremd") else None,
            # ab 1.40.0: wofür die Zahlung war, laut Mail von PayPal (paypal_belege.py); ohne_beleg = PayPal nennt keinen
            # Händler, und im Postfach liegt kein Beleg
            "paypal_beleg": dict(b["_paypal_beleg"]) if b.get("_paypal_beleg") else None,
            "paypal_ohne_beleg": bool(b.get("_paypal_ohne_beleg")),
            # ab 1.41.0: was GitHub laut eigener Mail abgerechnet hat (haendler_belege.py)
            "haendler_beleg": dict(b["_haendler_beleg"]) if b.get("_haendler_beleg") else None,
            # ab 1.43.0: wofür die Buchung war {art, text, quelle, grund} – auch wenn die Bank nichts nennt (zweck.py)
            "zweck_fund": dict(zweck.fund(b)),
            # Kassenzettel aus peBs Einkäufe (ab 1.26.0): Bon an der Kartenzahlung, Teile nach Kategorien
            "einkauf": dict(b["_einkauf"]) if b.get("_einkauf") else None,
            "bon_teil": dict(b["_bon_teil"]) if b.get("_bon_teil") else None,
            "umbuchung_eigen": bool(b.get("_umbuchung_eigen")),
            # ab 1.32.0: Bestellnummer im Buchungstext (fremd = nicht in der Bestellliste), Mitgliedsbeitrag, Deutung
            "bestellnr": b.get("_bestellnr") or "", "bestellnr_fremd": bool(b.get("_bestellnr_fremd")),
            "beitrag": bool(b.get("_beitrag")), "deutung": deutung(b) or ""}


# ---------------------------------------------------------------- Belege anderer Integrationen

MAX_BELEGE = 5  # je Buchung (eine Überweisung kann mehrere Rechnungen bezahlen)
_QUELLE = re.compile(r"[a-z0-9_]{2,40}")
_BELEG_ID = re.compile(r"[A-Za-z0-9_:.\-]{1,60}")


def _beleg_sauber(e: dict[str, Any]) -> dict[str, Any]:
    """Nur die Felder, die die Karte zeigt – gekürzt; Datum nur als JJJJ-MM-TT, Betrag als Zahl."""
    datum = str(e.get("datum") or "")[:10]
    try:
        dt.date.fromisoformat(datum)
    except ValueError:
        datum = ""
    try:
        betrag = round(float(e["betrag"]), 2) if e.get("betrag") not in (None, "") else None
    except (TypeError, ValueError):
        betrag = None
    return {"quelle": e["quelle"], "id": e["id"], "titel": str(e.get("titel") or "").strip()[:160],
            "art": str(e.get("art") or "").strip()[:60], "datum": datum, "betrag": betrag,
            "hinweis": str(e.get("hinweis") or "").strip()[:200]}


def belege_setzen(anpassungen: dict[str, dict[str, Any]], eintraege: list[dict[str, Any]], vorhanden: set[str]
                  ) -> dict[str, list[str]]:
    """Belege (z. B. Rechnungen aus dem peBs Assistenten) an Buchungen hängen oder wieder lösen.

    anpassungen: die eigenen Angaben je Buchung (uid → {…, "belege": [...]}) – wird hier geändert.
    eintraege: je Eintrag buchung (uid), quelle (Domain), id (Kennung des Belegs dort), titel, art, datum, betrag,
    hinweis; mit entfernen = true wird der Beleg gelöst – ohne buchung von allen Buchungen.
    Antwort: welche Buchungen geändert wurden (gesetzt, entfernt) und welche es nicht gibt (fehlend)."""
    gesetzt: list[str] = []
    entfernt: list[str] = []
    fehlend: list[str] = []
    for e in eintraege:
        quelle, bid = str(e.get("quelle") or "").strip().lower(), str(e.get("id") or "").strip()
        if not _QUELLE.fullmatch(quelle) or not _BELEG_ID.fullmatch(bid):
            continue
        uid = str(e.get("buchung") or "").strip()
        if e.get("entfernen"):
            ziele = [uid] if uid else [u for u, a in anpassungen.items() if a.get("belege")]
            for u in ziele:
                eintrag = anpassungen.get(u) or {}
                alt = eintrag.get("belege") or []
                neu = [x for x in alt if (x.get("quelle"), x.get("id")) != (quelle, bid)]
                if len(neu) == len(alt):
                    continue
                if neu:
                    eintrag["belege"] = neu
                else:
                    eintrag.pop("belege", None)
                if not eintrag:
                    anpassungen.pop(u, None)
                entfernt.append(u)
            continue
        if uid not in vorhanden:
            fehlend.append(uid)
            continue
        beleg = _beleg_sauber({**e, "quelle": quelle, "id": bid})
        eintrag = anpassungen.setdefault(uid, {})
        alt = eintrag.get("belege") or []
        if beleg in alt:
            continue  # schon so zugeordnet
        liste = [x for x in alt if (x.get("quelle"), x.get("id")) != (quelle, bid)]
        eintrag["belege"] = (liste + [beleg])[-MAX_BELEGE:]
        gesetzt.append(uid)
    return {"gesetzt": gesetzt, "entfernt": entfernt, "fehlend": fehlend}


def suchen(buchungen: list[dict[str, Any]], f: dict[str, Any]) -> dict[str, Any]:
    for liste in ("ids", "vertraege"):
        if f.get(liste) is not None:
            f = {**f, liste: set(f[liste])}
    woerter = suchwoerter(f.get("suche"))
    empfaenger = suchwoerter(f.get("empfaenger"))  # nur in den Namen, Wörter wie in der Suche
    # umbuchungen=False blendet Umbuchungen nur in der Liste aus (ab 1.23, Karte: „zugeklappt“). Summen, Kategorien
    # und „umbuchungen“ rechnen mit allen Treffern – so bleiben die Kacheln beim Auf- und Zuklappen gleich, und
    # „umbuchungen_ausgeblendet“ sagt, wie viele fehlen.
    alle = [b for b in buchungen if _passt(b, {**f, "umbuchungen": True}, woerter, empfaenger)]
    treffer = alle if f.get("umbuchungen", True) else [b for b in alle if not b.get("_umbuchung")]
    sortierung = f.get("sortierung") or "datum_ab"
    schluessel = {"datum_ab": (lambda b: (b["datum"], b["uid"]), True),
                  "datum_auf": (lambda b: (b["datum"], b["uid"]), False),
                  "betrag_ab": (lambda b: abs(b["betrag"]), True),
                  "betrag_auf": (lambda b: abs(b["betrag"]), False)}.get(sortierung)
    if schluessel:
        treffer.sort(key=schluessel[0], reverse=schluessel[1])
    pro_seite = max(1, min(1000, int(f.get("pro_seite") or 100)))
    seiten = max(1, math.ceil(len(treffer) / pro_seite))
    seite = max(1, min(seiten, int(f.get("seite") or 1)))
    teil = treffer[(seite - 1) * pro_seite:seite * pro_seite]
    # Summen und Kategorien zählen jede Zahlung einmal: ohne Umbuchungen zwischen eigenen Konten (Aufladung von PayPal
    # vom Bankkonto oder von der Karte – die Zahlung selbst steht im PayPal-Konto –, Übertrag aufs Tagesgeld); die
    # stehen in der Liste, ihre Summe extra in „umbuchungen“. Ein aufgeteiltes Original zählt nicht, wenn Teile davon
    # unter den Treffern sind – die Teile tragen den Betrag.
    aufgeteilt = {f"fg:{b['original_id']}" for b in alle
                  if b.get("original_id") and b.get("split") in ("Teilbuchung", "Restbetrag")}
    # ab 1.26.0 auch nach einem Kassenzettel aufgeteilte Buchungen (Teile tragen _bon_teil mit der Kennung)
    aufgeteilt |= {b["_bon_teil"]["von"] for b in alle if b.get("_bon_teil")}
    zaehlen = [b for b in alle
               if not b.get("_umbuchung") and not ((b.get("split") == "Original" or b.get("_bon_aufgeteilt"))
                                                   and b["uid"] in aufgeteilt)]
    ein = sum(b["betrag"] for b in zaehlen if b["betrag"] > 0)
    aus = sum(-b["betrag"] for b in zaehlen if b["betrag"] < 0)
    kategorien: dict[str, float] = {}
    for b in zaehlen:
        if b["betrag"] < 0:
            kategorien[b.get("_haupt") or "Sonstiges"] = kategorien.get(b.get("_haupt") or "Sonstiges", 0) - b["betrag"]
    umbuchungen = [b for b in alle if b.get("_umbuchung")]
    nicht_gezaehlt = {richtung: {"anzahl": len(liste), "summe": r2(sum(abs(b["betrag"]) for b in liste))}
                      for richtung, liste in (("aus", [b for b in umbuchungen if b["betrag"] < 0]),
                                              ("ein", [b for b in umbuchungen if b["betrag"] > 0]))}
    # mit „gebuehren“: Entgelte und Zinsen darin – bei Abhebungen nur das Entgelt (wie der Hinweis „Bankgebühren“)
    extra = {"summe_gebuehren": r2(sum(b.get("_gebuehr_betrag") or 0.0 for b in treffer))} if f.get("gebuehren") else {}
    return {"anzahl": len(treffer), "summe_ein": r2(ein), "summe_aus": r2(aus), "saldo": r2(ein - aus),
            "umbuchungen": nicht_gezaehlt, "umbuchungen_ausgeblendet": len(alle) - len(treffer),
            "seite": seite, "seiten": seiten, "pro_seite": pro_seite,
            "kategorien": sorted(([k, r2(v)] for k, v in kategorien.items()), key=lambda x: -x[1])[:12],
            "von": min((b["datum"] for b in treffer), default=None), "bis": max((b["datum"] for b in treffer),
                                                                                default=None),
            **extra, "buchungen": [kurz(b) for b in teil]}


def auszug(buchungen: list[dict[str, Any]], konto: str, m: str) -> dict[str, Any]:
    """Monatsauszug eines Kontos wie von der Bank: Anfangsstand, Buchungen mit laufendem Stand, Endstand."""
    liste = [b for b in buchungen if b["konto"] == konto and echt(b)]
    vorher = [b for b in liste if monat(b["datum"]) < m]
    im = [b for b in liste if monat(b["datum"]) == m]
    anfang = None
    if im and im[0].get("kontostand") is not None:
        nach_tag: dict[str, list[dict[str, Any]]] = {}
        for b in im:
            nach_tag.setdefault(b["datum"], []).append(b)
        erster_tag = nach_tag[min(nach_tag)]
        nachher = {round(b["kontostand"], 2) for b in erster_tag}
        start = next((b for b in erster_tag if round(b["kontostand"] - b["betrag"], 2) not in nachher), erster_tag[0])
        anfang = round(start["kontostand"] - start["betrag"], 2)
    elif vorher and vorher[-1].get("kontostand") is not None:
        anfang = vorher[-1]["kontostand"]
    zeilen: list[dict[str, Any]] = []
    stand = anfang
    nach_tag2: dict[str, list[dict[str, Any]]] = {}
    for b in im:
        nach_tag2.setdefault(b["datum"], []).append(b)
    for t in sorted(nach_tag2):
        for b in kette(nach_tag2[t], stand):
            if b.get("kontostand") is not None:
                stand = b["kontostand"]
            elif stand is not None:
                stand = round(stand + b["betrag"], 2)
            zeilen.append({**kurz(b), "stand": stand})
    ein = sum(b["betrag"] for b in im if b["betrag"] > 0)
    aus = sum(-b["betrag"] for b in im if b["betrag"] < 0)
    return {"konto": konto, "monat": m, "anfang": anfang, "ende": stand if zeilen else anfang, "ein": r2(ein),
            "aus": r2(aus), "anzahl": len(zeilen), "buchungen": zeilen}


def auszug_alle(buchungen: list[dict[str, Any]], m: str) -> dict[str, Any]:
    """Monatsauszug aller Konten in einer Liste (ab 1.37.0): nach Tag, je Buchung der Stand ihres eigenen Kontos.

    Umbuchungen stehen darin, zählen in den Summen aber nicht – sonst zählte Geld zwischen eigenen Konten doppelt
    (wie in ``suchen``). Anfangs- und Endstand gibt es nur je Konto."""
    je: dict[str, list[dict[str, Any]]] = {}
    for b in buchungen:
        je.setdefault(b["konto"], []).append(b)
    zeilen = [z for konto in sorted(je, key=str.casefold) for z in auszug(je[konto], konto, m)["buchungen"]]
    zeilen.sort(key=lambda z: z["datum"])  # stabil: am selben Tag bleiben die Buchungen eines Kontos in ihrer Folge
    zaehlen = [z["betrag"] for z in zeilen if not z.get("umbuchung")]
    umb = [z["betrag"] for z in zeilen if z.get("umbuchung")]
    ein = sum(x for x in zaehlen if x > 0)
    aus = sum(-x for x in zaehlen if x < 0)
    return {"konto": "", "monat": m, "anfang": None, "ende": None, "ein": r2(ein), "aus": r2(aus),
            "saldo": r2(ein - aus), "anzahl": len(zeilen), "konten": len({z["konto"] for z in zeilen}),
            "umbuchungen": {"ein": {"anzahl": sum(x > 0 for x in umb), "summe": r2(sum(x for x in umb if x > 0))},
                            "aus": {"anzahl": sum(x < 0 for x in umb), "summe": r2(sum(-x for x in umb if x < 0))}},
            "buchungen": zeilen}


def auszuege_liste(buchungen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Je Konto die Monate mit Buchungen (für die Auswahl des Monatsauszugs)."""
    je: dict[str, dict[str, Any]] = {}
    for b in buchungen:
        if not echt(b):
            continue
        e = je.setdefault(b["konto"], {"konto": b["konto"], "monate": {}})
        mo = e["monate"].setdefault(monat(b["datum"]), {"ein": 0.0, "aus": 0.0, "anzahl": 0})
        mo["anzahl"] += 1
        if b["betrag"] > 0:
            mo["ein"] += b["betrag"]
        else:
            mo["aus"] -= b["betrag"]
    aus = []
    for e in je.values():
        monate = sorted(e["monate"])
        alle = monate_zwischen(monate[0], monate[-1]) if monate else []
        aus.append({"konto": e["konto"], "monate": [{"monat": mo, "anzahl": e["monate"].get(mo, {}).get("anzahl", 0),
                                                      "ein": r2(e["monate"].get(mo, {}).get("ein", 0.0)),
                                                      "aus": r2(e["monate"].get(mo, {}).get("aus", 0.0))}
                                                     for mo in reversed(alle)]})
    return sorted(aus, key=lambda e: -sum(m["anzahl"] for m in e["monate"]))
