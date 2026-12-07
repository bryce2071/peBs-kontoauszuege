"""Einrichtung und Optionen: WebDAV-Zugang, Ordner (leer = automatisch suchen), Prüfabstand, Puffer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from . import quellen
from .const import CONF_ANDERE, CONF_INTERVALL, CONF_ORDNER, CONF_PUFFER, CONF_WEBDAV, DOMAIN, KEIN, NAME, STANDARD


def _schema(hass: HomeAssistant, werte: dict[str, Any]) -> vol.Schema:
    optionen = [selector.SelectOptionDict(value="", label="automatisch")]
    optionen += [selector.SelectOptionDict(value=e.entry_id, label=e.title or "WebDAV")
                 for e in quellen.webdav_eintraege(hass)]
    optionen.append(selector.SelectOptionDict(value=KEIN, label="nicht verwenden"))
    return vol.Schema({
        vol.Optional(CONF_WEBDAV, default=werte.get(CONF_WEBDAV, "")): selector.SelectSelector(
            selector.SelectSelectorConfig(options=optionen, mode=selector.SelectSelectorMode.DROPDOWN)),
        vol.Optional(CONF_ORDNER, default=werte.get(CONF_ORDNER, "")): selector.TextSelector(
            selector.TextSelectorConfig(multiline=True)),
        vol.Optional(CONF_INTERVALL, default=werte.get(CONF_INTERVALL, 30)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=5, max=1440, step=5, mode=selector.NumberSelectorMode.BOX,
                                          unit_of_measurement="min")),
        vol.Optional(CONF_PUFFER, default=werte.get(CONF_PUFFER, 300.0)): selector.NumberSelector(
            selector.NumberSelectorConfig(min=0, max=100000, step=50, mode=selector.NumberSelectorMode.BOX,
                                          unit_of_measurement="€")),
        vol.Optional(CONF_ANDERE, default=werte.get(CONF_ANDERE, True)): selector.BooleanSelector(),
    })


def _bereinigen(eingabe: dict[str, Any]) -> dict[str, Any]:
    return {CONF_WEBDAV: eingabe.get(CONF_WEBDAV) or "", CONF_ORDNER: (eingabe.get(CONF_ORDNER) or "").strip(),
            CONF_INTERVALL: int(eingabe.get(CONF_INTERVALL) or 30),
            CONF_PUFFER: float(eingabe.get(CONF_PUFFER) or 0), CONF_ANDERE: bool(eingabe.get(CONF_ANDERE, True))}


class KontoauszuegeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={}, options=_bereinigen(user_input))
        return self.async_show_form(step_id="user", data_schema=_schema(self.hass, STANDARD))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KontoauszuegeOptionsFlow()


class KontoauszuegeOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_bereinigen(user_input))
        werte = {**STANDARD, **(self.config_entry.options or {})}
        return self.async_show_form(step_id="init", data_schema=_schema(self.hass, werte))
