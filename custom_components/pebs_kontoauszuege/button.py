"""Knöpfe: Ordner jetzt prüfen; alle Exporte neu einlesen."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .koordinator import Kontoauszuege


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
                            ) -> None:
    async_add_entities([Pruefen(entry.runtime_data), NeuLesen(entry.runtime_data)])


class Pruefen(ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "Jetzt prüfen"
    _attr_icon = "mdi:folder-sync-outline"

    def __init__(self, ka: Kontoauszuege) -> None:
        self.ka = ka
        self._attr_unique_id = f"{DOMAIN}_pruefen"
        self.entity_id = "button.pebs_kontoauszuege_pruefen"
        self._attr_device_info = ka.geraet_info()

    async def async_press(self) -> None:
        await self.ka.async_pruefen("Knopf")


class NeuLesen(ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "Alle Exporte neu einlesen"
    _attr_icon = "mdi:file-restore-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, ka: Kontoauszuege) -> None:
        self.ka = ka
        self._attr_unique_id = f"{DOMAIN}_neu_lesen"
        self.entity_id = "button.pebs_kontoauszuege_neu_lesen"
        self._attr_device_info = ka.geraet_info()

    async def async_press(self) -> None:
        await self.ka.async_pruefen("Neu einlesen", neu_lesen=True)
