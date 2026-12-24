"""Diagnose: Einstellungen, Status, Zahlen – ohne Buchungstexte, Beträge oder Kontonamen."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import VERSION


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    ka = entry.runtime_data
    e = ka.ergebnis or {}
    kz = e.get("kennzahlen") or {}
    return {
        "version": VERSION,
        "optionen": {k: v for k, v in dict(entry.options or {}).items() if k != "ordner"},
        "status": {k: v for k, v in ka.status.items() if k not in ("ordner", "dateien")},
        "buchungen": len(ka.daten.get("buchungen") or {}),
        "entfernt": sum(1 for b in (ka.daten.get("buchungen") or {}).values() if b.get("entfernt")),
        "importe": [{k: i.get(k) for k in ("zeit", "stand", "neu", "geaendert", "entfernt", "gesamt",
                                           "fehlende_spalten")} for i in ka.daten.get("importe") or []][-10:],
        "konten": kz.get("konten"),
        "vertraege": kz.get("vertraege_aktiv"),
        "hinweise": [{"art": h["art"], "schwere": h["schwere"], "offen": h.get("offen")} for h in
                     e.get("hinweise") or []],
        "kategorie_quellen": (e.get("pruefungen") or {}).get("kategorie_quellen"),
        # PayPal: Abbuchungen zu Zahlungen im PayPal-Konto (nur Anzahl, ohne Beträge und Kennungen)
        "paypal_paare": {k: ((e.get("pruefungen") or {}).get("paypal_paare") or {}).get(k)
                         for k in ("finanzguru", "erkannt", "eigen")},
        # Abgleich mit peBs Bestellliste (nur Zahlen)
        "bestellungen": {k: (e.get("bestellungen") or {}).get(k) for k in
                         ("frisch", "zeilen", "buchungen", "zugeordnet", "umbuchungen", "mit_kategorie", "ohne",
                          "allgemein")},
        "warengruppen_eigen": len((ka.daten.get("anpassungen") or {}).get("warengruppen") or []),
        # PayPal-Belege aus dem Postfach (nur Zahlen)
        "paypal": {"abruf": {k: v for k, v in ka.paypal_abruf().items() if k != "fehler"},
                   "fehler": bool(ka.paypal_abruf().get("fehler")),
                   **{k: (e.get("paypal") or {}).get(k) for k in
                      ("belege", "zahlungen", "zahlungen_mit", "abbuchungen", "abbuchungen_mit", "fremde", "fremde_mit",
                       "ohne", "ohne_fremd")}},
        # Google-Belege aus dem Postfach (nur Zahlen, ohne Artikel, Beträge oder Bestellnummern)
        "google": {"abruf": {k: v for k, v in ka.google_abruf().items() if k != "fehler"},
                   "fehler": bool(ka.google_abruf().get("fehler")),
                   **{k: (e.get("google") or {}).get(k) for k in
                      ("buchungen", "zugeordnet", "ohne", "umbuchungen", "belege", "play", "paypal", "ohne_buchung")}},
    }
