"""Konstanten von peBs Kontoauszüge."""

from __future__ import annotations

from typing import Any

DOMAIN = "pebs_kontoauszuege"
NAME = "peBs Kontoauszüge"
VERSION = "1.16.0"
REPO = "https://github.com/bryce2071/peBs-kontoauszuege"

# Ändert sich das Lesen des Exports so, dass alte Ergebnisse falsch wären: erhöhen → alle Exporte neu lesen
LESER_VERSION = 2
SPEICHER_VERSION = 1

STATIC_URL = f"/{DOMAIN}_dateien"
KARTE_URL = f"{STATIC_URL}/pebs-kontoauszuege-karte.js?v={VERSION}"
SIGNAL_NEU = f"{DOMAIN}_neu"
EREIGNIS_IMPORT = f"{DOMAIN}_import"

WEBDAV_DOMAIN = "webdav"
KEIN = "__kein__"

CONF_WEBDAV = "webdav_eintrag"
CONF_ORDNER = "ordner"
CONF_INTERVALL = "intervall_minuten"
CONF_PUFFER = "puffer"
CONF_ANDERE = "andere_aktualisieren"

STANDARD: dict[str, Any] = {
    CONF_WEBDAV: "",
    CONF_ORDNER: "",
    CONF_INTERVALL: 30,
    CONF_PUFFER: 300.0,
    CONF_ANDERE: True,
}

# Andere peBs-Integrationen, die nach einem Import neu rechnen (sie lesen den Export bzw. die Buchungen selbst)
ANDERE_DIENSTE = (("pebs_strom_wasser", "aktualisieren"), ("pebs_versicherungen", "aktualisieren"))

# peBs Bestellliste: Bestellungen (Artikel mit Warengruppe) für die Kategorie von Amazon & Co. (bestellungen.py).
# Ändert sich ihr Dashboard (neue Bestellungen, korrigierte Warengruppe), rechnet die Integration nach dieser Pause neu.
BESTELLLISTE_DOMAIN = "bestellliste"
BESTELLLISTE_DIENST = "bestellungen"
BESTELL_NACHLAUF_S = 90
EREIGNIS_LOVELACE = "lovelace_updated"

ZEITLIMIT_S = 30
MAX_GROESSE = 40 * 1024 * 1024
SUCHE_TAGE = 7  # so oft wird der Ordner neu gesucht, wenn keiner eingetragen ist
# Thema in peBs Ordnerstruktur (Dienst „ablageorte“): dort liegen die Finanzguru-Exporte (gemeinsame Bereiche zuerst)
ORDNER_THEMEN = ["finanzen/konten"]
START_VERZOEGERUNG_S = 90

DIENST_AKTUALISIEREN = "aktualisieren"
DIENST_IMPORTIEREN = "importieren"
DIENST_DATEN = "daten"
DIENST_BUCHUNGEN = "buchungen"
DIENST_AUSZUG = "auszug"
DIENST_VERTRAG = "vertrag"
DIENST_BUCHUNG = "buchung"
DIENST_BELEGE = "belege"  # andere peBs-Integrationen: Rechnung bzw. Beleg an eine Buchung hängen oder lösen
DIENST_REGEL = "regel"
DIENST_WARENGRUPPE = "warengruppe"  # Warengruppe der Bestellliste → Kategorie (Amazon & Co.)
DIENST_UMBENENNEN = "umbenennen"
DIENST_ANTWORT = "antwort"
ANTWORTEN = ("erledigt", "ignorieren", "spaeter", "notiz", "zuruecksetzen")
DIENST_EINSTELLUNGEN = "einstellungen"

# Ansicht der Karte: Einträge pro Seite in der Buchungsliste (Standard, wenn nichts gespeichert ist)
PRO_SEITE_STANDARD = 50
PRO_SEITE_MIN = 5
PRO_SEITE_MAX = 500

ABLAGE_HILFE = (
    "Finanzguru-App → Startseite → Benutzer-Symbol oben rechts → „Buchungen exportieren“ (Finanzguru PLUS). "
    "Die Excel-Datei unverändert (Name z. B. „20261207-Export-Alle_Buchungen.xlsx“) in den Ordner in Synology Drive "
    "legen – Home Assistant prüft den Ordner regelmäßig und übernimmt neue Buchungen automatisch."
)
# Mit peBs Assistent: Der Export kommt in dessen Import-Ordner („Eingang“), der Assistent gibt ihn hierher weiter.
ASSISTENT_DOMAIN = "pebs_assistent"
EINGANG_RUHE_MIN = 5  # so lange wartet der Assistent nach der letzten Änderung im Eingang
ABLAGE_HILFE_EINGANG = (
    "Finanzguru-App → Startseite → Benutzer-Symbol oben rechts → „Buchungen exportieren“ (Finanzguru PLUS). "
    "Die Excel-Datei unverändert (Name z. B. „20261207-Export-Alle_Buchungen.xlsx“) in den Eingang legen – "
    f"peBs Assistent erkennt den Export nach etwa {EINGANG_RUHE_MIN} Minuten, legt ihn in den Finanzguru-Ordner und "
    "lässt ihn hier sofort einlesen."
)
