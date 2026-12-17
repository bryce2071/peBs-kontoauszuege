"""Kassenzettel aus peBs Einkäufe: Bon ↔ Buchung zuordnen und die Buchung nach den Kategorien der Artikel aufteilen.

Die Bons kommen vom Dienst ``pebs_einkaeufe.bons``: je Bon Laden (mit Wörtern, an denen man ihn im Kontoauszug
erkennt), Tag, Summe, per Karte bezahlter Betrag und die Aufteilung auf Kategorien („Haupt/Unter“, „“ = Kategorie der
Buchung bleibt). Zugeordnet wird eine Kartenzahlung mit genau diesem Betrag 0–7 Tage nach dem Einkauf (am liebsten mit
dem Laden im Text, sonst nur, wenn sie eindeutig ist und höchstens 4 Tage später kam) – je Bon eine Buchung.

Aufteilen: Die Buchung selbst bleibt in der Liste (Sicht der Bank, mit dem Bon), für die Auswertung zählen stattdessen
ihre Teile – wie bei einer in Finanzguru aufgeteilten Buchung. Die Teile sind Kopien mit eigener Kategorie und
centgenauem Betrag (zusammen genau der Betrag der Buchung), ``split`` „Teilbuchung“ und ``_bon_teil``; die Buchung
bekommt ``_analyse = False`` und ``_bon_aufgeteilt``. Eine eigene Kategorie an der Buchung geht vor – dann wird nicht
aufgeteilt. Ohne Home Assistant testbar.
"""

from __future__ import annotations

import re
from typing import Any

from .hilfen import plus_tage, r2, tage, text_norm

FENSTER = (-1, 7)  # Tage vom Einkauf bis zur Buchung
FENSTER_OHNE_NAMEN = 4  # ohne den Laden im Text nur, wenn die Buchung eindeutig und so früh kam
TEIL_TRENNER = ":t"  # Kennung eines Teils: <Kennung der Buchung>:t<Nummer>


def _text(b: dict[str, Any]) -> str:
    return " " + re.sub(r"[^a-z0-9 ]+", " ", text_norm(f"{b.get('gegenpartei') or ''} {b.get('zweck') or ''}")) + " "


def _laden_passt(b: dict[str, Any], woerter: list[str]) -> bool:
    text = _text(b)
    for w in woerter:
        w = re.sub(r"[^a-z0-9 ]+", " ", text_norm(w)).strip()
        if w and (f" {w} " in text or (len(w) >= 5 and w in text.replace(" ", ""))):
            return True
    return False


def zuordnen(buchungen: list[dict[str, Any]], bons: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """uid → Bon (mit ``grund`` laden|eindeutig und ``tage``). Je Bon höchstens eine Buchung und umgekehrt."""
    nach_cent: dict[int, list[dict[str, Any]]] = {}
    for b in buchungen:
        if b.get("betrag") is None or b["betrag"] >= 0 or b.get("_umbuchung") or b.get("split") or b.get("_bon_teil"):
            continue
        nach_cent.setdefault(round(-b["betrag"] * 100), []).append(b)
    kandidaten: list[tuple[tuple[int, int, int], str, dict[str, Any], str, int]] = []
    for bon in bons:
        karte = bon.get("karte")
        if not isinstance(karte, (int, float)) or karte <= 0 or not bon.get("datum"):
            continue
        liste = []
        for b in nach_cent.get(round(karte * 100), []):
            t = tage(bon["datum"], b["datum"])
            if FENSTER[0] <= t <= FENSTER[1]:
                liste.append((b, t, _laden_passt(b, bon.get("woerter") or [])))
        mit_laden = [x for x in liste if x[2]]
        for b, t, laden in mit_laden or liste:
            if not laden and (len(liste) > 1 or t > FENSTER_OHNE_NAMEN or t < 0):
                continue
            kandidaten.append(((0 if laden else 1, abs(t), 0), b["uid"], bon, "laden" if laden else "eindeutig", t))
    kandidaten.sort(key=lambda k: (k[0], k[2]["datum"], k[2]["id"]))
    aus: dict[str, dict[str, Any]] = {}
    vergeben: set[str] = set()
    for _rang, uid, bon, grund, t in kandidaten:
        if uid in aus or bon["id"] in vergeben:
            continue
        aus[uid] = {**bon, "grund": grund, "tage": t}
        vergeben.add(bon["id"])
    return aus


def teile_berechnen(betrag: float, aufteilung: list[dict[str, Any]], summe: float | None,
                    kategorie_buchung: str) -> list[dict[str, Any]]:
    """Betrag der Buchung (negativ) nach der Aufteilung des Bons verteilen – centgenau, gleiche Kategorien
    zusammengefasst; „“ = Kategorie der Buchung. Rückgabe [{kategorie, betrag}] (Beträge mit dem Vorzeichen der
    Buchung), leer, wenn nichts aufzuteilen ist."""
    teile: dict[str, float] = {}
    for x in aufteilung or []:
        k = str(x.get("kategorie") or "") or kategorie_buchung
        if not isinstance(x.get("betrag"), (int, float)):
            continue
        teile[k] = teile.get(k, 0.0) + float(x["betrag"])
    gesamt = sum(teile.values())
    if not teile or gesamt <= 0:
        return []
    if len(teile) == 1 and next(iter(teile)) == kategorie_buchung:
        return []
    cent = round(abs(betrag) * 100)
    roh = {k: cent * v / gesamt for k, v in teile.items()}
    ganz = {k: int(v) if v >= 0 else -int(-v) for k, v in roh.items()}
    rest = cent - sum(ganz.values())
    # Rest-Cents an die Teile mit dem größten Nachkommaanteil
    for k in sorted(roh, key=lambda x: roh[x] - ganz[x], reverse=True)[:max(0, rest)]:
        ganz[k] += 1
    vorzeichen = -1 if betrag < 0 else 1
    return [{"kategorie": k, "betrag": round(vorzeichen * c / 100, 2)}
            for k, c in sorted(ganz.items(), key=lambda x: -x[1]) if c]


def ist_teil(uid: str) -> bool:
    return TEIL_TRENNER in str(uid or "")


def bon_kurz(bon: dict[str, Any]) -> dict[str, Any]:
    """Was an der Buchung zum Bon steht (Karte, Suche, andere Integrationen)."""
    return {k: bon.get(k) for k in ("id", "haendler", "datum", "uhrzeit", "summe", "karte", "bar", "gutschein",
                                     "anzahl", "artikel", "mehr", "dok", "paperless_id", "stimmt", "grund", "tage")
            if bon.get(k) is not None}


def zuordnung_fuer_einkaeufe(buchungen: list[dict[str, Any]], zuordnung: dict[str, dict[str, Any]]
                             ) -> dict[str, dict[str, Any]]:
    """Für peBs Einkäufe: Bon → Buchung (Kennung, Tag, Konto, Betrag, Name)."""
    nach_uid = {b["uid"]: b for b in buchungen}
    aus = {}
    for uid, bon in zuordnung.items():
        b = nach_uid.get(uid)
        if b is None:
            continue
        aus[bon["id"]] = {"uid": uid, "datum": b["datum"], "konto": b.get("konto") or "", "betrag": b["betrag"],
                          "name": b.get("_name_eigen") or b.get("_name") or b.get("gegenpartei") or "",
                          "grund": bon.get("grund") or "", "aufgeteilt": bool(b.get("_bon_aufgeteilt"))}
    return aus


def uebersicht(buchungen: list[dict[str, Any]], bons: list[dict[str, Any]], zuordnung: dict[str, dict[str, Any]],
               stand: str) -> dict[str, Any]:
    """Für die Karte: wie viele Bons es gibt, wie viele einer Buchung zugeordnet sind, welche Kartenzahlungen keine
    Buchung haben (älter als 7 Tage) und was bar bezahlt wurde (Bargeld-Abhebungen aufgeschlüsselt, 12 Monate)."""
    zugeordnet = {bon["id"] for bon in zuordnung.values()}
    seit = plus_tage(stand, -365)
    bar: dict[str, float] = {}
    bar_bons = 0
    ohne = []
    for bon in bons:
        if bon.get("datum", "") >= seit and (bon.get("bar") or 0) > 0:
            bar_bons += 1
            anteil = (bon["bar"] / bon["summe"]) if bon.get("summe") else 0
            for x in bon.get("aufteilung") or []:
                k = str(x.get("kategorie") or "") or "Sonstiges/nicht zugeordnet"
                bar[k] = bar.get(k, 0.0) + float(x.get("betrag") or 0) * anteil
        if (bon.get("karte") or 0) > 0 and bon["id"] not in zugeordnet and bon.get("datum") and \
                tage(bon["datum"], stand) > FENSTER[1]:
            ohne.append({"id": bon["id"], "haendler": bon.get("haendler"), "datum": bon["datum"],
                         "karte": bon.get("karte")})
    aufgeteilt = sum(1 for b in buchungen if b.get("_bon_aufgeteilt"))
    return {
        "bons": len(bons), "zugeordnet": len(zugeordnet), "aufgeteilt": aufgeteilt,
        "ohne_buchung": sorted(ohne, key=lambda x: x["datum"], reverse=True)[:20], "ohne_anzahl": len(ohne),
        "bar_bons": bar_bons, "bar": sorted(([k, r2(v)] for k, v in bar.items() if abs(v) >= 0.005),
                                            key=lambda x: -x[1]),
        "bar_summe": r2(sum(bar.values())),
    }
