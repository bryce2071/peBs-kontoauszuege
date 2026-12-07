"""Richtwerte und Regeln mit Quelle und Stand (Steuern, Rücklagen). Sachlich, keine Produktempfehlungen."""

from __future__ import annotations

from typing import Any

# Steuerermäßigung § 35a EStG: 20 % der Arbeits-, Fahrt- und Maschinenkosten, nur bei unbarer Zahlung
HANDWERKER_SATZ = 0.20
HANDWERKER_MAX = 1200.0  # Steuerermäßigung je Jahr und Haushalt (erreicht bei 6.000 € Arbeitskosten)
HAUSHALTSNAH_SATZ = 0.20
HAUSHALTSNAH_MAX = 4000.0  # haushaltsnahe Dienstleistungen, Pflege und Betreuung (erreicht bei 20.000 €)
MINIJOB_MAX = 510.0
# Kinderbetreuungskosten § 10 Abs. 1 Nr. 5 EStG: seit 2025 80 %, höchstens 4.800 € je Kind (bis 2024: 2/3, 4.000 €)
KINDERBETREUUNG_SATZ = 0.80
KINDERBETREUUNG_MAX = 4800.0
# Vereinfachter Spendennachweis § 50 Abs. 4 EStDV: bis 300 € je Einzelspende genügt der Kontoauszug
SPENDE_VEREINFACHT = 300.0
# Notgroschen: Faustregel der Verbraucherzentrale zwei bis drei Netto-Monatsgehälter
NOTGROSCHEN_MONATE = (2, 3)

QUELLEN: dict[str, dict[str, Any]] = {
    "35a": {
        "titel": "§ 35a EStG – Handwerkerleistungen und haushaltsnahe Dienstleistungen",
        "text": "20 % der Arbeits-, Fahrt- und Maschinenkosten (nicht Material) werden von der Steuer abgezogen: "
                "Handwerkerleistungen höchstens 1.200 € im Jahr, haushaltsnahe Dienstleistungen höchstens 4.000 €, "
                "Minijob im Haushalt höchstens 510 €. Voraussetzung: Rechnung und Zahlung aufs Konto des "
                "Leistungserbringers – Barzahlung zählt nicht.",
        "url": "https://www.gesetze-im-internet.de/estg/__35a.html",
        "stand": "VZ 2026 (NWB Datenbank, Steuerschröder 2026)",
    },
    "kinderbetreuung": {
        "titel": "§ 10 Abs. 1 Nr. 5 EStG – Kinderbetreuungskosten",
        "text": "Seit 2025 sind 80 % der Kosten für Kita, Hort oder Tagesmutter als Sonderausgaben absetzbar, "
                "höchstens 4.800 € je Kind und Jahr (bis zum 14. Geburtstag). Nötig sind Rechnung bzw. "
                "Gebührenbescheid und Zahlung per Überweisung oder Lastschrift.",
        "url": "https://finanzamt-bw.fv-bwl.de/,Lde/Startseite/Service/"
               "Wie+sind+Kinderbetreuungskosten+steuerlich+zu+beruecksichtigen_",
        "stand": "2026 (Finanzamt BW, VLH 09.04.2026)",
    },
    "spende": {
        "titel": "§ 50 Abs. 4 EStDV – vereinfachter Spendennachweis",
        "text": "Für Spenden bis 300 € (je Einzelspende) an gemeinnützige Organisationen genügt der Kontoauszug "
                "als Nachweis; darüber braucht es eine Zuwendungsbestätigung.",
        "url": "https://www.gesetze-im-internet.de/estdv_1955/__50.html",
        "stand": "seit VZ 2020, geprüft 2026 (VLH 09.04.2026)",
    },
    "notgroschen": {
        "titel": "Notgroschen – Verbraucherzentrale",
        "text": "Als Faustregel nennt die Verbraucherzentrale zwei bis drei Netto-Monatsgehälter als Rücklage, "
                "jederzeit verfügbar auf einem Tagesgeldkonto. Es ist eine Daumenregel – mehr bei hohen Fixkosten.",
        "url": "https://www.verbraucherzentrale.de/node/27728",
        "stand": "12.02.2026",
    },
    "sonderkuendigung": {
        "titel": "Preiserhöhung und Sonderkündigung",
        "text": "Bei Preiserhöhungen gibt es oft ein Sonderkündigungsrecht (z. B. Strom und Gas, Telekommunikation, "
                "Versicherungen bei Beitragserhöhung ohne Leistungsänderung). Die Frist steht im "
                "Ankündigungsschreiben.",
        "url": None,
        "stand": "allgemeiner Hinweis",
    },
    "ruecklastschrift": {
        "titel": "Rücklastschrift",
        "text": "Geht eine Lastschrift zurück (Deckung, Widerspruch, falsche Daten), bleibt die Forderung bestehen. "
                "Oft kommen Gebühren dazu; bei Versicherungen kann bei Nichtzahlung der Schutz entfallen.",
        "url": None,
        "stand": "allgemeiner Hinweis",
    },
}


def quelle(schluessel: str) -> dict[str, Any] | None:
    q = QUELLEN.get(schluessel)
    return {"id": schluessel, **q} if q else None
