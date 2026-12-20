"""Wiederkehrende Buchungen finden und als Verträge anlegen: Zyklus, Betrag, Jahressumme, nächste Buchung, Status,
Preisänderungen.

Zuerst zählt die Nummer im Verwendungszweck (Vertrags-, Versicherungs-, Kunden- oder Ratenplannummer), wenn sie in
mehreren Buchungen steht; „neu (bisher: alt)“ verbindet beide Nummern. Viele Gläubiger ziehen mehrere Verträge über
dieselbe Gläubiger-ID und dasselbe SEPA-Mandat ein (Sammelmandat, z. B. Versicherer) – das Mandat allein trennt sie
nicht. Ohne Nummer wird nach SEPA-Mandat (Gläubiger-ID + Mandatsreferenz) gruppiert, sonst nach Gegenpartei (bei
PayPal der Händler).
In jeder Gruppe werden Beträge zusammengefasst, die nah beieinanderliegen (Preisänderungen bis 12 % je Schritt).
Größere Sprünge werden als Nachfolger erkannt, wenn der alte Betrag endet, wo der neue beginnt – aber nur mit
denselben Nummern oder, ohne Nummer, mit derselben Art (Unterkategorie): verschiedene Nummern sind verschiedene
Verträge. Zahlungen mit derselben Nummer, die im Rhythmus liegen, aber wegen eines größeren Preissprungs in keine
Reihe gepasst haben (z. B. jährliche Kfz-Beiträge), kommen als Vorgeschichte bzw. Fortsetzung dazu.
Gruppen mit schwankenden Beträgen (z. B. Telefonrechnung) zählen als „variabel“, wenn der Abstand regelmäßig ist.
Finanzguru-Verträge, die die eigene Erkennung nicht findet, werden ergänzt. Tragen mehrere Verträge denselben Namen
(z. B. nur nach dem Versicherer), kommen Art und Nummer aus dem Verwendungszweck dazu.
Ab 1.28.0: Das Mandat von PayPal (Sammelmandat für alle Einkäufe) trennt und belegt nichts – es zählt der Händler.
Parallele Reihen (zwei Abos beim selben Händler) bekommen jede Zahlung nach ihrem Takt. Halb- und ganzjährliche
Verträge ohne Nummer laufen nach einem Preissprung über 12 % weiter, wenn die Gruppe sonst keine Zahlungen hat.
Gegenbuchungen von PayPal-Zahlungen kommen gar nicht erst hierher (gesamt.berechnen, paare.spiegel).
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import Any

from . import bestellungen
from .finanzguru import TURNUS
from .hilfen import kurz_id, median, plus_monate, plus_tage, r2, tag, tage, text_norm, zweck_norm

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
NUMMER_SPANNE = 25  # Tage: so weit liegen zwei Buchungen mit derselben Nummer mindestens auseinander (sonst Einzelfall)
SIGNATUR_ANTEIL = 0.8  # eine Nummer gehört zum Vertrag, wenn sie in so vielen seiner Buchungen steht
VERLAENGERN_FAKTOR = 2.0  # Vorgeschichte/Fortsetzung: Betrag höchstens doppelt bzw. halb so hoch wie der Nachbar
FORTSETZUNG_FAKTOR = 1.5  # ohne Nummer (ab 1.28.0): neuer Preis höchstens anderthalbmal bzw. zwei Drittel des alten
# Unterkategorien, die nichts über die Art sagen – ab 1.32.0 auch die allgemeine Kategorie von Sammelhändlern
# („Online & Handel“, bestellungen.UNBEKANNT): Finanzguru nennt denselben Mitgliedsbeitrag mal so, mal genauer
_ALLGEMEIN = ("", "sonstiges", "sonstige", "none", text_norm(bestellungen.UNBEKANNT.partition("/")[2]))


def _mandat(b: dict[str, Any]) -> bool:
    """SEPA-Mandat, das einen Vertrag kennzeichnen kann. Das Mandat von PayPal gilt für alle Einkäufe mit PayPal
    (Sammelmandat, ``_sammelmandat`` aus gesamt.vorbereiten) – es sagt nichts über einen Vertrag (ab 1.28.0). Ebenso
    die Lastschrift einer Bestellung beim Sammelhändler (Bestellnummer im Verwendungszweck, kein Mitgliedsbeitrag):
    Amazon zieht jeden Einkauf über dasselbe Mandat ein (ab 1.33.2)."""
    if b.get("_bestellnr") and not b.get("_beitrag"):
        return False
    return bool(b.get("mandat")) and not b.get("_sammelmandat")

# ---------------------------------------------------------------- Vertragsnummern im Verwendungszweck

# SEPA-Felder im Buchungstext („SVWZ+ … EREF+ … MREF+ … CRED+ …“): vom Verwendungszweck zählt nur SVWZ
_SEPA_FELD = re.compile(r"(SVWZ|EREF|MREF|CRED|KREF|ABWA|ABWE|PURP|IBAN|BIC|DEBT|SQTP|COAM|OAMT)\+", re.IGNORECASE)
# Mandat, Gläubiger, End-to-End-Referenz, IBAN, BIC und Bankleitzahl kennzeichnen keinen einzelnen Vertrag
_REFERENZ = re.compile(r"\b(?:end-?to-?end-?ref\w*|e-?ref|mandats?-?ref\w*|mandat|gl(?:ae|ä)ubiger-?id|"
                       r"cred(?:itor)?-?id|iban|bic|blz)\s*[.:+]?\s*[\w/\-.]+", re.IGNORECASE)
_DATUM = re.compile(r"\b\d{1,2}\.\s?\d{1,2}\.\s?(?:\d{4}|\d{2})\b|\b\d{4}-\d{2}-\d{2}\b")
# Bestellnummern (z. B. Amazon): je Einkauf neu – ab 1.32.0 auch digitale Bestellungen und Beiträge „D01-…“
_BESTELLUNG = re.compile(r"\b(?:\d{3}|[Dd]\d{2})-\d{7}-\d{7}\b")
_VERDECKT = re.compile(r"\b[A-Za-z]{2}…\d{4}\b")  # IBAN, wie finanzguru.ohne_iban sie verdeckt
# Telefonnummern des Anbieters (stehen in jeder Buchung, egal welcher Vertrag)
_TELEFON = re.compile(r"\+\d{2}[\s\-/]*(?:\(0\)[\s\-/]*)?\d{2,5}[\s\-/]*\d{3,}(?:[\s\-]\d+)*|"
                      r"\b(?:tel|telefon|fon|fax|hotline)\b\.?\s*[:.]?\s*[\d\s\-/()+]{6,}", re.IGNORECASE)
# Ziffernfolge (auch an ein Wort gehängt: „Unfallversicherung75190088714“), höchstens ein Prüfbuchstabe dahinter
_NUMMER = re.compile(r"(?<!\d)(\d{7,20})([A-Za-z](?![A-Za-z]))?(?!\d)")
_BISHER = re.compile(r"(?<!\d)(\d{7,20}[A-Za-z]?)\s*\(?\s*(?:bisher|vormals|ehemals|fr(?:ue|ü)her)\s*[:.]?\s*"
                     r"(\d{7,20}[A-Za-z]?)(?![A-Za-z\d])", re.IGNORECASE)
# Wörter vor der Nummer, die nichts über die Art des Vertrags sagen
_FUELLWORT = re.compile(r"^(?:othr|sonstige|zahlung|umsatz|basislastschrift|lastschrift|svwz|beitrag|beitr|btr|nr|"
                        r"vers|versnr|kd|kdnr|kunde|kundennr|kundennummer|kundenkonto|rechnung|re|chnung|rg|"
                        r"abbuchung|vertrag|vertragsnr|vertragsnummer|versicherungsnr|ihr|ihre|referenz)$",
                        re.IGNORECASE)


def zweck_art(zweck: Any) -> str:
    """Art einer Zahlung laut Verwendungszweck – ohne Wörter mit Ziffern (Bestell-, End-to-End-Nummern, Codes).
    Bei Sammelhändlern laufen Mitgliedsbeitrag („D01-… AMZNPrime DE …“) und Bestellungen („302-… AMZN Mktp DE …“,
    „302-… Amazon.de …“) über dasselbe Mandat; getrennt nach dieser Art findet die Vertragserkennung den Beitrag, statt
    ihn mit Bestellungen ähnlichen Betrags zu vermischen (ab 1.32.0)."""
    return zweck_norm(" ".join(w for w in str(zweck or "").split() if not re.search(r"\d", w)), 3)


def _ohne_referenzen(zweck: Any) -> str:
    text = str(zweck or "")
    teile = _SEPA_FELD.split(text)
    if len(teile) > 1:  # [vor dem ersten Feld, Feld, Inhalt, Feld, Inhalt, …]
        text = " ".join([teile[0], *(teile[i + 1] for i in range(1, len(teile) - 1, 2) if teile[i].upper() == "SVWZ")])
    for muster in (_REFERENZ, _BESTELLUNG, _VERDECKT, _TELEFON, _DATUM):
        text = muster.sub(" ", text)
    return text


def _nummer_norm(t: str) -> str:
    t = t.upper()
    return t.lstrip("0") or t


def _datumartig(t: str) -> bool:
    if len(t) != 8 or not t.isdigit():
        return False
    for jahr, monat, tag_ in ((t[:4], t[4:6], t[6:]), (t[4:], t[2:4], t[:2])):
        try:
            dt.date(int(jahr), int(monat), int(tag_))
        except ValueError:
            continue
        if 1990 <= int(jahr) <= 2045:
            return True
    return False


def _kandidaten(text: str) -> list[tuple[str, str, int]]:
    """(normiert, wie im Text, Stelle) je Nummer: 7–20 Ziffern, höchstens ein Buchstabe dahinter (z. B. „…253X“)."""
    aus = []
    for m in _NUMMER.finditer(text):
        if not m.group(2) and _datumartig(m.group(1)):
            continue
        aus.append((_nummer_norm(m.group(0)), m.group(0), m.start()))
    return aus


def vertragsnummern(zweck: Any) -> tuple[list[str], list[tuple[str, str]]]:
    """Nummern im Verwendungszweck, die einen Vertrag kennzeichnen können (Vertrags-, Versicherungs-, Kunden-,
    Ratenplannummer) – ohne SEPA-Referenzen (Mandat, Gläubiger, End-to-End), IBAN, BLZ, Datum und Bestellnummern.
    Dazu Paare „neu (bisher: alt)“, die dieselbe Sache unter neuer Nummer kennzeichnen."""
    text = _ohne_referenzen(zweck)
    nummern = list(dict.fromkeys(n for n, _t, _s in _kandidaten(text)))
    paare = [(a, b) for a, b in ((_nummer_norm(x), _nummer_norm(y)) for x, y in _BISHER.findall(text))
             if a in nummern and b in nummern and a != b]
    return nummern, paare


def _mit_nummer(b: dict[str, Any]) -> bool:
    """Kartenzahlungen (Terminal-Nummern), Bargeld und PayPal (Zahlungsreferenz je Einkauf) bleiben außen vor."""
    text = text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")
    return ("karte" not in text_norm(b.get("umsatzart")) and not b.get("_bargeld") and "paypal" not in text
            and "einkauf bei" not in text)


def nummern_zuordnen(buchungen: list[dict[str, Any]]) -> dict[str, Any]:
    """Verlässliche Nummern je Buchung und die Nummer, an der ihr Vertrag erkannt wird.

    Verlässlich ist eine Nummer, die in mindestens zwei Buchungen derselben Richtung steht, die mindestens
    NUMMER_SPANNE Tage auseinanderliegen (Rechnungs- und Referenznummern stehen nur einmal), und die nicht bei
    verschiedenen Gläubigern vorkommt. Stehen mehrere in einer Buchung, zählt für die Gruppe die häufigste (z. B. die
    Kundennummer vor der Nummer eines Ratenplans) – die Signatur (alle Nummern) trennt die Verträge darin.

    Antwort: {"je_uid": {uid: (nummer, frozenset(alle verlässlichen Nummern))}, "wurzel": {nummer: gemeinsame Nummer}}.
    """
    eltern: dict[str, str] = {}

    def wurzel(x: str) -> str:
        while eltern[x] != x:
            eltern[x] = eltern[eltern[x]]
            x = eltern[x]
        return x

    roh: dict[str, list[str]] = {}
    for b in buchungen:
        if abs(b["betrag"]) < KLEINSTBETRAG or not _mit_nummer(b):
            continue
        nummern, paare = vertragsnummern(b.get("zweck"))
        if not nummern:
            continue
        roh[b["uid"]] = nummern
        for n in nummern:
            eltern.setdefault(n, n)
        for a, c in paare:
            ra, rc = wurzel(a), wurzel(c)
            if ra != rc:
                eltern[max(ra, rc)] = min(ra, rc)
    mitglieder: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for b in buchungen:
        if b["uid"] in roh:
            richtung = "ein" if b["betrag"] > 0 else "aus"
            for k in {wurzel(n) for n in roh[b["uid"]]}:
                mitglieder.setdefault((k, richtung), []).append(b)
    verlaesslich: dict[tuple[str, str], int] = {}
    for (k, richtung), liste in mitglieder.items():
        daten = sorted(b["datum"] for b in liste)
        glaeubiger = {b.get("glaeubiger") for b in liste if b.get("glaeubiger")}
        if len(liste) >= 2 and tage(daten[0], daten[-1]) >= NUMMER_SPANNE and len(glaeubiger) <= 1:
            verlaesslich[(k, richtung)] = len(liste)
    je_uid: dict[str, tuple[str, frozenset[str]]] = {}
    for b in buchungen:
        if b["uid"] not in roh:
            continue
        richtung = "ein" if b["betrag"] > 0 else "aus"
        gut = {k for k in (wurzel(n) for n in roh[b["uid"]]) if (k, richtung) in verlaesslich}
        if gut:
            haupt = min(gut, key=lambda k: (-verlaesslich[(k, richtung)], k))
            je_uid[b["uid"]] = (haupt, frozenset(gut))
    return {"je_uid": je_uid, "wurzel": {n: wurzel(n) for n in eltern}}


def _signatur(reihe: list[dict[str, Any]], je_uid: dict[str, tuple[str, frozenset[str]]]) -> frozenset[str]:
    """Nummern, die in (fast) allen Buchungen einer Reihe stehen."""
    zaehl = Counter(k for b in reihe for k in (je_uid.get(b["uid"]) or ("", frozenset()))[1])
    return frozenset(k for k, c in zaehl.items() if c >= len(reihe) * SIGNATUR_ANTEIL)


def _bezeichnung(reihe: list[dict[str, Any]], nummer: str, wurzel: dict[str, str]) -> str:
    """Art und Nummer aus dem jüngsten Verwendungszweck, z. B. „Kfz-Versicherung 12345678“."""
    for b in reversed(reihe):
        text = _ohne_referenzen(b.get("zweck"))
        for norm, original, stelle in _kandidaten(text):
            if wurzel.get(norm) != nummer:
                continue
            woerter: list[str] = []
            for w in reversed(text[:stelle].split()):
                w = w.strip(",;:/()+")
                if (len(woerter) >= 3 or len(w) < 2 or any(c.isdigit() for c in w)
                        or _FUELLWORT.match(w.rstrip(".")) or w.lower().startswith("sepa")):
                    break
                woerter.insert(0, w)
            while woerter and len(" ".join(woerter)) > 30:  # kurz halten, die Nummer bleibt ganz
                woerter.pop()
            while woerter and len(woerter[-1]) <= 3 and woerter[-1].islower():  # kein „mit“, „und“ am Ende
                woerter.pop()
            return " ".join([*woerter, original])
    return ""


# ---------------------------------------------------------------- Zyklus und Reihen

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


def _voriger_termin(erste: str, zyklus: str, tag_im_monat: int | None) -> str:
    _name, t, _tol, _je, _mind, monate = _ZYKLUS[zyklus]
    if monate:
        return plus_monate(erste, -monate, tag_im_monat)
    return plus_tage(erste, -int(round(t)))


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


def _takt(kette: list[dict[str, Any]]) -> float | None:
    """Üblicher Abstand in einer Reihe (Median), ab zwei Buchungen."""
    if len(kette) < 2:
        return None
    return median([tage(a["datum"], b["datum"]) for a, b in zip(kette, kette[1:], strict=False)])


def _abweichung(abstand: int, takt: float) -> float:
    """Wie weit ein Abstand vom Takt einer Reihe abweicht – eine ausgelassene Zahlung dazwischen ist erlaubt."""
    return min(abs(abstand - takt), abs(abstand - 2 * takt))


def _ketten(liste: list[dict[str, Any]], abstand: int) -> list[list[dict[str, Any]]]:
    """Parallele Reihen trennen (z. B. zwei gleiche Daueraufträge an denselben Empfänger, zwei Jahresabos beim selben
    Händler). Ab 1.28.0 kommt eine Buchung in die Reihe, in deren Takt sie am besten passt – bisher in die erste
    mögliche: Fehlte dort eine Zahlung, nahm die erste Reihe die Zahlung der zweiten, und beiden fehlte danach etwas.
    Reihen mit erst einer Buchung messen sich am Takt der übrigen; ohne Takt bleibt es bei der ersten möglichen."""
    ketten: list[list[dict[str, Any]]] = []
    for b in liste:
        moeglich = [k for k in ketten if tage(k[-1]["datum"], b["datum"]) >= abstand]
        if not moeglich:
            ketten.append([b])
            continue
        takte = [t for k in ketten if (t := _takt(k))]
        bezug = median(takte) if takte else None
        if bezug is None:
            ziel = moeglich[0]
        else:
            ziel = min(moeglich, key=lambda k: _abweichung(tage(k[-1]["datum"], b["datum"]), _takt(k) or bezug))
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


def _einkaeufe(reihe: list[dict[str, Any]]) -> bool:
    """Lauter verschiedene Bestellungen mit verschiedenen Artikeln (Zuordnung aus peBs Bestellliste) – das sind
    Einkäufe, kein Vertrag, auch wenn Beträge und Abstände zufällig passen (ab 1.33.2). Ein Spar-Abo liefert immer
    wieder denselben Artikel und bleibt ein Vertrag; ohne Bestellungen entscheidet die Regel nichts."""
    nr_text = [str(b.get("_bestellnr") or "") for b in reihe if b.get("_bestellnr") and not b.get("_beitrag")]
    if len(nr_text) >= 2 and len(nr_text) * 2 >= len(reihe) and len(set(nr_text)) == len(nr_text):
        betraege = [abs(b["betrag"]) for b in reihe]
        if max(betraege) - min(betraege) > max(betraege) * 0.05:
            return True  # je Zahlung eine andere Bestellnummer und deutlich verschiedene Beträge
    mit = [b["_bestellung"] for b in reihe if isinstance(b.get("_bestellung"), dict)]
    if len(mit) < 2 or len(mit) * 2 < len(reihe):
        return False
    nummern = [str(m.get("nr") or "") for m in mit]
    if any(not n for n in nummern) or len(set(nummern)) < len(nummern):
        return False  # ohne Nummer oder dieselbe Bestellung mehrfach – nicht entscheiden
    artikel = [{text_norm(a) for a in m.get("artikel") or [] if a} for m in mit]
    if any(not a for a in artikel):
        return False
    haeufig = Counter(x for a in artikel for x in a).most_common(1)[0][1]
    return haeufig * 2 <= len(mit)  # kein Artikel in mindestens der Hälfte der Bestellungen


def _glaubwuerdig(reihe: list[dict[str, Any]], z: dict[str, Any], signatur: frozenset[str] = frozenset()) -> bool:
    """Regelmäßigkeit allein reicht nicht: gleiche Beträge beim selben Händler gibt es auch zufällig.

    Mit SEPA-Mandat oder Finanzguru-Vertrag genügt der Zyklus, mit wiederkehrender Nummer im Verwendungszweck ab drei
    Zahlungen. Sonst: wöchentlich nur als Dauerauftrag, Gewohnheitskäufe (Supermarkt, Tanken …) nur monatlich mit
    festem Betrag, halbjährlich/jährlich mindestens dreimal mit fast gleichem Betrag, Kartenzahlungen mindestens
    viermal.
    """
    if _einkaeufe(reihe):
        return False
    if any(_mandat(b) for b in reihe) or any(b.get("vertrag") for b in reihe):
        return True
    if signatur and len(reihe) >= 3:
        return True
    if all((b.get("_google") or {}).get("abo") for b in reihe):
        return True  # laut Beleg von Google ein Abo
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
    """Neue Beträge, die sich bestätigen (die nächste Zahlung ist gleich). Halbjährlich und jährlich ist jede Zahlung
    schon der Preis für den ganzen Zeitraum (z. B. Kfz-Beitrag) und zählt sofort."""
    je = _ZYKLUS[zyklus][3]
    aus: list[dict[str, Any]] = []
    stufe = abs(liste[0]["betrag"])
    for i, b in enumerate(liste[1:], start=1):
        betrag = abs(b["betrag"])
        if abs(betrag - stufe) <= max(0.01, stufe * 0.003):
            continue
        naechster = abs(liste[i + 1]["betrag"]) if i + 1 < len(liste) else None
        bestaetigt = naechster is not None and abs(naechster - betrag) <= max(0.01, betrag * 0.003)
        if bestaetigt or je <= 2 or (naechster is None and je <= 4):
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
    mandat = any(_mandat(b) for b in liste)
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
    google = [b["_google_vertrag"][1] for b in liste if b.get("_google_vertrag")]
    return {
        "schluessel": art,
        "name": _haeufigste(google) or _name(liste),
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
        "_reihe": liste, "_z": z,
    }


def _zusatz_anhaengen(v: dict[str, Any], zusatz: list[dict[str, Any]]) -> None:
    """Gehört zum Vertrag, zählt aber nicht für Zyklus und Betrag (Hinweis kommt aus den Prüfungen)."""
    v["_zusatz"] = zusatz
    if zusatz:
        v["uids"] += [b["uid"] for b in zusatz]
        v["zusatz"] = [[b["datum"], r2(abs(b["betrag"]))] for b in zusatz]
        v["summe"] = r2(v["summe"] + sum(abs(b["betrag"]) for b in zusatz))


def _gleiche_art(a: dict[str, Any], v: dict[str, Any]) -> bool:
    ua, uv = text_norm(a.get("unterkategorie")), text_norm(v.get("unterkategorie"))
    return ua == uv or ua in _ALLGEMEIN or uv in _ALLGEMEIN


def _derselbe_vertrag_moeglich(a: dict[str, Any], v: dict[str, Any]) -> bool:
    """Kann v die Fortsetzung von a sein? Gleiche Nummern belegen es, verschiedene schließen es aus. Ohne Nummer
    müssen Gläubiger bzw. Gegenpartei und die Art (Unterkategorie) passen – sonst würde z. B. aus der
    Zusatz-Krankenversicherung und der Kfz-Versicherung desselben Versicherers eine „Preiserhöhung“."""
    sa, sv = a.get("_signatur"), v.get("_signatur")
    if sa and sv:
        return sa == sv
    return a["_familie"] == v["_familie"] and _gleiche_art(a, v)


def _neuer_preis(v: dict[str, Any]) -> tuple[str, float]:
    """(Datum, Betrag), ab dem der Nachfolger seinen Preis hat: die erste Zahlung, die sich mit der nächsten bestätigt
    – eine anteilige erste Rechnung (z. B. beim Tarifwechsel) ist noch nicht der neue Preis."""
    reihe = [(b["datum"], r2(abs(b["betrag"]))) for b in v.get("_reihe") or []] or [tuple(x) for x in v["verlauf"]]
    for (datum, a), (_d, b) in zip(reihe, reihe[1:], strict=False):
        if abs(a - b) <= max(0.01, a * 0.003):
            return datum, a
    return reihe[0][0], reihe[0][1]


def _nachfolger_zusammen(kandidaten: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gleicher Vertrag, gleicher Zyklus: endet A, wo B beginnt, ist B die Fortsetzung von A (neuer Preis)."""
    kandidaten.sort(key=lambda v: v["erste"])
    aus: list[dict[str, Any]] = []
    for v in kandidaten:
        vorgaenger = next((a for a in aus if a["zyklus"] == v["zyklus"] and a["richtung"] == v["richtung"]
                           and a["status"] != "aktiv" and a["letzte"] < v["erste"]
                           and tage(a["letzte"], v["erste"]) <= a["zyklus_tage"] * 1.6 + 5
                           and _derselbe_vertrag_moeglich(a, v)), None)
        if vorgaenger and not vorgaenger.get("variabel") and not v.get("variabel"):
            ab, neu = _neuer_preis(v)
            # gleicher Preis: keine Preisänderung – ein neues Konto bzw. Mandat ist ein Kontowechsel (ab 1.32.0)
            gleich = abs(neu - vorgaenger["betrag"]) <= max(0.01, vorgaenger["betrag"] * 0.01)
            aenderung = {"datum": ab, "alt": vorgaenger["betrag"], "neu": neu,
                         "prozent": round((neu / vorgaenger["betrag"] - 1) * 100, 1) if vorgaenger["betrag"] else None,
                         "jahr_mehr": r2((neu - vorgaenger["betrag"]) * v["je_jahr"])}
            v["preisaenderungen"] = [*vorgaenger["preisaenderungen"], *([] if gleich else [aenderung]),
                                     *(p for p in v["preisaenderungen"] if p["datum"] > ab)]
            wechsel = list(vorgaenger.get("kontowechsel") or [])
            if vorgaenger.get("konto") != v.get("konto") or vorgaenger.get("schluessel") != v.get("schluessel"):
                wechsel.append({"datum": v["erste"], "bis": vorgaenger["letzte"], "von": vorgaenger.get("konto"),
                                "nach": v.get("konto"), "mandat": bool(v.get("mandat"))})
            if wechsel:
                v["kontowechsel"] = wechsel
            v["erste"] = vorgaenger["erste"]
            v["anzahl"] += vorgaenger["anzahl"]
            v["summe"] = r2(v["summe"] + vorgaenger["summe"])
            v["verlauf"] = (vorgaenger["verlauf"] + v["verlauf"])[-36:]
            v["uids"] = vorgaenger["uids"] + v["uids"]
            v["finanzguru"] = v["finanzguru"] or vorgaenger["finanzguru"]
            v["quelle"] = "beide" if v["finanzguru"] else "peBs"
            if not v.get("_bezeichnung"):
                v["_bezeichnung"] = vorgaenger.get("_bezeichnung")
            if v["sicherheit"] != "hoch" and v["anzahl"] >= 4:
                v["sicherheit"] = "mittel" if v["sicherheit"] == "niedrig" else v["sicherheit"]
            aus.remove(vorgaenger)
        aus.append(v)
    return aus


def _gleicher_betrag(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return abs(abs(a["betrag"]) - abs(b["betrag"])) <= max(0.01, abs(a["betrag"]) * 0.01)


def _verlaengern(v: dict[str, Any], frei: list[dict[str, Any]], je_uid: dict[str, tuple[str, frozenset[str]]],
                 kontext: dict[str, Any]) -> dict[str, Any]:
    """Vertrag mit Nummer um frühere und spätere Zahlungen mit denselben Nummern ergänzen, die im Rhythmus liegen,
    aber wegen eines größeren Preissprungs in keine Reihe gepasst haben (z. B. jährliche Kfz-Beiträge).

    Rückwärts (Vorgeschichte) genügt der Rhythmus; vorwärts zählt ein neuer Betrag nur, wenn er sich bestätigt (die
    Zahlung danach ist gleich) oder halbjährlich/jährlich (jede Zahlung ist dort der neue Preis) – eine einzelne
    höhere Monatszahlung (z. B. Gehalt mit Weihnachtsgeld) ist kein neuer Preis. Verbrauchte Buchungen werden aus
    ``frei`` entfernt."""
    if not v.get("_signatur") or v.get("variabel"):
        return v
    z = v["_z"]
    tol, je = _ZYKLUS[z["name"]][2], _ZYKLUS[z["name"]][3]
    reihe = list(v["_reihe"])

    def passend(ziel: str, nachbar: dict[str, Any]) -> dict[str, Any] | None:
        treffer = [b for b in frei if abs(tage(ziel, b["datum"])) <= tol
                   and (je_uid.get(b["uid"]) or ("", frozenset()))[1] == v["_signatur"]
                   and 1 / VERLAENGERN_FAKTOR <= abs(b["betrag"]) / abs(nachbar["betrag"]) <= VERLAENGERN_FAKTOR]
        return min(treffer, key=lambda b: (abs(tage(ziel, b["datum"])), b["datum"]), default=None)

    neu = False
    while (b := passend(_voriger_termin(reihe[0]["datum"], z["name"], v["tag"]), reihe[0])) is not None:
        frei.remove(b)
        reihe.insert(0, b)
        neu = True
    while (b := passend(naechster_termin(reihe[-1]["datum"], z["name"], v["tag"]), reihe[-1])) is not None:
        dazu = [b]
        if je > 2 and not _gleicher_betrag(b, reihe[-1]):
            danach = passend(naechster_termin(b["datum"], z["name"], v["tag"]), b)
            if danach is None or not _gleicher_betrag(danach, b):
                break
            dazu.append(danach)
        for x in dazu:
            frei.remove(x)
            reihe.append(x)
        neu = True
    if not neu:
        return v
    v2 = _vertrag(reihe, z, v["schluessel"], kontext, variabel=False)
    for feld in ("_familie", "_signatur", "_bezeichnung"):
        v2[feld] = v.get(feld)
    _zusatz_anhaengen(v2, v.get("_zusatz") or [])
    return v2


def _fortsetzen(gruppe: list[dict[str, Any]], liste: list[dict[str, Any]], kontext: dict[str, Any]
                ) -> list[dict[str, Any]]:
    """Ab 1.28.0: Halb- und ganzjährliche Verträge ohne Nummer nach einem Preissprung über 12 % fortsetzen (z. B.
    Jahresabo von 39,99 € auf 47,99 €). Die übrigen Zahlungen der Gruppe, die im Takt liegen (Toleranz des Zyklus,
    Betrag höchstens anderthalbmal bzw. zwei Drittel des letzten), kommen dazu – je Termin die nächstgelegene, bei
    mehreren Verträgen jeder seine. Jede Zahlung ist dort schon der Preis für den ganzen Zeitraum.

    Nur, wenn danach keine Zahlung der Gruppe (seit der ersten Vertragszahlung) übrig bleibt: Zahlt man beim Händler
    auch anderes (z. B. Amazon), wäre ein Einkauf zufällig zum Termin kein neuer Preis. Bisher blieb der neue Betrag
    ohne Vertrag, und der alte erwartete die schon bezahlte Zahlung weiter."""
    vergeben = {u for v in gruppe for u in v["uids"]}
    start = min(v["erste"] for v in gruppe)
    rest = {b["uid"]: b for b in liste if b["uid"] not in vergeben and b["datum"] > start}
    kandidaten = [v for v in gruppe if not v.get("variabel") and _ZYKLUS[v["zyklus"]][3] <= 2]
    if not rest or not kandidaten:
        return gruppe
    reihen = {id(v): list(v["_reihe"]) for v in kandidaten}
    while True:
        kanten = []
        for v in kandidaten:
            letzte = reihen[id(v)][-1]
            ziel = naechster_termin(letzte["datum"], v["zyklus"], v["tag"])
            tol = _ZYKLUS[v["zyklus"]][2]
            for b in rest.values():
                abw = abs(tage(ziel, b["datum"]))
                if abw <= tol and 1 / FORTSETZUNG_FAKTOR <= abs(b["betrag"]) / abs(letzte["betrag"]) <= \
                        FORTSETZUNG_FAKTOR:
                    kanten.append((abw, b["datum"], b["uid"], id(v)))
        if not kanten:
            break
        dran: set[int] = set()
        for _abw, _datum, uid, vid in sorted(kanten):
            if vid in dran or uid not in rest:
                continue
            reihen[vid].append(rest.pop(uid))
            dran.add(vid)
    if rest:
        return gruppe
    aus = []
    for v in gruppe:
        reihe = reihen.get(id(v))
        if reihe is None or len(reihe) == len(v["_reihe"]):
            aus.append(v)
            continue
        v2 = _vertrag(reihe, v["_z"], v["schluessel"], kontext, variabel=False)
        for feld in ("_familie", "_signatur", "_bezeichnung"):
            v2[feld] = v.get(feld)
        _zusatz_anhaengen(v2, v.get("_zusatz") or [])
        aus.append(v2)
    return aus


def _parallel(gruppe: list[dict[str, Any]]) -> bool:
    """Laufen zwei Reihen länger als einen Zyklus nebeneinander (nicht nur am Übergang einer Preisänderung)?"""
    for i, a in enumerate(gruppe):
        for b in gruppe[i + 1:]:
            gemeinsam = tage(max(a["erste"], b["erste"]), min(a["letzte"], b["letzte"]))
            if gemeinsam > max(a["zyklus_tage"], b["zyklus_tage"]):
                return True
    return False


def _luecken_gefuellt(gruppe: list[dict[str, Any]], frei: list[dict[str, Any]]) -> bool:
    """Stehen übrige Zahlungen derselben Nummer regelmäßig genau dort, wo dem Vertrag eine Zahlung fehlt (z. B.
    Gehalt: im Juni und November kommt statt des üblichen Betrags einer mit Sonderzahlung)?"""
    if len(gruppe) != 1 or gruppe[0].get("variabel"):
        return False
    v = gruppe[0]
    eigene = [b["datum"] for b in v["_reihe"]]
    halb = v["zyklus_tage"] / 2
    luecken = [b for b in frei
               if v["erste"] < b["datum"] <= plus_tage(v["letzte"], int(v["zyklus_tage"]))
               and all(abs(tage(d, b["datum"])) > halb for d in eigene)
               and 1 / VERLAENGERN_FAKTOR <= abs(b["betrag"]) / abs(v["betrag"]) <= VERLAENGERN_FAKTOR]
    return len(luecken) >= max(2, v["anzahl"] * 0.1)


def _variabel(liste: list[dict[str, Any]], schluessel: str, nummer: str | None, familie: str,
              je_uid: dict[str, tuple[str, frozenset[str]]], wurzel: dict[str, str],
              kontext: dict[str, Any]) -> dict[str, Any] | None:
    """Schwankende Beträge mit regelmäßigem Abstand (eine Buchung je Zeitraum) als ein Vertrag „variabel“."""
    if len(liste) < 4:
        return None
    z = zyklus_erkennen([b["datum"] for b in liste])
    if not z or z["name"] in ("wöchentlich", "14-täglich"):
        return None
    kat = f"{liste[-1].get('_haupt')} {liste[-1].get('_unter')}".lower()
    mandat_oder_fg = any(_mandat(b) or b.get("vertrag") for b in liste) or bool(nummer)
    if any(g in kat for g in GEWOHNHEIT) and not mandat_oder_fg:
        return None
    if z["name"] in ("halbjährlich", "jährlich") and not mandat_oder_fg:
        return None
    # eine Buchung je Zeitraum – sonst sind es Einkäufe, keine Rechnung
    if len(liste) > (tage(liste[0]["datum"], liste[-1]["datum"]) / z["tage"] + 1) * 1.25:
        return None
    v = _vertrag(liste, z, schluessel, kontext, variabel=True)
    v["_familie"], v["_signatur"] = familie, _signatur(liste, je_uid)
    v["_bezeichnung"] = _bezeichnung(liste, nummer, wurzel) if nummer else ""
    return v


def _gruppenschluessel(b: dict[str, Any], nummer: str | None) -> tuple[str, str] | None:
    """(Gruppe, Familie): Gruppe nach Nummer, sonst Mandat, sonst Gegenpartei; die Familie (Gläubiger bzw.
    Gegenpartei) entscheidet ohne Nummer, ob ein Nachfolger infrage kommt."""
    richtung = "ein" if b["betrag"] > 0 else "aus"
    # Google: je Produkt aus dem Beleg im Postfach (google.py) statt alles unter „Google Play Store“
    g = b.get("_google_vertrag")
    if g:
        return (f"n|{g[0]}|{richtung}", f"n|{g[0]}|{richtung}")
    # PayPal zieht alle Einkäufe über ein Mandat ein (Sammelmandat): dort zählt der Händler – bei einer Lastschrift ohne
    # Zahlung im PayPal-Konto der Händler wie dort (paare.haendler_angleichen); beides ab 1.28.0
    haendler = b.get("_vertrag_haendler") or b.get("_haendler")
    if _mandat(b) and b.get("glaeubiger"):
        basis: tuple[str, str] | None = (f"m|{b['glaeubiger']}|{b['mandat']}|{richtung}",
                                         f"g|{b['glaeubiger']}|{richtung}")
    elif haendler:
        basis = (f"n|{haendler}|{richtung}", f"n|{haendler}|{richtung}")
    else:
        basis = None
    if nummer:
        return f"v|{nummer}|{richtung}", basis[1] if basis else f"v|{nummer}|{richtung}"
    return basis


def _teile_nach_unternummer(liste: list[dict[str, Any]], nummer: str,
                            je_uid: dict[str, tuple[str, frozenset[str]]]) -> list[list[dict[str, Any]]]:
    """Eine Gruppe nach weiteren Nummern teilen, die neben anderen Zahlungen derselben Nummer herlaufen – z. B. ein
    Ratenplan unter der Kundennummer neben den monatlichen Rechnungen. Nummern, die nur in einem Zeitabschnitt im
    Text stehen (anderes Exportformat), teilen nicht."""
    unter: dict[str, list[dict[str, Any]]] = {}
    for b in liste:
        for s in (je_uid.get(b["uid"]) or ("", frozenset()))[1] - {nummer}:
            unter.setdefault(s, []).append(b)
    eigene = []
    for s, mit in unter.items():
        if len(mit) < 2:
            continue
        ids = {b["uid"] for b in mit}
        daneben = [b for b in liste if mit[0]["datum"] <= b["datum"] <= mit[-1]["datum"] and b["uid"] not in ids]
        if len(daneben) >= 2:
            eigene.append(s)
    if not eigene:
        return [liste]
    teile: dict[str, list[dict[str, Any]]] = {s: [] for s in eigene}
    rest: list[dict[str, Any]] = []
    for b in liste:
        hat = (je_uid.get(b["uid"]) or ("", frozenset()))[1]
        treffer = sorted((s for s in eigene if s in hat), key=lambda s: (-len(unter[s]), s))
        (teile[treffer[0]] if treffer else rest).append(b)
    return [t for t in (*teile.values(), rest) if t]


def _gruppe_auswerten(schluessel: str, liste: list[dict[str, Any]], familie: str, nummern: dict[str, Any],
                      kontext: dict[str, Any]) -> list[dict[str, Any]]:
    """Verträge einer Gruppe; mit Nummer getrennt nach Ratenplänen o. Ä., die unter derselben Nummer laufen."""
    liste.sort(key=lambda b: b["datum"])
    if not schluessel.startswith("v|"):
        return _teil_auswerten(schluessel, liste, None, familie, nummern, kontext)
    nummer = schluessel.split("|")[1]
    aus: list[dict[str, Any]] = []
    for teil in _teile_nach_unternummer(liste, nummer, nummern["je_uid"]):
        aus += _teil_auswerten(schluessel, teil, nummer, familie, nummern, kontext)
    return aus


def _teil_auswerten(schluessel: str, liste: list[dict[str, Any]], nummer: str | None, familie: str,
                    nummern: dict[str, Any], kontext: dict[str, Any]) -> list[dict[str, Any]]:
    """Beträge clustern, Reihen trennen, Zyklus prüfen; mit Nummer Vorgeschichte und Fortsetzung ergänzen; sonst
    schwankende Beträge als „variabel“."""
    je_uid, wurzel = nummern["je_uid"], nummern["wurzel"]
    gruppe: list[dict[str, Any]] = []
    for cluster in _cluster(liste):
        for reihe in _teilreihen(cluster):
            z = zyklus_erkennen([b["datum"] for b in reihe])
            zusatz: list[dict[str, Any]] = []
            if not z:
                reihe, zusatz = _ohne_zusatz(reihe)
                z = zyklus_erkennen([b["datum"] for b in reihe]) if zusatz else None
            signatur = _signatur(reihe, je_uid)
            if not z or not _glaubwuerdig(reihe, z, signatur):
                continue
            v = _vertrag(reihe, z, schluessel, kontext, variabel=False)
            _zusatz_anhaengen(v, zusatz)
            v["_familie"], v["_signatur"] = familie, signatur
            v["_bezeichnung"] = _bezeichnung(reihe, nummer, wurzel) if nummer else ""
            gruppe.append(v)
    if nummer and gruppe:
        vergeben = {u for v in gruppe for u in v["uids"]}
        frei = [b for b in liste if b["uid"] not in vergeben]
        if _parallel(gruppe) or _luecken_gefuellt(gruppe, frei):
            # dieselbe Nummer, mehrere Reihen nebeneinander oder abweichende Beträge genau in den Lücken: bei einer
            # Zahlung je Zeitraum ist es ein Vertrag mit schwankendem Betrag (z. B. Gehalt mit Urlaubs- und
            # Weihnachtsgeld), sonst mehrere Verträge (z. B. unter einer Kundennummer)
            ganz = _variabel(liste, schluessel, nummer, familie, je_uid, wurzel, kontext)
            if ganz:
                return [ganz]
            if _parallel(gruppe):
                return gruppe
        return [_verlaengern(v, frei, je_uid, kontext) for v in sorted(gruppe, key=lambda v: -v["anzahl"])]
    if gruppe:
        return _fortsetzen(gruppe, liste, kontext)
    v = _variabel(liste, schluessel, nummer, familie, je_uid, wurzel, kontext)
    return [v] if v else []


def erkennen(buchungen: list[dict[str, Any]], kontext: dict[str, Any]) -> list[dict[str, Any]]:
    """Alle wiederkehrenden Zahlungen (Bank-Sicht, ohne Bargeld). Buchungen tragen _haupt/_unter/_name/_haendler.

    Zuerst die Gruppen mit Nummer; ergibt eine davon keinen Vertrag (z. B. die Nummer steht nur in zwei von fünf
    Buchungen), gehen ihre Buchungen zurück in die Gruppe nach Mandat bzw. Gegenpartei."""
    nummern = nummern_zuordnen(buchungen)
    je_uid = nummern["je_uid"]
    gruppen: dict[str, list[dict[str, Any]]] = {}
    familien: dict[str, Counter[str]] = {}
    basis_von: dict[str, tuple[str, str] | None] = {}

    def dazu(s: tuple[str, str], b: dict[str, Any]) -> None:
        gruppen.setdefault(s[0], []).append(b)
        familien.setdefault(s[0], Counter())[s[1]] += 1

    for b in buchungen:
        if abs(b["betrag"]) < KLEINSTBETRAG or b.get("_bargeld"):
            continue
        n = je_uid.get(b["uid"])
        basis = _gruppenschluessel(b, None)
        # Sammelhändler (Amazon & Co.): je Art laut Verwendungszweck eine eigene Gruppe, Familie bleibt (ab 1.32.0)
        if basis and not b.get("_google_vertrag") and bestellungen.haendler_buchung(b):
            basis = (f"{basis[0]}|za:{zweck_art(b.get('zweck'))}", basis[1])
        basis_von[b["uid"]] = basis
        s = _gruppenschluessel(b, n[0]) if n else basis
        if s:
            dazu(s, b)
    kandidaten: list[dict[str, Any]] = []
    for schluessel in [k for k in gruppen if k.startswith("v|")]:
        liste = gruppen.pop(schluessel)
        familie = familien.pop(schluessel).most_common(1)[0][0]
        gefunden = _gruppe_auswerten(schluessel, liste, familie, nummern, kontext)
        kandidaten += gefunden
        # was zu keinem Vertrag mit dieser Nummer gehört (z. B. ein Gewinn auf ein Los, dessen Nummer auch in der
        # jährlichen Auszahlung steht), läuft wie bisher über Mandat bzw. Gegenpartei
        vergeben = {u for v in gefunden for u in v["uids"]}
        for b in liste:
            if b["uid"] not in vergeben and (basis := basis_von.get(b["uid"])):
                dazu(basis, b)
    for schluessel, liste in gruppen.items():
        kandidaten += _gruppe_auswerten(schluessel, liste, familien[schluessel].most_common(1)[0][0], nummern,
                                        kontext)
    vertraege = _nachfolger_zusammen(kandidaten)
    vertraege += _finanzguru_ergaenzen(buchungen, vertraege, kontext)
    _namen_unterscheiden(vertraege)
    for v in vertraege:
        for feld in ("_reihe", "_z", "_zusatz", "_signatur", "_bezeichnung"):
            v.pop(feld, None)
    return vertraege


def _namen_unterscheiden(vertraege: list[dict[str, Any]]) -> None:
    """Mehrere Verträge mit gleichem Namen (z. B. nur der Versicherer für Kfz-, Unfall- und Gebäudeversicherung): Name um Art und
    Nummer aus dem Verwendungszweck ergänzen, sofern die Nummer nicht schon darin steht."""
    gleich: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for v in vertraege:
        gleich.setdefault((text_norm(v["name"]), v["richtung"]), []).append(v)
    for liste in gleich.values():
        if len(liste) < 2:
            continue
        neu: dict[int, str] = {}
        for v in liste:
            zusatz = v.get("_bezeichnung") or ""
            nummer = zusatz.rsplit(" ", 1)[-1]
            if zusatz and _nummer_norm(nummer) not in _nummer_norm(re.sub(r"[^A-Za-z0-9]", "", v["name"])):
                neu[id(v)] = f"{v['name']} {zusatz}"[:80]
        # nur, wenn der Name damit eindeutig wird (zwei Verträge unter derselben Kundennummer bleiben, wie sie sind)
        namen = Counter(text_norm(neu.get(id(v), v["name"])) for v in liste)
        for v in liste:
            if id(v) in neu and namen[text_norm(neu[id(v)])] == 1:
                v["name"] = neu[id(v)]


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
        if not z or _einkaeufe(liste):  # ab 1.33.2: verschiedene Bestellungen sind kein Vertrag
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

    Ab 1.28.2 zählt jede gemeinsame Buchung für jede bekannte Kennung, und bei Gleichstand bleibt die zuletzt vergebene
    (``zuletzt``; ohne diese Angabe die weiter vorn gemerkte – vorn stehen die Verträge des letzten Laufs). Bisher zählte
    eine Buchung nur für die zuletzt eingetragene Kennung: Hatte ein Vertrag mehrere frühere Kennungen mit denselben
    Buchungen, wechselte er je nach Reihenfolge im Speicher die Kennung – eigene Angaben und Antworten hängen an ihr.

    Gibt die neue Liste der bekannten Verträge zurück ({id: {erstmals, zuletzt, uids, name}})."""
    rang = {vid: i for i, vid in enumerate(bekannt)}
    je_uid: dict[str, list[str]] = {}
    for vid, info in bekannt.items():
        for u in dict.fromkeys(info.get("uids") or []):
            je_uid.setdefault(u, []).append(vid)

    def wert(k: str, treffer: dict[str, int]) -> tuple[int, str, int]:
        return treffer[k], str((bekannt.get(k) or {}).get("zuletzt") or ""), -rang[k]

    vergeben: set[str] = set()
    neu_bekannt: dict[str, dict[str, Any]] = {}
    for v in sorted(vertraege, key=lambda v: (-v["anzahl"], v["erste"])):
        treffer: dict[str, int] = {}
        for u in v["uids"]:
            for vid in je_uid.get(u, ()):
                if vid not in vergeben:
                    treffer[vid] = treffer.get(vid, 0) + 1
        if treffer:
            vid = max(treffer, key=lambda k: wert(k, treffer))
        else:
            vid = "v" + kurz_id(v["schluessel"], v["erste"], v["betrag"], laenge=10)
            while vid in vergeben or vid in bekannt and vid not in treffer:
                vid = "v" + kurz_id(vid, laenge=10)
        vergeben.add(vid)
        v["id"] = vid
        erstmals = (bekannt.get(vid) or {}).get("erstmals") or stand
        v["erkannt_seit"] = erstmals
        neu_bekannt[vid] = {"erstmals": erstmals, "zuletzt": stand, "uids": v["uids"][-6:], "name": v["name"]}
    # nicht mehr gefundene Verträge noch ein Jahr merken (falls sie wieder auftauchen)
    for vid, info in bekannt.items():
        if vid not in neu_bekannt and tage(info.get("erstmals") or stand, stand) < 730:
            neu_bekannt[vid] = info
    return neu_bekannt


def anpassen(vertraege: list[dict[str, Any]], anpassungen: dict[str, dict[str, Any]], stand: str | None = None
             ) -> None:
    """Eigene Angaben übernehmen: Name, Kategorie, ignorieren, Notiz, Kündigungsfrist, Laufzeitende – und das Ende
    (als beendet markiert bzw. gekündigt zum, siehe ``_ende_anwenden``)."""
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
        _ende_anwenden(v, a, stand)


def nachfrist(v: dict[str, Any]) -> int:
    """Tage nach „gekündigt zum“, in denen eine Zahlung noch als letzte gilt (z. B. Abrechnung im Nachhinein)."""
    return int(round((v.get("zyklus_tage") or 30.44) * 0.5)) + 7


def _beenden(v: dict[str, Any]) -> None:
    v["status"] = "beendet"
    v["naechste"] = None
    v["beendet_seit"] = v["letzte"]


def _ende_anwenden(v: dict[str, Any], a: dict[str, Any], stand: str | None) -> None:
    """Eigene Angaben zum Ende eines Vertrags.

    „beendet“ (Datum der letzten Zahlung beim Markieren): ab da keine Zahlung mehr erwartet. Kommt danach doch wieder
    eine, gilt die Markierung nicht mehr – der Vertrag läuft weiter (``beendet_aufgehoben``, Hinweis „wieder_gebucht“).
    „gekuendigt“ (gekündigt zum): danach keine Zahlung mehr erwartet – ``ende`` begrenzt Termine und Prognose. Ist vor
    dem Tag keine mehr fällig, gilt der Vertrag ab dem Tag (bis zum Stand des Exports) als beendet, vorher läuft er ohne
    weitere Zahlung. Kommt mehr als ``nachfrist`` Tage nach dem Tag noch eine Zahlung, zählt die Kündigung nicht
    (``weiter_nach_kuendigung``, Hinweis „nach_kuendigung“).
    """
    markiert = a.get("beendet")
    if markiert:
        bis = str(markiert)[:10] if isinstance(markiert, str) else v["letzte"]
        if v["letzte"] <= bis:
            v["beendet_eigen"] = True
            if v["status"] != "beendet":
                _beenden(v)
            return
        v["beendet_aufgehoben"] = bis
    g = str(v.get("gekuendigt") or "")[:10]
    if not g:
        return
    if v["letzte"] > plus_tage(g, nachfrist(v)):
        v["weiter_nach_kuendigung"] = True
        return
    v["ende"] = g
    if v["status"] == "beendet" or (v.get("naechste") and v["naechste"] <= g):
        return
    if stand and g <= stand:
        _beenden(v)
    else:
        v["naechste"] = None  # läuft bis zum Kündigungstag, ohne weitere Zahlung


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
