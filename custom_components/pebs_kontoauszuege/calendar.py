"""Kalender „Zahlungen“: erwartete Abbuchungen und Gutschriften der erkannten Verträge."""

from __future__ import annotations

import datetime as dt

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, SIGNAL_NEU
from .hilfen import eur
from .koordinator import Kontoauszuege


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    async_add_entities([Zahlungen(entry.runtime_data)])


class Zahlungen(CalendarEntity):
    _attr_has_entity_name = True
    _attr_name = "Zahlungen"
    _attr_icon = "mdi:calendar-cash"

    def __init__(self, ka: Kontoauszuege) -> None:
        self.ka = ka
        self._attr_unique_id = f"{DOMAIN}_zahlungen"
        self.entity_id = "calendar.pebs_kontoauszuege_zahlungen"
        self._attr_device_info = ka.geraet_info()
        self._basis: object = None
        self._liste: list[CalendarEvent] = []

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NEU, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()

    def _termine(self) -> list[CalendarEvent]:
        erg = self.ka.ergebnis
        if erg is self._basis:
            return self._liste
        aus = []
        for t in (erg or {}).get("kalender") or []:
            tag = dt.date.fromisoformat(t["datum"])
            vorzeichen = "+" if t["richtung"] == "einnahme" else "−"
            ca = "ca. " if t.get("variabel") else ""
            aus.append(CalendarEvent(start=tag, end=tag + dt.timedelta(days=1),
                                     summary=f"{vorzeichen}{ca}{eur(t['betrag'])} {t['name']}",
                                     description=f"{t['zyklus']} · Konto {t.get('konto') or '–'}"
                                                 + (" · ausgeblieben" if t.get("ausgeblieben") else ""),
                                     uid=f"{t['vertrag']}:{t['datum']}"))
        self._basis, self._liste = erg, aus
        return aus

    @property
    def event(self) -> CalendarEvent | None:
        heute = dt.date.fromisoformat(self.ka._heute())
        return next((t for t in self._termine() if t.end > heute), None)

    async def async_get_events(self, hass: HomeAssistant, start_date: dt.datetime, end_date: dt.datetime
                               ) -> list[CalendarEvent]:
        von, bis = start_date.date(), end_date.date()
        return [t for t in self._termine() if t.end > von and t.start <= bis]
