"""Kleine Hilfen ohne Home Assistant: Datum, Beträge, Namen."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import statistics
from typing import Any

MONATSNAMEN = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
               "November", "Dezember")


def tag(iso: str | dt.date) -> dt.date:
    if isinstance(iso, dt.date):
        return iso
    return dt.date.fromisoformat(str(iso)[:10])


def monat(iso: str) -> str:
    return str(iso)[:7]


def monat_plus(m: str, n: int) -> str:
    j, mo = int(m[:4]), int(m[5:7])
    gesamt = j * 12 + (mo - 1) + n
    return f"{gesamt // 12:04d}-{gesamt % 12 + 1:02d}"


def monate_zwischen(von: str, bis: str) -> list[str]:
    aus, m = [], monat(von)
    while m <= monat(bis):
        aus.append(m)
        m = monat_plus(m, 1)
    return aus


def monatsname(m: str, kurz: bool = False) -> str:
    name = MONATSNAMEN[int(m[5:7]) - 1]
    return (name[:3] if kurz else name) + f" {m[:4]}"


def plus_tage(iso: str, n: int) -> str:
    return (tag(iso) + dt.timedelta(days=n)).isoformat()


def plus_monate(iso: str, n: int, tag_im_monat: int | None = None) -> str:
    """Datum n Monate später; der Tag wird auf das Monatsende begrenzt (31.01. + 1 Monat = 28./29.02.)."""
    d = tag(iso)
    m = monat_plus(d.isoformat()[:7], n)
    j, mo = int(m[:4]), int(m[5:7])
    letzter = (dt.date(j + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(j, mo, min(tag_im_monat or d.day, letzter)).isoformat()


def tage(a: str, b: str) -> int:
    """Tage von a bis b."""
    return (tag(b) - tag(a)).days


def r2(x: float | None) -> float | None:
    return None if x is None else round(float(x) + 0.0, 2)


def eur(x: float | None, nachkomma: int = 2) -> str:
    if x is None:
        return "–"
    s = f"{abs(x):,.{nachkomma}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if x < 0 else "") + s + " €"


def prozent(x: float | None, nachkomma: int = 0) -> str:
    if x is None:
        return "–"
    return f"{x * 100:.{nachkomma}f}".replace(".", ",") + " %"


def median(werte: list[float]) -> float | None:
    w = [x for x in werte if x is not None]
    return statistics.median(w) if w else None


def kurz_id(*teile: Any, laenge: int = 10) -> str:
    return hashlib.sha1("|".join(str(t) for t in teile).encode()).hexdigest()[:laenge]


_UMLAUTE = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("é", "e"), ("è", "e"), ("á", "a"), ("à", "a"))
_RECHTSFORM = re.compile(
    r"\b(?:gmbh|mbh|ag|se|kg|kgaa|co|ohg|gbr|ug|ev|e\s?v|eg|vvag|ltd|limited|inc|llc|sarl|sa|s\s?a|bv|nv|n\s?v|plc|"
    r"holding|deutschland|germany|europe|european|europa|international|payments?|services?|online|zweigniederlassung|"
    r"niederlassung|filiale|und|the|of|www|de|com|net|org|eu|einzelhandel|vertrieb|gesellschaft|ireland|irland|"
    r"luxembourg|luxemburg|netherlands|nederland|uk|emea|sarl|sca|cie|et)\b")


def text_norm(s: Any) -> str:
    t = str(s or "").lower()
    for a, b in _UMLAUTE:
        t = t.replace(a, b)
    return t


def name_norm(s: Any, woerter: int = 3) -> str:
    """Gegenpartei vergleichbar machen: „Telekom Deutschland GmbH“ → „telekom“."""
    t = text_norm(s)
    t = re.sub(r"\S+@\S+", " ", t)
    t = re.sub(r"[^a-z0-9&+ ]+", " ", t)
    t = re.sub(r"\b\d[\d ]*\b", " ", t)
    t = _RECHTSFORM.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return " ".join(t.split()[:woerter])


def zweck_norm(s: Any, woerter: int = 4) -> str:
    """Verwendungszweck ohne Nummern, Daten und Referenzen – für Buchungen ohne Gegenpartei."""
    t = text_norm(s)
    t = re.sub(r"\b(?:datum|uhr|ref|eref|mref|cred|kref|svwz|abwa|iban|bic|end-to-end|mandat|kartenzahlung|"
               r"girocard|visa|mastercard|debit|lastschrift|folgelastschrift|erstlastschrift|ueberweisung|"
               r"sepa|basislastschrift|einzug|beleg|transaktion|terminal|karte|nr|kd|kunde|kundennr|rechnung|rg|"
               r"gutschrift|abbuchung|zahlung|einkauf|ihr|bei|pp|auszahlung|filiale|um|eur|vom|fuer|an)\b",
               " ", t)
    t = re.sub(r"[^a-z ]+", " ", t)
    t = re.sub(r"\b[a-z]\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return " ".join(t.split()[:woerter])


def slug(s: Any) -> str:
    t = text_norm(s)
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")
    return t[:40] or "konto"


def datum_de(iso: Any) -> str:
    """2026-09-01 → 01.09.2026 (ein Monat 2026-09 → 09/2026)."""
    s = str(iso or "")
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return f"{s[8:10]}.{s[5:7]}.{s[:4]}"
    if len(s) == 7 and s[4] == "-":
        return f"{s[5:7]}/{s[:4]}"
    return s


ASSISTENT_IMPORT_STANDARD = "/home/Drive/HA Dokumentenimport"  # Standard-Import-Ordner des peBs Assistenten


def drive_text(pfad: str | None) -> str:
    """Pfad auf dem WebDAV-Server für die Anzeige: „/home/Drive/00 Eingang“ → „Synology Drive › Meine Dateien ›
    00 Eingang“ (unter /home/Drive liegt „Meine Dateien“ von Synology Drive)."""
    teile = [t for t in str(pfad or "").strip().strip("/").split("/") if t]
    if teile[:2] == ["home", "Drive"]:
        teile = ["Meine Dateien", *teile[2:]]
    return " › ".join(["Synology Drive", *teile])


def assistent_eingang(optionen: dict[str, Any] | None) -> str | None:
    """Import-Ordner („Eingang“) des peBs Assistenten aus den Optionen seines Eintrags – nur, wenn er ihn beobachtet
    (dann erkennt er dort abgelegte Finanzguru-Exporte und gibt sie an peBs Kontoauszüge weiter)."""
    if optionen is None or optionen.get("ordner_beobachten", True) is False:
        return None
    pfad = str(optionen.get("import_ordner") or ASSISTENT_IMPORT_STANDARD).strip().strip("/")
    return f"/{pfad}" if pfad else None

