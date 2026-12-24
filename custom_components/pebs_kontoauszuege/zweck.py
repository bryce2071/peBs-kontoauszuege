"""Wofür war die Buchung? (ab 1.43.0) – der wirkliche Verwendungszweck, auch wenn die Bank keinen nennt.

Die Bank liefert oft nur den Ladennamen, eine Nummer oder nichts. ``ermitteln`` sucht deshalb der Reihe nach und nennt
die Quelle:

- ``notiz``      eigene Notiz an der Buchung
- ``beleg``      Google-Beleg, Bestellung, Mail des Händlers, PayPal-Mail, Kassenzettel, zugeordnete Rechnung
- ``bank``       der Verwendungszweck der Bank sagt selbst, worum es geht
- ``name``       der Name der Buchung sagt es (z. B. „Darlehen …“, „Sparrate …“)
- ``vertrag``    erkannter Vertrag mit aussagekräftiger Kategorie
- ``kategorie``  nur die Kategorie (Tanken, Lebensmittel) – grob, was gekauft wurde, steht nirgends
- ``umbuchung``  Geld zwischen eigenen Konten
- ``unklar``     nichts gefunden

Nur Anzeige, Suche und Filter. Ohne Home Assistant testbar.
"""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

from .hilfen import monat, monat_plus, r2, text_norm

# Wörter, die für sich sagen, worum es geht
_SAGT = re.compile(
    r"miet|darlehen|kredit|tilgung|leasing|steuer|gebuehr|beitrag|versicher|krankenvers|spar(?:en|rate|plan)|dauerauftrag|"
    r"gehalt|\blohn|kindergeld|familienkasse|taschengeld|geschenk|spende|strom|\bgas\b|wasser|abschlag|heizung|ticket|"
    r"abo\b|abonnement|mitglied|kurs\b|unterricht|orchester|musikverein|tanzschule|klassen|schul|ausbildung|bildung|"
    r"fahrt|reise|urlaub|hotel|parken|parkhaus|tanken|laden\b|rueckzahlung|erstattung|gutschrift|ruecklast|widerspruch|"
    r"zinsen|dividende|gewinn|\blos\b|kreditkartenabrechnung|aufladung|bargeld|auszahlung|abhebung|kaution|anzahlung|"
    r"reparatur|wartung|garantie|arzt|zahn|apotheke|rezept|behandlung|mobilfunk|\bdsl\b|telefon|ratenplan|rundfunk|"
    r"flohmarkt|geburtstag|weihnacht|hochzeit|ostern|kuchen|essen|getraenke|pizza|trikot|umbuchung|uebertrag|puffer|"
    r"werbeflaeche|rate \d|lizenz|software|domain|hosting|prime\b|amznprime|securego|abschluss per|ausgleich")
# Technik der Buchung, Bank- und Firmenzusätze: sagt nicht, worum es geht
_LEER = set("""ihr ihre ihreinkauf einkauf kauf bei der die das den dem und mit von vom fuer fur per an am im in auf aus
gmbh gmbhco co kg kgaa ag se ltd limited inc llc sca cie sarl eur euro usd paypal pp europe ireland luxembourg
deutschland germany visa mastercard maestro girocard card karte kartenzahlung debitkarte lastschrift basislastschrift
basislastschriftsvwz sepa othr sonstige sonstiger zahlung zahlungen ueberweisung echtzeit uhr ref mandat mref end to eref
cred kref svwz abwa abwe abweichender auftraggeber datum uhrzeit de deu www com http https shop store online payment
payments purchase umsatz marketplace mktp amzn amz amazon ebay niederlassung filiale zweigniederlassung vertrieb iban bic
abbuchung konto stand sagt danke dankt dankend erhalten pay kundennummer kunden nummer rechnung rechnungsnr rechnungsnummer
beleg belegnr vertrag vertragsnr txid tan pflichtig nicht nzh rgn west bank app notprovided angegeben keine none ihren
bonuspunkte kartenbasierter bezahlung bestellung bestellnr order""".split())
# Kategorien, die nur „irgendetwas gekauft“ bedeuten
_GROB = re.compile(r"^\W*$|zuordnen|sonstige|online|^shopping$|^amazon$|^sparen$|unbekannt|^bankueberweisung|"
                   r"kreditkartenabrechnung|^lifestyle$|^freizeit$|^ausgaben$|^einnahmen$")
# Hier sagt der Laden nicht, was gekauft wurde – die übliche Kategorie eines Ladens gilt nicht
_SAMMEL = re.compile(r"amazon|amzn|paypal|temu|shein|ebay|klarna|aliexpress|zalando|\botto\b|refund|ueberweisung|bargeld")
_BESTELLNR = re.compile(r"\b[D\d]\d\d-\d{7}-\d{7}\b")
UEBLICH_MIND, UEBLICH_ANTEIL = 4, 0.7  # so oft und zu diesem Anteil dieselbe Kategorie beim selben Laden


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text_norm(s)).strip()


def _liste(namen: list[Any], mehr: int = 0, hoechstens: int = 3) -> str:
    namen = [" ".join(str(n).split()) for n in namen if str(n or "").strip()]
    rest = max(0, len(namen) - hoechstens) + int(mehr or 0)
    return "; ".join(n[:120] for n in namen[:hoechstens]) + (f" +{rest}" if namen and rest else "")


def _beleg(b: dict[str, Any]) -> tuple[str, str] | None:
    """(Text, woher) aus einem Beleg."""
    g = b.get("_google") or {}
    if g.get("produkt"):
        return str(g["produkt"]), "Google-Beleg"
    x = b.get("_bestellung") or {}
    if t := _liste(x.get("artikel") or [], x.get("mehr") or 0):
        return t, f"Bestellung {x.get('shop') or ''}".strip()
    x = b.get("_haendler_beleg") or {}
    if x.get("artikel"):
        return str(x["artikel"]), f"Mail von {x.get('haendler')}"
    x = b.get("_einkauf") or {}
    if t := _liste(x.get("artikel") or [], x.get("mehr") or 0):
        return t, "Kassenzettel"
    x = b.get("_paypal_beleg") or {}
    if t := x.get("artikel") or x.get("mitteilung") or _liste((x.get("kauf") or {}).get("artikel") or []):
        return str(t), "PayPal-Mail"
    for x in b.get("_belege") or []:
        if x.get("titel"):
            return str(x["titel"])[:160], str(x.get("art") or "Rechnung")
    return None


def _bank_text(b: dict[str, Any]) -> bool | None:
    """True: sagt klar, worum es geht; False: vielleicht (eigene Wörter); None: nur Name, Nummern, Technik."""
    zweck = _norm(b.get("zweck"))
    if not zweck:
        return None
    name = _norm(f"{b.get('gegenpartei')} {b.get('_name_eigen') or ''}")
    ohne = " ".join(w for w in zweck.split() if w not in name.split())
    if _SAGT.search(ohne) or _SAGT.search(zweck) and not re.search(r"\d\d \d\d(?: \d\d)? uhr", zweck):
        return True
    if re.search(r"\d{1,2}:\d{2}(?::\d{2})? Uhr|\d{2}\.\d{2}\.\d{4} ?\d{2}\.\d{2}\.\d{2}", str(b.get("zweck"))) \
            or b.get("umsatzart") == "Kartenzahlung":
        return None  # Kartenzahlung: nur Laden, Ort und Uhrzeit
    eng = name.replace(" ", "")
    woerter = {w for w in zweck.split() if len(w) > 3 and not re.search(r"\d", w) and w not in _LEER and w not in eng}
    return False if len(woerter) >= 2 else None


def ermitteln(b: dict[str, Any]) -> dict[str, str]:
    """{art, text, quelle} für eine Buchung (Felder nach gesamt.berechnen)."""
    if n := str(b.get("_notiz") or b.get("notiz") or "").strip():
        return {"art": "notiz", "text": n[:200], "quelle": "deine Notiz"}
    if x := _beleg(b):
        text, quelle = x
        if (b.get("betrag") or 0) > 0 and not b.get("_umbuchung"):
            text = f"Erstattung: {text}"
        aus = {"art": "beleg", "text": text, "quelle": quelle}
        if (b.get("_haendler_beleg") or {}).get("zuordnung") == "serie" and quelle.startswith("Mail von"):
            aus["quelle"] += ", vermutlich"
        return aus
    if p := b.get("_zweck_paar"):
        return dict(p)
    bank = _bank_text(b)
    if bank:
        return {"art": "bank", "text": "", "quelle": "Bank"}
    name = str(b.get("_name_eigen") or b.get("gegenpartei") or "").strip()
    if name and _SAGT.search(_norm(name)):
        return {"art": "name", "text": name, "quelle": "Name der Buchung"}
    haupt, unter = str(b.get("_haupt") or ""), str(b.get("_unter") or "")
    grob = next((k for k in (unter, haupt) if not _GROB.search(text_norm(k))), "")
    if not grob and "freizeitausgaben" in text_norm(unter):
        grob = "Freizeit"
    if b.get("_beitrag"):
        return {"art": "bank", "text": "Mitgliedsbeitrag", "quelle": "Bank"}
    if grob and b.get("_vertrag_name"):
        return {"art": "vertrag", "text": f"{b['_vertrag_name']} – {grob}", "quelle": "erkannter Vertrag"}
    if b.get("_umbuchung") and not _BESTELLNR.search(str(b.get("zweck") or "")):
        return {"art": "umbuchung", "text": "Umbuchung zwischen deinen Konten", "quelle": "Umbuchung"}
    if grob:
        return {"art": "kategorie", "text": grob, "quelle": "laut Kategorie"}
    if bank is False:
        return {"art": "bank", "text": "", "quelle": "Bank"}
    return {"art": "unklar", "text": "", "quelle": "", "grund": _grund(b)}


def _grund(b: dict[str, Any]) -> str:
    """Warum sich nichts finden ließ – und wo man selbst nachsehen kann."""
    wer = _norm(f"{b.get('gegenpartei')} {b.get('_paypal_fuer') or ''}")
    if m := _BESTELLNR.search(str(b.get("zweck") or "")):
        return f"keine Mail zur Bestellung {m.group(0)} im Postfach – vermutlich ein anderes Amazon-Konto"
    if "amazon" in wer or "amzn" in wer:
        return "keine Amazon-Bestellung mit diesem Betrag im Postfach"
    if b.get("_paypal_fremd"):
        name = b["_paypal_fremd"].get("name")
        return f"lief über {f'das PayPal-Konto „{name}“' if name else 'ein anderes PayPal-Konto'} – dessen Mails kommen nicht an"
    if b.get("_paypal_ohne_beleg") or "paypal" in wer:
        return "PayPal nennt keinen Händler, und es gibt keine Mail dazu"
    if (b.get("betrag") or 0) > 0:
        return "der Absender hat nichts dazu geschrieben"
    if not str(b.get("zweck") or "").strip():
        return "die Bank hat keinen Text geliefert"
    return "die Bank nennt nur den Laden, nicht den Einkauf"


def _ueblich(buchungen: list[dict[str, Any]]) -> dict[str, str]:
    """Laden → Kategorie, die dort fast immer steht (nicht bei Händlern, die alles verkaufen)."""
    je: dict[str, Counter[str]] = {}
    for b in buchungen:
        name = _norm(b.get("gegenpartei"))
        if name and not b.get("_umbuchung") and not b.get("_bon_teil") and not _SAMMEL.search(name):
            f = b["_zweck_fund"]
            je.setdefault(name, Counter())[f["text"] if f["art"] == "kategorie" else ""] += 1
    aus = {}
    for name, z in je.items():
        text, n = max(((t, n) for t, n in z.items() if t), key=lambda x: x[1], default=("", 0))
        if n >= UEBLICH_MIND and n >= UEBLICH_ANTEIL * z.total():
            aus[name] = text
    return aus


def setzen(buchungen: list[dict[str, Any]]) -> None:
    """Setzt ``_zweck_fund`` an jeder Buchung; Abbuchungen für PayPal übernehmen ihn von der Zahlung im PayPal-Konto."""
    je = {}
    for b in buchungen:
        b.pop("_zweck_paar", None)
        b["_zweck_fund"] = je[b["uid"]] = ermitteln(b)
    ueblich = _ueblich(buchungen)
    for b in buchungen:
        if b["_zweck_fund"]["art"] == "unklar" and (t := ueblich.get(_norm(b.get("gegenpartei")))):
            b["_zweck_fund"] = je[b["uid"]] = {"art": "kategorie", "text": t, "quelle": "wie sonst bei diesem Laden"}
    for b in buchungen:
        p = b.get("_paar") or {}
        z = je.get(p.get("id")) if p.get("rolle") == "abbuchung" else None
        if z and z["art"] not in ("umbuchung", "bank") and b["_zweck_fund"]["art"] not in ("notiz", "beleg"):
            b["_zweck_paar"] = z
            b["_zweck_fund"] = dict(z)


def fund(b: dict[str, Any]) -> dict[str, str]:
    """Für die Karte: Belege des peBs Assistenten kommen ohne neue Auswertung dazu – dann neu ermitteln."""
    alt = b.get("_zweck_fund")
    if alt is None or b.get("_belege") and alt["art"] not in ("notiz", "beleg"):
        return ermitteln(b)
    return alt


def such_text(b: dict[str, Any]) -> str:
    return str((b.get("_zweck_fund") or {}).get("text") or "")


def uebersicht(buchungen: list[dict[str, Any]], stand: str) -> dict[str, Any]:
    """Für die Karte: wie viele Buchungen einen Zweck haben, und die unklaren je Empfänger (häufigste zuerst)."""
    echte = [b for b in buchungen if not b.get("_bon_teil")]
    arten = Counter(b["_zweck_fund"]["art"] for b in echte)
    unklar = [b for b in echte if b["_zweck_fund"]["art"] == "unklar"]
    je: dict[str, list[dict[str, Any]]] = {}
    for b in unklar:
        je.setdefault(str(b.get("_paypal_fuer") or b.get("_name_eigen") or b.get("gegenpartei") or "ohne Namen"), []).append(b)
    gruppen = [{"name": n, "anzahl": len(x), "summe": r2(sum(abs(b["betrag"]) for b in x)),
                "von": min(b["datum"] for b in x), "bis": max(b["datum"] for b in x)}
               for n, x in sorted(je.items(), key=lambda k: (-len(k[1]), k[0]))]
    ab = f"{monat_plus(monat(stand), -11)}-01"
    return {"gesamt": len(echte), "arten": dict(arten), "unklar": len(unklar),
            "unklar_12m": sum(1 for b in unklar if b["datum"] >= ab), "ab_12m": ab,
            "gruppen": gruppen[:40], "gruppen_mehr": max(0, len(gruppen) - 40)}
