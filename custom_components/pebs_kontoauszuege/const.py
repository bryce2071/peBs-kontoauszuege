"""Konstanten von peBs Kontoauszüge."""

from __future__ import annotations

from typing import Any

DOMAIN = "pebs_kontoauszuege"
NAME = "peBs Kontoauszüge"
VERSION = "1.43.3"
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

# Google-Belege aus dem Postfach (google.py): der peBs Assistent liest die Mails (Dienst „postfach_lesen“), hier werden
# sie nur ausgewertet. Neue Mails kommen in kleinen Paketen (ein Beleg von Google Play hat rund 120 KB).
ASSISTENT_POSTFACH = "postfach_lesen"
GOOGLE_INTERVALL_H = 3  # so oft wird nach neuen Belegen gesehen
GOOGLE_START_S = 240  # nach dem Start (der Assistent braucht etwas, bis sein Postfach bereit ist)
GOOGLE_PAKET = 20  # Mails je Abruf
GOOGLE_RUNDEN = 15  # Abrufe je Quelle und Lauf (beim ersten Mal kommen so bis zu 300 Mails je Quelle)
GOOGLE_TEXT = 5000  # Zeichen je Mail (Artikel, Preis und Zahlungsart stehen weit vorne)
GOOGLE_VORLAUF_TAGE = 30  # Mails ab so vielen Tagen vor der ersten Buchung
GOOGLE_WARTEN_S = 25  # so lange wartet der Dienst mit „warten“ nicht – danach läuft es im Hintergrund weiter
# PayPal-Belege (ab 1.40.0, paypal_belege.py): gleicher Weg, eigener Abruf – auch mit peBs Google Play
PAYPAL_START_S = 420  # nach dem Abruf der Google-Belege
PAYPAL_RUNDEN = 40  # Abrufe je Lauf (je GOOGLE_PAKET Mails)
PAYPAL_TEXT = 6000  # Zeichen je Mail
# peBs Google Play (ab 1.19): liest selbst alle Mails von Google Play – ist sie eingerichtet, kommen die Belege von dort
# (Dienst „kaeufe“, nach neuen Belegen das Ereignis) und diese Integration liest das Postfach nicht mehr selbst
# peBs Einkäufe (ab 1.26.0): Kassenzettel mit Positionen – Bon ↔ Kartenzahlung, Buchung nach Kategorien aufteilen
EINKAEUFE_DOMAIN = "pebs_einkaeufe"
EINKAEUFE_DIENST = "bons"
EINKAEUFE_EREIGNIS = "pebs_einkaeufe_neu"
EINKAEUFE_NACHLAUF_S = 20
PLAY_DOMAIN = "pebs_google_play"
PLAY_KAEUFE = "kaeufe"
PLAY_AKTUALISIEREN = "aktualisieren"
PLAY_EREIGNIS = "pebs_google_play_neue_belege"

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
DIENST_PAYPAL_KONTO = "paypal_konto"  # ab 1.38.0: anderes PayPal-Konto (SEPA-Mandat) benennen
DIENST_ANTWORT = "antwort"
# Ab 1.33.0: der peBs Assistent hakt einen Hinweis ab, wenn der Nutzer in seiner Rückfrage sagt, dass er erledigt ist
DIENST_EINTRAG_ERLEDIGT = "eintrag_erledigt"
ANTWORTEN = ("erledigt", "ignorieren", "spaeter", "notiz", "zuruecksetzen")
DIENST_EINSTELLUNGEN = "einstellungen"
# peBs-Verbund (ab 1.32.0): Einträge an die Zentrale im peBs Assistenten, Status von dort, Suche nach Bezügen
DIENST_VERBUND_EINTRAEGE = "verbund_eintraege"
DIENST_VERBUND_STATUS = "verbund_status"
DIENST_VERBUND_SUCHEN = "verbund_suchen"
VERBUND_STATUS = ("offen", "erledigt", "ignoriert", "spaeter")
VERBUND_EREIGNIS = "pebs_verbund_geaendert"  # nach jeder Auswertung: die Zentrale holt die Einträge neu
VERBUND_ZENTRALE = ("pebs_assistent", "verbund_status")  # eigene Antworten dorthin melden
DIENST_PAYPAL = "paypal_holen"  # ab 1.40.0: PayPal-Belege aus dem Postfach holen (paypal_belege.py)
DIENST_GOOGLE = "google_holen"  # Google-Belege aus dem Postfach holen (über den peBs Assistenten)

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
