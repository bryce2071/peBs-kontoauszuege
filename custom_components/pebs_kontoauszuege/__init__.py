"""peBs Kontoauszüge – alle Buchungen aus Finanzguru-Exporten dauerhaft in Home Assistant.

Die Integration prüft regelmäßig einen Ordner in Synology Drive (WebDAV). Liegt dort ein neuer Finanzguru-Export
(„…-Export-Alle_Buchungen.xlsx“), werden die Buchungen übernommen – ohne Doppelte, auch über viele Exporte hinweg.
Daraus entstehen Kontostände, Monats- und Jahreszahlen, Kategorien, automatisch erkannte Verträge mit Zyklus und
Jahressumme, Prüfungen, Vorschläge, eine Prognose und eine Steuer-Übersicht. Die Karte
``custom:pebs-kontoauszuege-karte`` wird automatisch auf allen Dashboards geladen.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    ANTWORTEN,
    DIENST_AKTUALISIEREN,
    DIENST_ANTWORT,
    DIENST_EINTRAG_ERLEDIGT,
    DIENST_AUSZUG,
    DIENST_BELEGE,
    DIENST_BUCHUNG,
    DIENST_BUCHUNGEN,
    DIENST_DATEN,
    DIENST_EINSTELLUNGEN,
    DIENST_GOOGLE,
    DIENST_IMPORTIEREN,
    DIENST_PAYPAL,
    DIENST_PAYPAL_KONTO,
    DIENST_REGEL,
    DIENST_WARENGRUPPE,
    DIENST_UMBENENNEN,
    DIENST_VERBUND_EINTRAEGE,
    DIENST_VERBUND_STATUS,
    DIENST_VERBUND_SUCHEN,
    DIENST_VERTRAG,
    DOMAIN,
    KARTE_URL,
    PRO_SEITE_MAX,
    PRO_SEITE_MIN,
    STATIC_URL,
    VERBUND_STATUS,
)
from .koordinator import Kontoauszuege

PLATFORMS = [Platform.SENSOR, Platform.BUTTON, Platform.CALENDAR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type KontoauszuegeConfigEntry = ConfigEntry[Kontoauszuege]

_TEXT = vol.Any(None, cv.string)
_ZAHL = vol.Any(None, vol.Coerce(float))
TEILE = ("kennzahlen", "konten", "gesamtsaldo", "monate", "jahre", "kategorien", "kategorien_namen",
         "empfaenger_namen", "haendler",
         "muster", "monatsverlauf", "prognose", "vertraege", "vertraege_zusammenfassung", "termine", "kalender",
         "hinweise", "pruefungen", "steuer", "erstattungen", "auszuege", "quellen", "status", "ablage", "importe",
         "anpassungen", "einstellungen", "bestellungen", "google", "paypal", "einkaeufe")
STANDARD_TEILE = tuple(t for t in TEILE if t != "kalender")

SCHEMA_IMPORT = vol.Schema({vol.Optional("datei"): cv.string, vol.Optional("neu_lesen", default=True): cv.boolean})
SCHEMA_DATEN = vol.Schema({vol.Optional("teile"): vol.All(cv.ensure_list, [vol.In(TEILE)])})
SCHEMA_BUCHUNGEN = vol.Schema({
    vol.Optional("suche"): _TEXT, vol.Optional("konto"): _TEXT, vol.Optional("kategorie"): _TEXT,
    vol.Optional("von"): _TEXT, vol.Optional("bis"): _TEXT, vol.Optional("richtung"): vol.Any(None, vol.In(("ein",
                                                                                                         "aus"))),
    vol.Optional("min"): _ZAHL, vol.Optional("max"): _ZAHL, vol.Optional("empfaenger"): _TEXT,
    vol.Optional("vertrag"): _TEXT,
    vol.Optional("steuer"): _TEXT, vol.Optional("umbuchungen", default=True): cv.boolean,
    vol.Optional("auswertung", default=False): cv.boolean,
    vol.Optional("ids"): vol.Any(None, vol.All(cv.ensure_list, [cv.string])),
    vol.Optional("vertraege"): vol.Any(None, vol.All(cv.ensure_list, [cv.string])),
    vol.Optional("gebuehren", default=False): cv.boolean,
    vol.Optional("beleg"): vol.Any(None, "", vol.In(("mit", "ohne"))),
    vol.Optional("bestellung"): vol.Any(None, "", vol.In(("mit", "ohne", "google", "google_ohne"))),
    vol.Optional("einkauf"): vol.Any(None, "", vol.In(("mit", "teile"))),
    vol.Optional("zweck"): vol.Any(None, "", vol.In(("unklar",))),
    vol.Optional("sortierung"): vol.Any(None, vol.In(("datum_ab", "datum_auf", "betrag_ab", "betrag_auf"))),
    vol.Optional("seite", default=1): vol.Coerce(int), vol.Optional("pro_seite", default=100): vol.Coerce(int),
})
SCHEMA_AUSZUG = vol.Schema({vol.Optional("konto", default=""): cv.string, vol.Required("monat"): cv.string})
SCHEMA_VERTRAG = vol.Schema({
    vol.Required("id"): cv.string, vol.Optional("name"): _TEXT, vol.Optional("kategorie"): _TEXT,
    vol.Optional("ignorieren"): vol.Any(None, cv.boolean), vol.Optional("beendet"): vol.Any(None, cv.boolean),
    vol.Optional("gekuendigt"): _TEXT,
    vol.Optional("kuendigungsfrist"): _TEXT, vol.Optional("laufzeit_bis"): _TEXT, vol.Optional("notiz"): _TEXT,
    vol.Optional("zuruecksetzen", default=False): cv.boolean,
})
SCHEMA_BUCHUNG = vol.Schema({
    vol.Required("id"): cv.string, vol.Optional("kategorie"): _TEXT, vol.Optional("notiz"): _TEXT,
    vol.Optional("name"): _TEXT, vol.Optional("name_alle"): vol.Any(None, cv.boolean),
    vol.Optional("umbuchung"): vol.Any(None, cv.boolean), vol.Optional("zuruecksetzen", default=False): cv.boolean,
})
_BELEG = vol.Schema({
    vol.Optional("buchung"): _TEXT, vol.Required("quelle"): cv.string, vol.Required("id"): cv.string,
    vol.Optional("titel"): _TEXT, vol.Optional("art"): _TEXT, vol.Optional("datum"): _TEXT,
    vol.Optional("betrag"): _ZAHL, vol.Optional("hinweis"): _TEXT,
    vol.Optional("entfernen", default=False): cv.boolean,
}, extra=vol.REMOVE_EXTRA)
SCHEMA_BELEGE = vol.Schema({vol.Required("eintraege"): vol.All(cv.ensure_list, vol.Length(max=500), [_BELEG])})
SCHEMA_REGEL = vol.Schema({
    vol.Required("text"): cv.string, vol.Optional("kategorie"): _TEXT,
    vol.Optional("richtung"): vol.Any(None, vol.In(("ein", "aus"))),
    vol.Optional("loeschen", default=False): cv.boolean,
})
SCHEMA_WARENGRUPPE = vol.Schema({
    vol.Required("warengruppe"): vol.All(cv.string, vol.Length(min=1, max=60)),
    vol.Optional("kategorie"): _TEXT, vol.Optional("stichwoerter"): _TEXT,
    vol.Optional("loeschen", default=False): cv.boolean,
})
SCHEMA_UMBENENNEN = vol.Schema({
    vol.Required("gegenpartei"): cv.string, vol.Optional("name"): _TEXT,
    vol.Optional("loeschen", default=False): cv.boolean,
})
SCHEMA_PAYPAL_KONTO = vol.Schema({
    vol.Required("mandat"): vol.All(cv.string, vol.Length(min=1, max=60)), vol.Optional("name"): _TEXT,
})
SCHEMA_EINSTELLUNGEN = vol.Schema({
    vol.Optional("pro_seite"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=PRO_SEITE_MIN, max=PRO_SEITE_MAX))),
})
SCHEMA_GOOGLE = vol.Schema({vol.Optional("neu", default=False): cv.boolean,
                            vol.Optional("warten", default=False): cv.boolean})
SCHEMA_ANTWORT = vol.Schema({vol.Required("hinweis_id"): cv.string, vol.Required("antwort"): vol.In(ANTWORTEN),
                             vol.Optional("notiz"): cv.string})
# peBs-Verbund (ab 1.32.0): Aufrufe der Zentrale im peBs Assistenten
SCHEMA_VERBUND_STATUS = vol.Schema({
    vol.Required("id"): cv.string, vol.Required("status"): vol.In(VERBUND_STATUS),
    vol.Required("von"): cv.string, vol.Optional("von_name"): cv.string, vol.Optional("notiz"): cv.string,
}, extra=vol.REMOVE_EXTRA)
SCHEMA_VERBUND_SUCHEN = vol.Schema({
    vol.Required("bezuege"): vol.All(cv.ensure_list, vol.Length(max=300), [cv.string]),
}, extra=vol.REMOVE_EXTRA)
# Ab 1.33.0: der peBs Assistent hakt einen Hinweis ab, den Claude laut Rückfrage abhaken soll
SCHEMA_EINTRAG_ERLEDIGT = vol.Schema({
    vol.Required("ziel"): vol.All(cv.string, vol.Length(min=1, max=160)),
    vol.Optional("auftrag", default=""): vol.All(cv.string, vol.Length(max=40)),
    vol.Optional("grund", default=""): vol.All(cv.string, vol.Length(max=500)),
    vol.Optional("antwort", default=""): vol.All(cv.string, vol.Length(max=1000)),
    vol.Optional("rueckgaengig", default=False): cv.boolean,
    vol.Optional("ziele", default=list): vol.All(cv.ensure_list, vol.Length(max=20), [vol.All(cv.string,
                                                                                              vol.Length(max=160))]),
}, extra=vol.REMOVE_EXTRA)


def _ka(hass: HomeAssistant) -> Kontoauszuege:
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.state is ConfigEntryState.LOADED:
            return eintrag.runtime_data
    raise ServiceValidationError("peBs Kontoauszüge ist nicht eingerichtet oder noch nicht geladen.")


def _datum(wert: Any, feld: str) -> None:
    if wert:
        try:
            dt.date.fromisoformat(str(wert)[:10])
        except ValueError as err:
            raise ServiceValidationError(f"„{feld}“ bitte als Datum JJJJ-MM-TT angeben.") from err


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Dienste einmalig anmelden (sie greifen auf den geladenen Eintrag zu)."""

    async def _aktualisieren(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_pruefen("Dienst")

    async def _importieren(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_pruefen("Import", neu_lesen=call.data["neu_lesen"], nur=call.data.get("datei"))

    async def _daten(call: ServiceCall) -> ServiceResponse:
        ka = _ka(hass)
        erg = ka.ergebnis or {}
        teile = call.data.get("teile") or STANDARD_TEILE

        def teil(t: str) -> Any:
            if t == "einstellungen":
                return ka.einstellungen()
            if t == "status":  # live – im Ergebnis steht nur der Stand der letzten Auswertung
                return dict(ka.status)
            if t == "ablage":  # live – z. B. nach einem neuen Import-Ordner im peBs Assistenten
                return ka.ablage()
            if t == "google":  # Zuordnung aus der letzten Auswertung, Stand des Abrufs live
                return {**(erg.get("google") or {}), "abruf": ka.google_abruf()} if (
                    erg.get("google") is not None or ka.google_abruf()["verfuegbar"]) else None
            if t == "paypal":  # ab 1.40.0, wie bei Google
                abruf = ka.paypal_abruf()
                return {**(erg.get("paypal") or {}), "abruf": abruf} if erg.get("paypal") or abruf["verfuegbar"] else None
            return erg.get(t)

        return {t: teil(t) for t in teile}

    async def _buchungen(call: ServiceCall) -> ServiceResponse:
        f = dict(call.data)
        _datum(f.get("von"), "von")
        _datum(f.get("bis"), "bis")
        return _ka(hass).suchen(f)

    async def _auszug(call: ServiceCall) -> ServiceResponse:
        monat = call.data["monat"]
        _datum(f"{monat[:7]}-01", "monat")
        return _ka(hass).auszug(call.data["konto"], monat[:7])

    async def _vertrag(call: ServiceCall) -> ServiceResponse:
        d = dict(call.data)
        vid = d.pop("id")
        _datum(d.get("gekuendigt"), "gekuendigt")
        _datum(d.get("laufzeit_bis"), "laufzeit_bis")
        if "ignorieren" in d and d["ignorieren"] is False:
            d["ignorieren"] = None
        return await _ka(hass).async_vertrag(vid, d)

    async def _buchung(call: ServiceCall) -> ServiceResponse:
        d = dict(call.data)
        return await _ka(hass).async_buchung(d.pop("id"), d)

    async def _belege(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_belege([dict(e) for e in call.data["eintraege"]])

    async def _regel(call: ServiceCall) -> ServiceResponse:
        d = call.data
        if not d["loeschen"] and not d.get("kategorie"):
            raise ServiceValidationError("Bitte eine Kategorie angeben (z. B. „Freizeit/Sport“).")
        return await _ka(hass).async_regel(d["text"], d.get("kategorie"), d.get("richtung"), d["loeschen"])

    async def _warengruppe(call: ServiceCall) -> ServiceResponse:
        d = call.data
        kategorie = (d.get("kategorie") or "").strip()
        if kategorie and ("/" not in kategorie or not kategorie.split("/", 1)[0].strip()):
            raise ServiceValidationError("Kategorie bitte als „Haupt/Unter“ angeben, z. B. „Haustiere/Aquarium“.")
        return await _ka(hass).async_warengruppe(d["warengruppe"], kategorie or None, d.get("stichwoerter"),
                                                 d["loeschen"])

    async def _paypal_konto(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_paypal_konto(call.data["mandat"], call.data.get("name"))

    async def _umbenennen(call: ServiceCall) -> ServiceResponse:
        d = call.data
        name = None if d["loeschen"] else (d.get("name") or "").strip()
        if not d["loeschen"] and not name:
            raise ServiceValidationError("Bitte einen Namen angeben – oder „loeschen“ setzen.")
        return await _ka(hass).async_umbenennen(d["gegenpartei"], name)

    async def _antwort(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_antwort(call.data["hinweis_id"], call.data["antwort"], call.data.get("notiz"))

    async def _eintrag_erledigt(call: ServiceCall) -> ServiceResponse:
        d = call.data
        return await _ka(hass).async_eintrag_erledigt(d["ziel"], d["auftrag"], d["grund"], d["antwort"],
                                                      d["rueckgaengig"], d["ziele"])

    async def _paypal(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_paypal_holen("Dienst", neu=call.data["neu"], warten=call.data["warten"])

    async def _google(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_google_holen("Dienst", neu=call.data["neu"], warten=call.data["warten"])

    async def _einstellungen(call: ServiceCall) -> ServiceResponse:
        return await _ka(hass).async_einstellungen(dict(call.data))

    async def _verbund_eintraege(call: ServiceCall) -> ServiceResponse:
        return _ka(hass).verbund_eintraege()

    async def _verbund_status(call: ServiceCall) -> ServiceResponse:
        d = call.data
        return await _ka(hass).async_verbund_status(d["id"], d["status"], d["von"], d.get("von_name"), d.get("notiz"))

    async def _verbund_suchen(call: ServiceCall) -> ServiceResponse:
        return _ka(hass).verbund_suchen(list(call.data["bezuege"]))

    def anmelden(name: str, funktion: Any, schema: vol.Schema | None, antwort: SupportsResponse) -> None:
        hass.services.async_register(DOMAIN, name, funktion, schema=schema, supports_response=antwort)

    optional = SupportsResponse.OPTIONAL
    nur = SupportsResponse.ONLY
    anmelden(DIENST_AKTUALISIEREN, _aktualisieren, None, optional)
    anmelden(DIENST_IMPORTIEREN, _importieren, SCHEMA_IMPORT, optional)
    anmelden(DIENST_DATEN, _daten, SCHEMA_DATEN, nur)
    anmelden(DIENST_BUCHUNGEN, _buchungen, SCHEMA_BUCHUNGEN, nur)
    anmelden(DIENST_AUSZUG, _auszug, SCHEMA_AUSZUG, nur)
    anmelden(DIENST_VERTRAG, _vertrag, SCHEMA_VERTRAG, optional)
    anmelden(DIENST_BUCHUNG, _buchung, SCHEMA_BUCHUNG, optional)
    anmelden(DIENST_BELEGE, _belege, SCHEMA_BELEGE, optional)
    anmelden(DIENST_REGEL, _regel, SCHEMA_REGEL, optional)
    anmelden(DIENST_WARENGRUPPE, _warengruppe, SCHEMA_WARENGRUPPE, optional)
    anmelden(DIENST_UMBENENNEN, _umbenennen, SCHEMA_UMBENENNEN, optional)
    anmelden(DIENST_PAYPAL_KONTO, _paypal_konto, SCHEMA_PAYPAL_KONTO, optional)
    anmelden(DIENST_ANTWORT, _antwort, SCHEMA_ANTWORT, optional)
    anmelden(DIENST_EINTRAG_ERLEDIGT, _eintrag_erledigt, SCHEMA_EINTRAG_ERLEDIGT, optional)
    anmelden(DIENST_EINSTELLUNGEN, _einstellungen, SCHEMA_EINSTELLUNGEN, optional)
    anmelden(DIENST_GOOGLE, _google, SCHEMA_GOOGLE, optional)
    anmelden(DIENST_PAYPAL, _paypal, SCHEMA_GOOGLE, optional)
    anmelden(DIENST_VERBUND_EINTRAEGE, _verbund_eintraege, None, nur)
    anmelden(DIENST_VERBUND_STATUS, _verbund_status, SCHEMA_VERBUND_STATUS, optional)
    anmelden(DIENST_VERBUND_SUCHEN, _verbund_suchen, SCHEMA_VERBUND_SUCHEN, nur)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KontoauszuegeConfigEntry) -> bool:
    ka = Kontoauszuege(hass, entry)
    entry.runtime_data = ka
    await ka.async_laden()
    entry.async_on_unload(ka.async_stop)
    await _karte_anmelden(hass)
    entry.async_on_unload(lambda: _karte_abmelden(hass))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await ka.async_start()
    entry.async_on_unload(entry.add_update_listener(_optionen_geaendert))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KontoauszuegeConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _optionen_geaendert(hass: HomeAssistant, entry: KontoauszuegeConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def _karte_anmelden(hass: HomeAssistant) -> None:
    """Karte ausliefern und auf allen Dashboards laden (keine Dashboard-Ressource nötig)."""
    merker = hass.data.setdefault(DOMAIN, {})
    if not merker.get("statisch"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)]
        )
        merker["statisch"] = True
    frontend.add_extra_js_url(hass, KARTE_URL)
    merker["karte"] = True


def _karte_abmelden(hass: HomeAssistant) -> None:
    merker = hass.data.setdefault(DOMAIN, {})
    if merker.pop("karte", False):
        frontend.remove_extra_js_url(hass, KARTE_URL)
