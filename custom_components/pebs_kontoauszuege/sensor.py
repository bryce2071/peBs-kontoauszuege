"""Sensoren: Kontostand gesamt und je Konto, Einnahmen/Ausgaben im Monat, Sparquote, Fixkosten, Verträge,
nächste Abbuchung, offene Hinweise, letzter Import."""

from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_NEU
from .hilfen import slug
from .koordinator import Kontoauszuege

EURO = "€"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    ka: Kontoauszuege = entry.runtime_data
    async_add_entities([
        Kontostand(ka), Wert(ka, "ausgaben_monat", "Ausgaben im Monat", "mdi:cash-minus", "ausgaben_monat"),
        Wert(ka, "einnahmen_monat", "Einnahmen im Monat", "mdi:cash-plus", "einnahmen_monat"),
        Wert(ka, "ausgaben_vormonat", "Ausgaben im Vormonat", "mdi:cash-minus", "ausgaben_vormonat"),
        Wert(ka, "fixkosten", "Fixkosten im Monat", "mdi:file-sign", "fixkosten_monat"),
        Wert(ka, "frei_verfuegbar", "Frei verfügbar im Monat", "mdi:wallet-outline", "frei_verfuegbar"),
        Sparquote(ka), Vertraege(ka), NaechsteAbbuchung(ka), Hinweise(ka), LetzterImport(ka),
    ])
    bekannt: set[str] = set()
    schluessel: set[str] = set()

    @callback
    def konten_pruefen() -> None:
        neue = []
        for k in (ka.ergebnis or {}).get("konten") or []:
            if k.get("kontostand") is None or k["name"] in bekannt:
                continue
            bekannt.add(k["name"])
            s = slug(k["name"])
            n = 2
            while s in schluessel:
                s = f"{slug(k['name'])}_{n}"
                n += 1
            schluessel.add(s)
            neue.append(KontoSensor(ka, k["name"], s))
        if neue:
            async_add_entities(neue)

    konten_pruefen()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_NEU, konten_pruefen))


class Basis(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, ka: Kontoauszuege, key: str, name: str, icon: str) -> None:
        self.ka = ka
        self._attr_unique_id = f"{DOMAIN}_{key}"
        self.entity_id = f"sensor.pebs_kontoauszuege_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = ka.geraet_info()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NEU, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()

    @property
    def kz(self) -> dict[str, Any]:
        return (self.ka.ergebnis or {}).get("kennzahlen") or {}

    @property
    def available(self) -> bool:
        return bool(self.ka.ergebnis)


class Kontostand(Basis):
    _attr_native_unit_of_measurement = EURO
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, ka: Kontoauszuege) -> None:
        super().__init__(ka, "kontostand", "Kontostand gesamt", "mdi:bank")

    @property
    def native_value(self) -> float | None:
        return self.kz.get("kontostand_gesamt")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"stand": self.kz.get("stand"), "liquide": self.kz.get("liquide"),
                "konten": {k["name"]: k.get("kontostand") for k in (self.ka.ergebnis or {}).get("konten") or []}}


class KontoSensor(Basis):
    _attr_native_unit_of_measurement = EURO
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, ka: Kontoauszuege, name: str, schluessel: str) -> None:
        super().__init__(ka, f"konto_{schluessel}", f"Kontostand {name}", "mdi:bank-outline")
        self._konto = name

    def _k(self) -> dict[str, Any]:
        return next((k for k in (self.ka.ergebnis or {}).get("konten") or [] if k["name"] == self._konto), {})

    @property
    def native_value(self) -> float | None:
        return self._k().get("kontostand")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        k = self._k()
        return {"stand": k.get("stand_datum"), "typ": k.get("typ"), "veraenderung_30_tage": k.get("veraenderung_30"),
                "tiefster_stand_12m": k.get("min_12m"), "tage_im_minus_12m": k.get("negativ_tage")}


class Wert(Basis):
    _attr_native_unit_of_measurement = EURO
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, ka: Kontoauszuege, key: str, name: str, icon: str, feld: str) -> None:
        super().__init__(ka, key, name, icon)
        self._feld = feld

    @property
    def native_value(self) -> float | None:
        return self.kz.get(self._feld)


class Sparquote(Basis):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, ka: Kontoauszuege) -> None:
        super().__init__(ka, "sparquote", "Sparquote 12 Monate", "mdi:piggy-bank-outline")

    @property
    def native_value(self) -> float | None:
        q = self.kz.get("sparquote_12m")
        return round(q * 100, 1) if q is not None else None


class Vertraege(Basis):
    def __init__(self, ka: Kontoauszuege) -> None:
        super().__init__(ka, "vertraege", "Laufende Verträge", "mdi:file-document-multiple-outline")

    @property
    def native_value(self) -> int | None:
        return self.kz.get("vertraege_aktiv")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        z = (self.ka.ergebnis or {}).get("vertraege_zusammenfassung") or {}
        return {"fixkosten_monat": z.get("fixkosten_monat"), "fixkosten_jahr": z.get("fixkosten_jahr"),
                "fixe_einnahmen_monat": z.get("fixe_einnahmen_monat"), "sparraten_monat": z.get("sparraten_monat"),
                "abos": self.kz.get("abos_anzahl"), "abos_jahr": self.kz.get("abos_jahr"),
                "ausgeblieben": z.get("ueberfaellig")}


class NaechsteAbbuchung(Basis):
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, ka: Kontoauszuege) -> None:
        super().__init__(ka, "naechste_abbuchung", "Nächste Abbuchung", "mdi:calendar-arrow-right")

    @property
    def native_value(self) -> dt.date | None:
        n = self.kz.get("naechste_abbuchung")
        return dt.date.fromisoformat(n["datum"]) if n else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        n = self.kz.get("naechste_abbuchung") or {}
        return {"name": n.get("name"), "betrag": n.get("betrag"), "konto": n.get("konto")}


class Hinweise(Basis):
    def __init__(self, ka: Kontoauszuege) -> None:
        super().__init__(ka, "hinweise", "Offene Hinweise", "mdi:alert-circle-outline")

    @property
    def native_value(self) -> int | None:
        return self.kz.get("hinweise_offen")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        offen = [h for h in (self.ka.ergebnis or {}).get("hinweise") or [] if h.get("offen")]
        return {"wichtig": self.kz.get("hinweise_hoch"),
                "liste": [{"titel": h["titel"], "schwere": h["schwere"]} for h in offen[:10]]}


class LetzterImport(Basis):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, ka: Kontoauszuege) -> None:
        super().__init__(ka, "letzter_import", "Letzter Import", "mdi:file-import-outline")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> dt.datetime | None:
        importe = self.ka.daten.get("importe") or []
        if not importe:
            return None
        return dt_util.parse_datetime(importe[-1]["zeit"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        importe = self.ka.daten.get("importe") or []
        letzter = importe[-1] if importe else {}
        return {"datei": letzter.get("datei"), "export_stand": self.ka.daten.get("stand"), "neu": letzter.get("neu"),
                "buchungen_gespeichert": len(self.ka.daten.get("buchungen") or {}),
                "zustand": self.ka.status.get("zustand"), "letzte_pruefung": self.ka.status.get("letzte_pruefung"),
                "ordner": self.ka.status.get("ordner"), "meldungen": self.ka.status.get("meldungen")}
