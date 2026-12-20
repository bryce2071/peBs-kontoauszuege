"""peBs-Verbund (ab 1.32.0): Hinweise mit Bezügen für die Zentrale im peBs Assistenten, Suche nach Bezügen für andere
Integrationen und Angaben, die unter einem Hinweis eingeklappt stehen (Deutung des Buchungstexts, wessen
Amazon-Konto). Ohne Home Assistant testbar.

Bezüge sind Texte „art:wert“ und in allen peBs-Integrationen gleich (Beschreibung im Repo peBs-Assistent,
docs/verbund.md): ``buchung:<uid>`` (Buchung hier), ``vertrag:<id>`` (Vertrag hier), ``bestellnr:<Nummer>``,
``vertragsnr:<Nummer>``, schwach (nur zum Anzeigen, nie zum gemeinsamen Erledigen) ``haendler:<name>``,
``konto:<name>``. ``eintrag:<Schlüssel>`` ist der Schlüssel des Eintrags im Baustein „Weitergeben“ – daran hängen
Claude-Fragen und Aufgaben aus „Als Aufgabe“.
"""

from __future__ import annotations

import re
from typing import Any

from . import bestellungen, vertraege
from .finanzguru import ohne_iban
from .hilfen import datum_de, eur, name_norm, text_norm

QUELLE_NAME = "peBs Kontoauszüge"  # wie HERKUNFT in der Karte (Schlüssel im Baustein „Weitergeben“)
# Links: Kartentyp + Parameter – den Weg zum Dashboard mit der Karte kennt die Zentrale (peBs Assistent)
KARTE = "custom:pebs-kontoauszuege-karte"
STARK = ("buchung", "vertrag", "bestellnr", "vertragsnr", "eintrag")
MAX_BUCHUNGEN_JE_HINWEIS = 12
MAX_TREFFER = 25

# Was ein Buchungstext bedeutet, wenn der Name der Gegenpartei es nicht sagt (Sammelhändler, PayPal) – erste passende
# Zeile gilt; Muster auf Gegenpartei und Verwendungszweck (klein, Umlaute ausgeschrieben)
DEUTUNG: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"amznprime|amazon prim(?:e)?\s*\*"), "Amazon-Prime-Mitgliedsbeitrag"),
    (re.compile(r"audible"), "Audible (Hörbuch-Abo oder -Kauf)"),
    (re.compile(r"kindle unlimited"), "Kindle-Unlimited-Abo"),
    (re.compile(r"amazon music|music unlimited"), "Amazon-Music-Abo"),
    (re.compile(r"prime video|amazon instant video|amazon video"), "Prime Video (Film oder Serie gekauft bzw. "
                                                                   "geliehen, oder ein Kanal-Abo)"),
    (re.compile(r"\bd\d{2}-\d{7}-\d{7}\b|amzn digital|amazon digital"),
     "Digitale Amazon-Bestellung (z. B. App, E-Book, Film)"),
    (re.compile(r"amzn mktp|amazon\.de|amazon eu|\b\d{3}-\d{7}-\d{7}\b"),
     "Amazon-Bestellung (Bestellnummer im Buchungstext)"),
    (re.compile(r"ihr einkauf bei|\bpp\.\d+\.pp\b|paypal"), "Zahlung über PayPal"),
)


def deutung(b: dict[str, Any]) -> str | None:
    text = text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")
    return next((t for m, t in DEUTUNG if m.search(text)), None)


def wg_schluessel(quelle: str, eintrag_id: str) -> str:
    """Schlüssel eines Eintrags wie PebsWeitergeben.schluessel in den Karten (FNV-1a über UTF-16, Basis 36)."""
    s = f"{quelle}|{eintrag_id}"
    h = 0x811C9DC5
    roh = s.encode("utf-16-le")
    for i in range(0, len(roh), 2):
        h ^= roh[i] | (roh[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    ziffern = "0123456789abcdefghijklmnopqrstuvwxyz"
    aus = ""
    while True:
        h, r = divmod(h, 36)
        aus = ziffern[r] + aus
        if not h:
            break
    return f"w{aus}"


def _zweck_kurz(b: dict[str, Any], laenge: int = 140) -> str:
    z = " ".join(ohne_iban(str(b.get("zweck") or "")).split())
    return z if len(z) <= laenge else z[: laenge - 1] + "…"


def vertrag_extras(vertraege: list[dict[str, Any]], buchungen: list[dict[str, Any]], bestell_ab: str | None) -> None:
    """Je Vertrag: ``deutung`` (was der Buchungstext bedeutet), ``zweck_letzter`` (Buchungstext der letzten Zahlung),
    ``bestellkonto`` (bei Sammelhändlern: stehen Bestellungen über dasselbe Mandat in der Bestellliste?)."""
    je_uid = {b["uid"]: b for b in buchungen}
    # je Mandat (Gläubiger + Mandat): Bestellungen mit Nummer – bekannt in der Bestellliste oder nicht
    zaehl: dict[tuple[str, str], dict[str, int]] = {}
    for b in buchungen:
        if not b.get("_bestellnr") or not b.get("mandat") or b["betrag"] >= 0 or b.get("_beitrag"):
            continue
        if bestell_ab and b["datum"] < bestell_ab:
            continue  # vor der Bestellliste fehlen Bestellungen zwangsläufig
        z = zaehl.setdefault((str(b.get("glaeubiger") or ""), str(b.get("mandat"))), {"bekannt": 0, "unbekannt": 0})
        if b.get("_bestellnr_fremd"):
            z["unbekannt"] += 1
        elif (b.get("_bestellung") or {}).get("art") == "nummer":
            z["bekannt"] += 1
    for v in vertraege:
        reihe = sorted((je_uid[u] for u in v.get("uids") or [] if u in je_uid), key=lambda b: b["datum"])
        if not reihe:
            continue
        letzte = reihe[-1]
        v["zweck_letzter"] = _zweck_kurz(letzte)
        v["deutung"] = deutung(letzte)
        if letzte.get("mandat") and bestellungen.haendler_buchung(letzte):
            z = zaehl.get((str(letzte.get("glaeubiger") or ""), str(letzte.get("mandat"))))
            if z and z["bekannt"]:
                v["bestellkonto"] = {**z, "ab": bestell_ab, "eigen": True,
                                     "text": f"{z['bekannt']} Bestellung{'en' if z['bekannt'] != 1 else ''} über "
                                             "dieses Lastschrift-Mandat stehen in deiner Bestellliste – also dein "
                                             "Konto beim Händler."}
            elif z and z["unbekannt"] >= 2:
                v["bestellkonto"] = {**z, "ab": bestell_ab, "eigen": False,
                                     "text": f"Keine der {z['unbekannt']} Bestellungen über dieses Lastschrift-Mandat"
                                             f"{f' seit {datum_de(bestell_ab)}' if bestell_ab else ''} steht in deiner "
                                             "Bestellliste – vermutlich ein anderes Konto beim Händler (z. B. von "
                                             "jemandem im Haushalt)."}


def google_nr(b: dict[str, Any]) -> str:
    """Bestellnummer des zugeordneten Google-Belegs ohne die Nummer der Verlängerung („GPA.…..3“ → „GPA.…“) – so
    schreibt sie auch peBs Google Play (ab 1.4.0) je Abo."""
    nr = str((b.get("_google") or {}).get("nr") or "").split("..")[0].strip()
    return re.sub(r"\s+", "", nr).upper() if len(re.sub(r"[^A-Za-z0-9]", "", nr)) >= 5 else ""


def vertragsnummern_bezuege(reihe: list[dict[str, Any]]) -> list[str]:
    """Vertrags-/Kundennummern, die in den letzten Zahlungen eines Vertrags immer wieder stehen (ab 1.35.0) – als
    ``vertragsnr:`` (nur Buchstaben und Ziffern, groß, wie in allen peBs-Integrationen). So erkennt die Zentrale z. B.
    „Teurer: …“ hier und den Befund „Beitrag +…“ in peBs Versicherungen & Verträge als dieselbe Sache."""
    letzte = reihe[-6:]
    zaehl: dict[str, int] = {}
    for b in letzte:
        for n in set(vertraege.vertragsnummern(b.get("zweck"))[0]):
            k = re.sub(r"[^A-Za-z0-9]", "", str(n)).upper()
            if len(k) >= 5:
                zaehl[k] = zaehl.get(k, 0) + 1
    return [f"vertragsnr:{k}" for k, c in sorted(zaehl.items(), key=lambda x: -x[1]) if c * 2 >= len(letzte)][:3]


def hinweis_bezuege(hinweise: list[dict[str, Any]], vertraege: list[dict[str, Any]],
                    buchungen: list[dict[str, Any]]) -> None:
    """``bezuege`` und ``schluessel`` je Hinweis (für die Zentrale und den Baustein „Dazu in anderen Integrationen“)."""
    je_uid = {b["uid"]: b for b in buchungen}
    je_vertrag = {v["id"]: v for v in vertraege}
    for h in hinweise:
        uids: list[str] = []
        bez: list[str] = []
        ids = [h["vertrag"]] if h.get("vertrag") else list(h.get("vertraege") or [])
        for vid in ids:
            v = je_vertrag.get(vid)
            if not v:
                continue
            bez.append(f"vertrag:{vid}")
            reihe = sorted((je_uid[u] for u in v.get("uids") or [] if u in je_uid), key=lambda b: b["datum"])
            uids += [b["uid"] for b in reihe[-MAX_BUCHUNGEN_JE_HINWEIS:]]
            bez += vertragsnummern_bezuege(reihe)
            if v.get("name"):
                bez.append(f"haendler:{name_norm(v['name'])}")
        uids += list(h.get("buchungen") or []) + list((h.get("filter") or {}).get("ids") or [])
        for u in dict.fromkeys(uids):
            b = je_uid.get(u)
            if not b:
                continue
            bez.append(f"buchung:{u}")
            if b.get("_bestellnr"):
                bez.append(f"bestellnr:{b['_bestellnr']}")
            if g := google_nr(b):  # ab 1.36.0: Bestellnummer des Google-Belegs (peBs Google Play)
                bez.append(f"bestellnr:{g}")
        if h.get("konto"):
            bez.append(f"konto:{h['konto']}")
        h["bezuege"] = list(dict.fromkeys(bez))
        h["schluessel"] = wg_schluessel(QUELLE_NAME, f"hinweis:{h['id']}")


def status(h: dict[str, Any]) -> str:
    """offen | erledigt | ignoriert | spaeter – wie pruefungen.antworten_anwenden es sieht."""
    a = h.get("antwort") or {}
    if h.get("offen", True):
        return "offen"
    return {"ignorieren": "ignoriert", "spaeter": "spaeter"}.get(a.get("art"), "erledigt")


def eintraege(hinweise: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Einträge für die Zentrale (Dienst ``verbund_eintraege``): offene und beantwortete Hinweise."""
    aus = []
    for h in hinweise:
        a = h.get("antwort") or {}
        aus.append({"id": h["id"], "art": "hinweis", "thema": h.get("art"), "titel": h.get("titel"),
                    "text": h.get("text"), "status": status(h), "schwere": h.get("schwere"), "datum": h.get("datum"),
                    "zeit": a.get("zeit"), "bezuege": h.get("bezuege") or [], "schluessel": h.get("schluessel"),
                    "verbund": a.get("verbund"),
                    "link": {"karte": KARTE, "parameter": {"pebs_hinweis": h["id"]}}})
    return aus


def _bezug(teil: str) -> tuple[str, str] | None:
    art, _, wert = str(teil or "").partition(":")
    return (art.strip().lower(), wert.strip()) if art and wert.strip() else None


def suchen(buchungen: list[dict[str, Any]], vertraege: list[dict[str, Any]], bezuege: list[str]
           ) -> list[dict[str, Any]]:
    """Buchungen und Verträge zu Bezügen anderer Integrationen (Dienst ``verbund_suchen``): je Treffer titel, text,
    datum, betrag, bezug (welcher Bezug passte), stark (gemeinsames Erledigen möglich), link."""
    wunsch = [x for x in (_bezug(t) for t in bezuege or []) if x]
    if not wunsch:
        return []
    je_uid = {b["uid"]: b for b in buchungen}
    treffer: list[dict[str, Any]] = []
    gesehen: set[str] = set()

    def buchung_treffer(b: dict[str, Any], bezug: str) -> None:
        if b["uid"] in gesehen or len(treffer) >= MAX_TREFFER:
            return
        gesehen.add(b["uid"])
        name = b.get("_name_eigen") or b.get("_name") or b.get("gegenpartei") or "Buchung"
        teile = [datum_de(b["datum"]), b.get("konto"), _zweck_kurz(b, 110)]
        if b.get("_vertrag_name"):
            teile.append(f"Vertrag: {b['_vertrag_name']}")
        treffer.append({"art": "buchung", "id": b["uid"], "titel": f"{name} {eur(b['betrag'])}",
                        "text": " · ".join(t for t in teile if t), "datum": b["datum"], "betrag": b["betrag"],
                        "bezug": bezug, "stark": bezug.split(":", 1)[0] in STARK,
                        "link": {"karte": KARTE, "parameter": {"pebs_suche": b["uid"]}}})

    for art, wert in wunsch:
        bezug = f"{art}:{wert}"
        if art == "buchung" and wert in je_uid:
            buchung_treffer(je_uid[wert], bezug)
        elif art == "vertrag":
            v = next((x for x in vertraege if x.get("id") == wert), None)
            if v and len(treffer) < MAX_TREFFER:
                treffer.append({"art": "vertrag", "id": v["id"], "titel": f"Vertrag: {v['name']}",
                                "text": f"{eur(v['betrag'])} {v['zyklus']} · {v.get('konto') or ''} · "
                                        f"seit {datum_de(v['erste'])}", "betrag": v["betrag"], "bezug": bezug,
                                "stark": True, "link": {"karte": KARTE, "parameter": {"pebs_vertrag": v["id"]}}})
        elif art in ("bestellnr", "vertragsnr", "rechnungsnr"):
            muster = re.sub(r"[^a-z0-9]", "", wert.lower())
            if len(muster) < 5:
                continue
            for b in buchungen:
                # ab 1.34.0 auch die über peBs Bestellliste zugeordnete Bestellung (PayPal, Karte – ohne Nummer im Text)
                zugeordnet = (b.get("_bestellung") or {}).get("nr") if art == "bestellnr" else ""
                if art == "bestellnr" and not zugeordnet:
                    zugeordnet = google_nr(b)  # ab 1.36.0: Google-Beleg (Bestellnummer ohne „..N“)
                if muster in re.sub(r"[^a-z0-9]", "", text_norm(b.get("zweck"))) or (
                        zugeordnet and muster in re.sub(r"[^a-z0-9]", "", str(zugeordnet).lower())):
                    buchung_treffer(b, bezug)
        elif art == "haendler":
            n = name_norm(wert)
            if not n:
                continue
            reihe = [b for b in buchungen if name_norm(b.get("_name") or b.get("gegenpartei")) == n]
            for b in sorted(reihe, key=lambda b: b["datum"], reverse=True)[:5]:
                buchung_treffer(b, bezug)
    return treffer
