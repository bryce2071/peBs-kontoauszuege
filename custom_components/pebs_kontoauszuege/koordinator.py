"""Ablauf in Home Assistant: Ordner in Synology Drive prüfen, neue Finanzguru-Exporte übernehmen, Buchungen
dauerhaft speichern, auswerten und den Entitäten melden."""

from __future__ import annotations

import asyncio
import copy
import datetime as dt
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import buchungen as bu
from . import ablageorte, bestellungen, finanzguru, gesamt, google, haendler_belege, hilfen, paare, paypal_belege, \
    pruefungen, quellen, verbund
from . import kategorien as kat
from .const import (
    ORDNER_THEMEN,
    ABLAGE_HILFE,
    ABLAGE_HILFE_EINGANG,
    ASSISTENT_DOMAIN,
    ASSISTENT_POSTFACH,
    BESTELL_NACHLAUF_S,
    BESTELLLISTE_DIENST,
    BESTELLLISTE_DOMAIN,
    EREIGNIS_LOVELACE,
    EINGANG_RUHE_MIN,
    ANDERE_DIENSTE,
    CONF_ANDERE,
    CONF_INTERVALL,
    CONF_ORDNER,
    CONF_PUFFER,
    CONF_WEBDAV,
    DOMAIN,
    EREIGNIS_IMPORT,
    GOOGLE_INTERVALL_H,
    GOOGLE_PAKET,
    GOOGLE_RUNDEN,
    GOOGLE_START_S,
    GOOGLE_TEXT,
    GOOGLE_VORLAUF_TAGE,
    GOOGLE_WARTEN_S,
    PAYPAL_RUNDEN,
    PAYPAL_START_S,
    PAYPAL_TEXT,
    LESER_VERSION,
    PLAY_AKTUALISIEREN,
    PLAY_DOMAIN,
    PLAY_EREIGNIS,
    EINKAEUFE_DIENST,
    EINKAEUFE_DOMAIN,
    EINKAEUFE_EREIGNIS,
    EINKAEUFE_NACHLAUF_S,
    PLAY_KAEUFE,
    NAME,
    PRO_SEITE_STANDARD,
    REPO,
    SIGNAL_NEU,
    VERBUND_EREIGNIS,
    VERBUND_ZENTRALE,
    SPEICHER_VERSION,
    STANDARD,
    START_VERZOEGERUNG_S,
    SUCHE_TAGE,
    VERSION,
)

_LOGGER = logging.getLogger(__name__)

LEER: dict[str, Any] = {
    "buchungen": {},  # uid → Buchung
    "dateien": {},  # Pfad → {etag, stand, leser, zeit, anzahl}
    "importe": [],  # Verlauf der Importe
    "stand": None,  # Datum des neuesten Exports
    "ordner": {},  # {zeit, liste} – automatisch gefundene Ordner
    # namen: [{gegenpartei, name}] – eigener Name für alle Buchungen einer Gegenpartei
    # warengruppen: [{warengruppe, kategorie, stichwoerter?}] – Warengruppe der Bestellliste → Kategorie
    # paypal_konten: {Mandatsreferenz: Name} – andere PayPal-Konten, die hier abbuchen (ab 1.38.0)
    "anpassungen": {"vertraege": {}, "buchungen": {}, "regeln": [], "namen": [], "warengruppen": []},
    "antworten": {},
    "vertraege_bekannt": {},
    "einstellungen": {},  # Ansicht der Karte, z. B. {"pro_seite": 100}
    # Letzte Zuordnung zu peBs Bestellliste {zeit, quelle, daten, zuordnung: uid → Bestellung} – gilt weiter, solange
    # die Bestellliste nicht erreichbar ist (z. B. kurz nach dem Start von Home Assistant)
    "bestellungen": {},
    # Google-Belege aus dem Postfach (google.py): belege {id: Beleg}, gelesen {uid: id oder ""} (gelesene Mails, auch
    # solche ohne Zahlung), leser (Version des Lesens), zeit, fehler, grund, neu_zuletzt, ordner; quelle „postfach“
    # oder „google_play“ (ab 1.19: Belege von peBs Google Play, play_stand = deren letzter Abruf)
    "google": {},
    # PayPal-Belege aus dem Postfach (ab 1.40.0, paypal_belege.py): belege {id: Beleg}, gelesen {uid: id oder ""}, leser,
    # zeit, fehler, grund, neu_zuletzt
    "paypal": {},
    # Kassenzettel aus peBs Einkäufe (ab 1.26.0): zuordnung {uid: Bon} der letzten Auswertung (gilt weiter, wenn peBs
    # Einkäufe gerade nicht antwortet), zeit
    "einkaeufe": {},
}
IMPORTE_MAX = 60


_ART_TEXT = {"erledigt": "erledigt", "ignorieren": "ignoriert", "spaeter": "auf später gelegt"}


def _leer() -> dict[str, Any]:
    return copy.deepcopy(LEER)


class Kontoauszuege:
    """Hält Buchungen und Ergebnis und führt Prüfung, Import und Auswertung aus."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.opt: dict[str, Any] = {**STANDARD, **(entry.data or {}), **(entry.options or {})}
        self.speicher: Store[dict[str, Any]] = Store(hass, SPEICHER_VERSION, f"{DOMAIN}.{entry.entry_id}",
                                                     private=True)
        self.daten: dict[str, Any] = _leer()
        self.ergebnis: dict[str, Any] = {}
        self.vorbereitet: list[dict[str, Any]] = []
        self.status: dict[str, Any] = {"zustand": "startet", "letzte_pruefung": None, "letzter_import": None,
                                       "meldungen": [], "ordner": [], "dateien": []}
        self._sperre = asyncio.Lock()
        self._abmelden: list[Any] = []
        self._bestell_nachlauf: Any = None
        self._einkauf_nachlauf: Any = None
        self._google_task: asyncio.Task[dict[str, Any]] | None = None
        self._paypal_task: asyncio.Task[dict[str, Any]] | None = None

    # ------------------------------------------------------------------ Grundlagen

    def geraet_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self.entry.entry_id)}, name=NAME, manufacturer="peBs",
                          model="Kontoauszüge aus Finanzguru", sw_version=VERSION,
                          entry_type=DeviceEntryType.SERVICE, configuration_url=REPO)

    def _heute(self) -> str:
        return dt_util.now().date().isoformat()

    def _jetzt(self) -> str:
        return dt_util.now().isoformat(timespec="seconds")

    async def async_laden(self) -> None:
        gespeichert = await self.speicher.async_load() or {}
        daten = _leer()
        for k, v in gespeichert.items():
            if k in daten and (daten[k] is None or isinstance(v, type(daten[k]))):
                daten[k] = v
        for k, v in LEER["anpassungen"].items():
            daten["anpassungen"].setdefault(k, copy.deepcopy(v))
        self.daten = daten

    def _speichern_spaeter(self) -> None:
        self.speicher.async_delay_save(lambda: self.daten, 15)

    async def async_start(self) -> None:
        self.entry.async_create_background_task(self.hass, self.async_berechnen("Start", speichern=False),
                                                f"{DOMAIN}_start")
        self._abmelden.append(async_call_later(self.hass, START_VERZOEGERUNG_S, self._zeitplan))
        minuten = max(5, int(self.opt.get(CONF_INTERVALL) or 30))
        self._abmelden.append(async_track_time_interval(self.hass, self._zeitplan, dt.timedelta(minutes=minuten)))
        # Bestellliste: neue Bestellungen oder geänderte Warengruppen speichert sie in einem Dashboard
        self._abmelden.append(self.hass.bus.async_listen(EREIGNIS_LOVELACE, self._lovelace_geaendert))
        # Startet die Bestellliste nach dieser Integration, holt die Auswertung ihre Bestellungen etwas später nach
        self._abmelden.append(async_call_later(self.hass, START_VERZOEGERUNG_S + 30, self._bestell_nachstart))
        # Google-Belege aus dem Postfach (über den peBs Assistenten): kurz nach dem Start, dann regelmäßig
        self._abmelden.append(async_call_later(self.hass, GOOGLE_START_S, self._google_zeitplan))
        self._abmelden.append(async_track_time_interval(self.hass, self._google_zeitplan,
                                                        dt.timedelta(hours=GOOGLE_INTERVALL_H)))
        # ab 1.40.0: PayPal-Belege aus dem Postfach – etwas später, damit nicht beide Abrufe zugleich laufen
        self._abmelden.append(async_call_later(self.hass, PAYPAL_START_S, self._paypal_zeitplan))
        self._abmelden.append(async_track_time_interval(self.hass, self._paypal_zeitplan,
                                                        dt.timedelta(hours=GOOGLE_INTERVALL_H, minutes=5)))
        # peBs Google Play meldet neue Belege – dann gleich übernehmen
        self._abmelden.append(self.hass.bus.async_listen(PLAY_EREIGNIS, self._play_neu))
        # peBs Einkäufe meldet geänderte Bons – kurz sammeln, dann neu zuordnen und aufteilen
        self._abmelden.append(self.hass.bus.async_listen(EINKAEUFE_EREIGNIS, self._einkaeufe_geaendert))
        # Beim Beenden von Home Assistant den Abruf der Google-Belege abbrechen (das Gelesene ist gespeichert)
        self._abmelden.append(self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._google_beenden))

    async def async_stop(self) -> None:
        for ab in self._abmelden:
            ab()
        self._abmelden.clear()
        if self._bestell_nachlauf:
            self._bestell_nachlauf()
            self._bestell_nachlauf = None
        if self._einkauf_nachlauf:
            self._einkauf_nachlauf()
            self._einkauf_nachlauf = None
        for task in (self._google_task, self._paypal_task):
            if task and not task.done():
                task.cancel()
        await self.speicher.async_save(self.daten)

    async def _zeitplan(self, _jetzt: Any = None) -> None:
        await self.async_pruefen("Zeitplan")

    # ------------------------------------------------------------------ Ordner und Import

    def _assistent_optionen(self) -> dict[str, Any] | None:
        """Optionen des geladenen peBs Assistenten (für seinen Import-Ordner), sonst None."""
        for eintrag in self.hass.config_entries.async_entries(ASSISTENT_DOMAIN):
            if eintrag.state is ConfigEntryState.LOADED:
                return dict(eintrag.options or {})
        return None

    def ablage(self) -> dict[str, Any]:
        """Wo der Export hingehört – für Karte, Hinweise und Hilfe. Mit peBs Assistent ist das dessen Eingang: Der
        erkennt den Export dort und legt ihn in den Finanzguru-Ordner („ordner“), den diese Integration prüft."""
        eingetragen = self._ordner_eingetragen()
        gemerkt = self.daten.get("ordner") or {}
        ordner = eingetragen or list(gemerkt.get("liste") or [])
        zugang = quellen.webdav_zugang(self.hass, self.opt.get(CONF_WEBDAV))
        eingang = hilfen.assistent_eingang(self._assistent_optionen())
        quelle = "eingetragen" if eingetragen else ("ordnerstruktur" if gemerkt.get("quelle") == "ordnerstruktur"
                                                    else "gesucht" if ordner else "")
        return {"ordner": ordner, "webdav": zugang["titel"] if zugang else None, "quelle": quelle,
                "hilfe": ABLAGE_HILFE_EINGANG if eingang else ABLAGE_HILFE,
                "text": hilfen.drive_text(ordner[0]) if ordner else
                "Synology Drive – ein Ordner mit „finanzguru“ im Namen (wird automatisch gefunden)",
                "intervall": max(5, int(self.opt.get(CONF_INTERVALL) or 30)),
                "eingang": {"pfad": eingang, "text": hilfen.drive_text(eingang), "ruhe_min": EINGANG_RUHE_MIN}
                if eingang else None}

    def _ordner_eingetragen(self) -> list[str]:
        return [o.strip() for o in re.split(r"[,\n;]", str(self.opt.get(CONF_ORDNER) or "")) if o.strip()]

    async def _ordner(self, zugang: dict[str, Any], meldungen: list[str]) -> list[str]:
        """Finanzguru-Ordner: eingetragen; sonst aus peBs Ordnerstruktur (Thema Konten – dort, wo schon ein
        Finanzguru-Ordner oder Export liegt); sonst der bisher gefundene bzw. gesuchte; sonst der Konten-Ordner aus
        peBs Ordnerstruktur als neue Ablage (gemeinsame Bereiche zuerst)."""
        eingetragen = self._ordner_eingetragen()
        if eingetragen:
            return eingetragen
        zentral = await ablageorte.ordner_fuer(self.hass, ORDNER_THEMEN, gemeinsam_zuerst=True) or []
        if zentral:
            try:
                belegt = await quellen.finanzguru_in(self.hass, zugang, zentral)
            except quellen.QuellenFehler as err:
                meldungen.append(str(err))
                belegt = []
            if belegt:
                self.daten["ordner"] = {"zeit": self._jetzt(), "liste": belegt, "quelle": "ordnerstruktur"}
                return belegt
        gemerkt = self.daten.get("ordner") or {}
        liste = list(gemerkt.get("liste") or []) if gemerkt.get("quelle") != "ordnerstruktur" else []
        alt = (dt_util.now() - dt.timedelta(days=SUCHE_TAGE)).isoformat()
        if not liste or not gemerkt.get("zeit") or gemerkt["zeit"] < alt:
            try:
                liste = await quellen.finanzguru_suchen(self.hass, zugang) or liste
            except quellen.QuellenFehler as err:
                meldungen.append(str(err))
            self.daten["ordner"] = {"zeit": self._jetzt(), "liste": liste}
        if not liste and zentral:  # noch nirgends ein Export: der Konten-Ordner wird die Ablage
            self.daten["ordner"] = {"zeit": self._jetzt(), "liste": zentral[:1], "quelle": "ordnerstruktur"}
            return zentral[:1]
        return liste

    async def async_pruefen(self, grund: str, neu_lesen: bool = False, nur: str | None = None) -> dict[str, Any]:
        """Ordner prüfen und neue oder geänderte Exporte übernehmen."""
        async with self._sperre:
            meldungen: list[str] = []
            importe: list[dict[str, Any]] = []
            self.status["zustand"] = "prüft"
            async_dispatcher_send(self.hass, SIGNAL_NEU)
            zugang = quellen.webdav_zugang(self.hass, self.opt.get(CONF_WEBDAV))
            if not zugang:
                meldungen.append("Keine WebDAV-Integration eingerichtet – Synology Drive per WebDAV verbinden.")
            else:
                ordner = await self._ordner(zugang, meldungen)
                self.status["ordner"] = ordner
                dateien: list[dict[str, Any]] = []
                if not ordner:
                    meldungen.append("Kein Ordner mit Finanzguru-Exporten gefunden. " + ABLAGE_HILFE)
                else:
                    try:
                        dateien = await quellen.exporte(self.hass, zugang, ordner)
                    except quellen.QuellenFehler as err:
                        meldungen.append(str(err))
                        if not self._ordner_eingetragen():
                            self.daten["ordner"] = {}  # beim nächsten Mal neu suchen
                self.status["dateien"] = [{"name": d["pfad"].rsplit("/", 1)[-1], "groesse": d["groesse"],
                                           "geaendert": d["geaendert"]} for d in dateien]
                bekannt = self.daten["dateien"]
                offen = []
                for d in dateien:
                    marke = d["etag"] or d["geaendert"]
                    alt = bekannt.get(d["pfad"]) or {}
                    if nur and not d["pfad"].endswith(nur):
                        continue
                    if neu_lesen or alt.get("etag") != marke or alt.get("leser") != LESER_VERSION:
                        offen.append(d)
                offen.sort(key=lambda d: (finanzguru.export_datum(d["pfad"]) or "", d["geaendert"]))
                for d in offen:
                    erg = await self._importieren(zugang, d, meldungen)
                    if erg:
                        importe.append(erg)
            self.status.update({"letzte_pruefung": self._jetzt(), "grund": grund, "meldungen": meldungen})
            if importe:
                self.status["letzter_import"] = self._jetzt()
                self.daten["importe"] = (self.daten["importe"] + importe)[-IMPORTE_MAX:]
                await self.speicher.async_save(self.daten)
        if importe or not self.ergebnis:
            await self.async_berechnen("Import" if importe else grund)
        else:
            self.status["zustand"] = "ok" if not meldungen else "hinweis"
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        neu = sum(i["neu"] for i in importe)
        if importe:
            self.hass.bus.async_fire(EREIGNIS_IMPORT, {"dateien": [i["datei"] for i in importe], "neu": neu,
                                                       "stand": self.daten.get("stand")})
            if neu and self.opt.get(CONF_ANDERE, True):
                self._andere_anstossen()
        return {"status": self.status["zustand"], "meldungen": meldungen, "importe": importe, "neu": neu,
                "buchungen": len(self.daten["buchungen"]), "stand": self.daten.get("stand")}

    async def _importieren(self, zugang: dict[str, Any], d: dict[str, Any], meldungen: list[str]
                           ) -> dict[str, Any] | None:
        name = d["pfad"].rsplit("/", 1)[-1]
        try:
            inhalt = await quellen.datei(self.hass, zugang, d["pfad"])
            gelesen = await self.hass.async_add_executor_job(finanzguru.lesen, inhalt)
        except (quellen.QuellenFehler, finanzguru.ExportFehler, TimeoutError, OSError) as err:
            meldungen.append(f"{name}: {err}")
            return None
        liste = gelesen["buchungen"]
        stand = finanzguru.stand(liste, d["pfad"]) or self._heute()
        zahlen = await self.hass.async_add_executor_job(bu.zusammenfuehren, self.daten["buchungen"], liste, stand)
        self.daten["dateien"][d["pfad"]] = {"etag": d["etag"] or d["geaendert"], "stand": stand,
                                            "leser": LESER_VERSION, "zeit": self._jetzt(), "anzahl": len(liste)}
        if not self.daten.get("stand") or stand >= self.daten["stand"]:
            self.daten["stand"] = stand
        konten = sorted({b["konto"] for b in liste})
        _LOGGER.info("%s: %s Buchungen gelesen, %s neu", name, len(liste), zahlen["neu"])
        return {"zeit": self._jetzt(), "datei": name, "stand": stand, "konten": konten,
                "von": liste[0]["datum"] if liste else None, "bis": liste[-1]["datum"] if liste else None,
                "fehlende_spalten": gelesen["fehlende_spalten"], **zahlen}

    def _andere_anstossen(self) -> None:
        for domain, dienst in ANDERE_DIENSTE:
            if self.hass.services.has_service(domain, dienst):
                self.hass.async_create_task(
                    self.hass.services.async_call(domain, dienst, {}, blocking=False), f"{DOMAIN}_{domain}")

    # ------------------------------------------------------------------ peBs Bestellliste (Amazon & Co.)

    async def _bestellungen_holen(self) -> dict[str, Any] | None:
        """Zeilen aus peBs Bestellliste (Dienst ``bestellliste.bestellungen``); None, wenn sie nicht erreichbar ist."""
        if not self.hass.services.has_service(BESTELLLISTE_DOMAIN, BESTELLLISTE_DIENST):
            return None
        try:
            antwort = await self.hass.services.async_call(BESTELLLISTE_DOMAIN, BESTELLLISTE_DIENST, {},
                                                          blocking=True, return_response=True)
        except Exception as err:  # noqa: BLE001 – ohne Bestellliste geht es mit der letzten Zuordnung weiter
            _LOGGER.debug("Bestellliste nicht abrufbar: %s", err)
            return None
        if not isinstance(antwort, dict) or not antwort.get("ok") or not isinstance(antwort.get("bestellungen"), list):
            return None
        return antwort

    # ------------------------------------------------------------------ peBs Einkäufe (Kassenzettel)

    async def _einkaeufe_holen(self) -> list[dict[str, Any]] | None:
        """Bons aus peBs Einkäufe (Dienst ``pebs_einkaeufe.bons``); None, wenn sie nicht erreichbar ist."""
        if not self.hass.services.has_service(EINKAEUFE_DOMAIN, EINKAEUFE_DIENST):
            return None
        try:
            antwort = await self.hass.services.async_call(EINKAEUFE_DOMAIN, EINKAEUFE_DIENST, {}, blocking=True,
                                                          return_response=True)
        except Exception as err:  # noqa: BLE001 – ohne peBs Einkäufe geht es mit der letzten Zuordnung weiter
            _LOGGER.debug("peBs Einkäufe nicht abrufbar: %s", err)
            return None
        if not isinstance(antwort, dict) or not antwort.get("ok") or not isinstance(antwort.get("bons"), list):
            return None
        return [b for b in antwort["bons"] if isinstance(b, dict) and b.get("id")]

    @callback
    def _einkaeufe_geaendert(self, _event: Event | None = None) -> None:
        if self._einkauf_nachlauf:
            self._einkauf_nachlauf()
        self._einkauf_nachlauf = async_call_later(self.hass, EINKAEUFE_NACHLAUF_S, self._einkaeufe_neu)

    async def _einkaeufe_neu(self, _jetzt: Any = None) -> None:
        self._einkauf_nachlauf = None
        await self.async_berechnen("peBs Einkäufe geändert")

    def _bestell_quellen(self) -> set[str]:
        b = self.daten.get("bestellungen") or {}
        return {x for x in (b.get("quelle"), b.get("daten")) if x}

    @callback
    def _lovelace_geaendert(self, event: Event) -> None:
        """Dashboard der Bestellliste gespeichert (Abgleich, Korrektur) → nach einer Pause neu einordnen."""
        if event.data.get("url_path") not in self._bestell_quellen():
            return
        if self._bestell_nachlauf:
            self._bestell_nachlauf()
        self._bestell_nachlauf = async_call_later(self.hass, BESTELL_NACHLAUF_S, self._bestell_neu)

    async def _bestell_neu(self, _jetzt: Any = None) -> None:
        self._bestell_nachlauf = None
        await self.async_berechnen("Bestellliste geändert")

    async def _bestell_nachstart(self, _jetzt: Any = None) -> None:
        if self.hass.services.has_service(BESTELLLISTE_DOMAIN, BESTELLLISTE_DIENST) and not (
                self.ergebnis.get("bestellungen") or {}).get("frisch"):
            await self.async_berechnen("Bestellliste geladen")

    async def async_warengruppe(self, warengruppe: str, kategorie: str | None, stichwoerter: str | None,
                                loeschen: bool) -> dict[str, Any]:
        """Eigene Zuordnung Warengruppe → Kategorie (mit Stichwörtern: nur für passende Artikel)."""
        anp = self.daten["anpassungen"]
        anp["warengruppen"] = bestellungen.warengruppe_setzen(anp.get("warengruppen") or [], warengruppe, kategorie,
                                                             stichwoerter, loeschen)
        await self.async_berechnen("Warengruppe geändert")
        return {"warengruppen": anp["warengruppen"]}

    async def async_paypal_konto(self, mandat: str, name: str | None) -> dict[str, Any]:
        """Ab 1.38.0: Namen für ein anderes PayPal-Konto (SEPA-Mandat) merken; leer entfernt ihn."""
        anp = self.daten["anpassungen"]
        anp["paypal_konten"] = paare.namen_setzen(anp.get("paypal_konten"), mandat, name)
        await self.async_berechnen("PayPal-Konto benannt")
        return {"name": anp["paypal_konten"].get(mandat, "")}

    # ------------------------------------------------------------------ Google-Belege aus dem Postfach

    def _play_da(self) -> bool:
        """peBs Google Play eingerichtet? Dann kommen die Belege von dort (sie liest alle Mails von Google Play)."""
        return self.hass.services.has_service(PLAY_DOMAIN, PLAY_KAEUFE)

    def _google_verfuegbar(self) -> bool:
        return self._play_da() or self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_POSTFACH)

    def _google_ab(self) -> dt.date:
        """Belege ab etwas vor der ersten Buchung (ohne Buchungen: gut ein Jahr zurück)."""
        erste = min((b["datum"] for b in self.daten["buchungen"].values() if b.get("datum")), default=None)
        return (dt.date.fromisoformat(erste) if erste else dt_util.now().date() - dt.timedelta(days=400)) - \
            dt.timedelta(days=GOOGLE_VORLAUF_TAGE)

    async def _play_neu(self, _ereignis: Any = None) -> None:
        if self._play_da():
            await self.async_google_holen("peBs Google Play")

    def google_abruf(self) -> dict[str, Any]:
        """Stand des Abrufs für Karte und Diagnose (ohne Inhalte)."""
        g = self.daten.get("google") or {}
        return {"verfuegbar": self._google_verfuegbar(), "laeuft": bool(self._google_task and not
                                                                          self._google_task.done()),
                "zeit": g.get("zeit"), "fehler": g.get("fehler"), "grund": g.get("grund"),
                "gelesen": len(g.get("gelesen") or {}), "belege": len(g.get("belege") or {}),
                "neu_zuletzt": g.get("neu_zuletzt") or 0, "intervall_h": GOOGLE_INTERVALL_H,
                "quelle": "google_play" if self._play_da() else "postfach" if self._google_verfuegbar() else None,
                "play_stand": g.get("play_stand") if self._play_da() else None}

    async def _google_zeitplan(self, _jetzt: Any = None) -> None:
        # nicht auf das Ende warten: ein langer erster Abruf soll nichts aufhalten (auch nicht das Beenden)
        if self._google_verfuegbar() and not self.hass.is_stopping:
            await self.async_google_holen("Zeitplan")

    async def _google_beenden(self, _ereignis: Event | None = None) -> None:
        for task in (self._google_task, self._paypal_task):
            if task and not task.done():
                task.cancel()
        self._speichern_spaeter()

    async def async_google_holen(self, grund: str, neu: bool = False, warten: bool = False,
                                 zeitlimit: float | None = GOOGLE_WARTEN_S) -> dict[str, Any]:
        """Neue Belege holen; läuft schon ein Abruf, wird auf ihn gewartet bzw. sein Stand gemeldet. Ohne ``warten``
        (oder nach ``zeitlimit`` Sekunden) läuft der Abruf im Hintergrund weiter – die Karte zeigt den Stand."""
        if not self._google_verfuegbar():
            return {"ok": False, "fehler": "Der peBs Assistent mit E-Mail-Postfach ist nicht eingerichtet – über ihn "
                                           "kommen die Belege.", **self.google_abruf()}
        if self.hass.is_stopping:
            return {"ok": False, "fehler": "Home Assistant wird gerade beendet.", **self.google_abruf()}
        if not self._google_task or self._google_task.done():
            self._google_task = self.entry.async_create_background_task(
                self.hass, self._google_lauf(grund, neu), f"{DOMAIN}_google")
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        if not warten:
            return {"ok": True, **self.google_abruf()}
        try:
            erg = await asyncio.wait_for(asyncio.shield(self._google_task), zeitlimit)
        except TimeoutError:
            return {"ok": True, "im_hintergrund": True, **self.google_abruf()}
        return {**erg, **self.google_abruf()}

    async def _google_lauf(self, grund: str, neu: bool) -> dict[str, Any]:
        if self._play_da():
            return await self._google_von_play(grund, neu)
        g = self.daten.setdefault("google", {})
        if neu or g.get("leser") != google.LESER_VERSION:
            g.update({"belege": {}, "gelesen": {}, "leser": google.LESER_VERSION})
        g.setdefault("belege", {})
        g.setdefault("gelesen", {})
        g["quelle"] = "postfach"
        ab = self._google_ab()
        neue, gelesen, fehler = 0, 0, None
        try:
            for quelle, such in google.SUCHEN.items():
                for _runde in range(GOOGLE_RUNDEN):
                    if self.hass.is_stopping:
                        break
                    antwort = await self.hass.services.async_call(
                        ASSISTENT_DOMAIN, ASSISTENT_POSTFACH,
                        {"suche": such["suche"], "absender": such["absender"], "ab": ab.isoformat(),
                         "bekannte": list(g["gelesen"])[-5000:], "max": GOOGLE_PAKET, "text_len": GOOGLE_TEXT,
                         "textart": "einfach"}, blocking=True, return_response=True)
                    if not isinstance(antwort, dict) or not antwort.get("ok"):
                        fehler = str((antwort or {}).get("fehler") or "Postfach nicht lesbar")[:200]
                        break
                    if antwort.get("ordner"):
                        g["ordner"] = antwort["ordner"]
                    mails = [m for m in antwort.get("mails") or [] if isinstance(m, dict) and m.get("uid")]
                    belege = await self.hass.async_add_executor_job(
                        lambda q=quelle, ms=mails: [(str(m["uid"]), google.mail_lesen(q, m)) for m in ms])
                    for uid, beleg in belege:
                        g["gelesen"][uid] = beleg["id"] if beleg else ""
                        if beleg:
                            g["belege"][beleg["id"]] = beleg
                            neue += 1
                    gelesen += len(mails)
                    self._speichern_spaeter()  # Fortschritt sichern – ein Neustart fängt nicht von vorn an
                    if len(mails) < GOOGLE_PAKET:
                        break
                if fehler or self.hass.is_stopping:
                    break
        except asyncio.CancelledError:
            self._speichern_spaeter()
            raise
        except Exception as err:  # noqa: BLE001 – ohne Postfach geht es mit den gespeicherten Belegen weiter
            _LOGGER.warning("Google-Belege nicht abrufbar: %s", err)
            fehler = f"Postfach nicht erreichbar ({str(err)[:150]})"
        g.update({"zeit": self._jetzt(), "fehler": fehler, "grund": grund, "neu_zuletzt": neue})
        self._speichern_spaeter()
        _LOGGER.debug("Google-Belege: %s Mails gelesen, %s neue Belege", gelesen, neue)
        if neue or neu:
            await self.async_berechnen("Google-Belege")
        else:
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        return {"ok": not fehler, "fehler": fehler, "gelesen_jetzt": gelesen, "neu": neue}

    async def _google_von_play(self, grund: str, neu: bool) -> dict[str, Any]:
        """Belege von peBs Google Play übernehmen – kein eigenes Lesen des Postfachs. „Jetzt holen“ (Dienst) lässt
        peBs Google Play erst neue Mails holen; sonst holt sie alle paar Stunden selbst und meldet neue Belege."""
        g = self.daten.setdefault("google", {})
        belege: dict[str, Any] | None = None
        fehler = None
        try:
            if grund == "Dienst":
                await self.hass.services.async_call(PLAY_DOMAIN, PLAY_AKTUALISIEREN, {"warten": True}, blocking=True,
                                                    return_response=True)
            antwort = await self.hass.services.async_call(
                PLAY_DOMAIN, PLAY_KAEUFE, {"ab": self._google_ab().isoformat()}, blocking=True, return_response=True)
            if isinstance(antwort, dict) and antwort.get("ok"):
                belege = {str(b["id"]): b for b in antwort.get("belege") or [] if isinstance(b, dict) and b.get("id")}
                g["play_stand"] = antwort.get("stand")
            else:
                fehler = str((antwort or {}).get("fehler") or "peBs Google Play gibt keine Belege")[:200]
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 – dann gelten die zuletzt übernommenen Belege
            _LOGGER.warning("Belege von peBs Google Play nicht abrufbar: %s", err)
            fehler = f"peBs Google Play nicht erreichbar ({str(err)[:150]})"
        neue, geaendert = 0, False
        if belege is not None:
            alt = g.get("belege") or {}
            neue = sum(1 for k in belege if k not in alt)
            geaendert = belege != alt
            # eigenes Lesen fängt ohne peBs Google Play wieder von vorn an (gleiche Kennungen – nichts doppelt)
            g.update({"belege": belege, "gelesen": {}, "leser": google.LESER_VERSION, "quelle": "google_play"})
        g.update({"zeit": self._jetzt(), "fehler": fehler, "grund": grund, "neu_zuletzt": neue})
        self._speichern_spaeter()
        if geaendert or neu:
            await self.async_berechnen("Google-Belege")
        else:
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        return {"ok": not fehler, "fehler": fehler, "gelesen_jetzt": len(belege or {}), "neu": neue,
                "quelle": "google_play"}

    # ------------------------------------------------------------------ PayPal-Belege aus dem Postfach (ab 1.40.0)

    def _postfach_da(self) -> bool:
        return self.hass.services.has_service(ASSISTENT_DOMAIN, ASSISTENT_POSTFACH)

    def paypal_abruf(self) -> dict[str, Any]:
        """Stand des Abrufs für Karte und Diagnose (ohne Inhalte)."""
        g = self.daten.get("paypal") or {}
        return {"verfuegbar": self._postfach_da(), "laeuft": bool(self._paypal_task and not self._paypal_task.done()),
                "zeit": g.get("zeit"), "fehler": g.get("fehler"), "grund": g.get("grund"),
                "gelesen": len(g.get("gelesen") or {}), "belege": len(g.get("belege") or {}),
                "neu_zuletzt": g.get("neu_zuletzt") or 0, "intervall_h": GOOGLE_INTERVALL_H}

    async def _paypal_zeitplan(self, _jetzt: Any = None) -> None:
        if self._postfach_da() and not self.hass.is_stopping:
            await self.async_paypal_holen("Zeitplan")

    async def async_paypal_holen(self, grund: str, neu: bool = False, warten: bool = False,
                                 zeitlimit: float | None = GOOGLE_WARTEN_S) -> dict[str, Any]:
        """Neue PayPal-Belege holen – wie ``async_google_holen``: läuft im Hintergrund, ``warten`` höchstens
        ``zeitlimit`` Sekunden."""
        if not self._postfach_da():
            return {"ok": False, "fehler": "Der peBs Assistent mit E-Mail-Postfach ist nicht eingerichtet – über ihn "
                                           "kommen die Belege.", **self.paypal_abruf()}
        if self.hass.is_stopping:
            return {"ok": False, "fehler": "Home Assistant wird gerade beendet.", **self.paypal_abruf()}
        if not self._paypal_task or self._paypal_task.done():
            self._paypal_task = self.entry.async_create_background_task(
                self.hass, self._paypal_lauf(grund, neu), f"{DOMAIN}_paypal")
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        if not warten:
            return {"ok": True, **self.paypal_abruf()}
        try:
            erg = await asyncio.wait_for(asyncio.shield(self._paypal_task), zeitlimit)
        except TimeoutError:
            return {"ok": True, "im_hintergrund": True, **self.paypal_abruf()}
        return {**erg, **self.paypal_abruf()}

    async def _paypal_lauf(self, grund: str, neu: bool) -> dict[str, Any]:
        g = self.daten.setdefault("paypal", {})
        if neu or g.get("leser") != paypal_belege.LESER_VERSION:
            g.update({"belege": {}, "gelesen": {}, "leser": paypal_belege.LESER_VERSION})
        ab = self._google_ab().isoformat()
        neue, gelesen, fehler = 0, 0, None
        try:
            for _runde in range(PAYPAL_RUNDEN):
                if self.hass.is_stopping:
                    break
                antwort = await self.hass.services.async_call(
                    ASSISTENT_DOMAIN, ASSISTENT_POSTFACH,
                    {**paypal_belege.SUCHE, "ab": ab, "bekannte": list(g["gelesen"])[-5000:], "max": GOOGLE_PAKET,
                     "text_len": PAYPAL_TEXT, "textart": "einfach"}, blocking=True, return_response=True)
                if not isinstance(antwort, dict) or not antwort.get("ok"):
                    fehler = str((antwort or {}).get("fehler") or "Postfach nicht lesbar")[:200]
                    break
                mails = [m for m in antwort.get("mails") or [] if isinstance(m, dict) and m.get("uid")]
                belege = await self.hass.async_add_executor_job(
                    lambda ms=mails: [(str(m["uid"]), haendler_belege.lesen(m) or paypal_belege.lesen(m)) for m in ms])
                for uid, beleg in belege:
                    g["gelesen"][uid] = beleg["id"] if beleg else ""
                    if beleg:
                        g["belege"][beleg["id"]] = beleg
                        neue += 1
                gelesen += len(mails)
                self._speichern_spaeter()  # Fortschritt sichern – ein Neustart fängt nicht von vorn an
                if len(mails) < GOOGLE_PAKET:
                    break
        except asyncio.CancelledError:
            self._speichern_spaeter()
            raise
        except Exception as err:  # noqa: BLE001 – dann gelten die gespeicherten Belege
            _LOGGER.warning("PayPal-Belege nicht abrufbar: %s", err)
            fehler = f"Postfach nicht erreichbar ({str(err)[:150]})"
        g.update({"zeit": self._jetzt(), "fehler": fehler, "grund": grund, "neu_zuletzt": neue})
        self._speichern_spaeter()
        if neue or neu:
            await self.async_berechnen("PayPal-Belege")
        else:
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        return {"ok": not fehler, "fehler": fehler, "gelesen_jetzt": gelesen, "neu": neue}

    # ------------------------------------------------------------------ Auswertung

    def _kontext(self, bestell: dict[str, Any] | None = None, bons: list[dict[str, Any]] | None = None
                 ) -> dict[str, Any]:
        gemerkt = self.daten.get("bestellungen") or {}
        e = self.daten.get("einkaeufe") or {}
        einkauf = None  # frische Bons aus peBs Einkäufe – sonst die letzte Zuordnung; ohne beides aus
        if bons is not None or e.get("zuordnung"):
            einkauf = {"bons": bons, "alt": e.get("zuordnung") or {},
                       "zeit": self._jetzt() if bons is not None else e.get("zeit")}
        # frische Zeilen der Bestellliste – sonst die letzte Zuordnung; ohne beides (nie eine Bestellliste) aus
        abgleich = None
        if bestell is not None or gemerkt.get("zuordnung"):
            abgleich = {"zeilen": bestell["bestellungen"] if bestell else None,
                        "alt": gemerkt.get("zuordnung") or {},
                        "alt_unbekannt": gemerkt.get("unbekannt") or {}, "alt_ab": gemerkt.get("ab"),
                        "quelle": (bestell or gemerkt).get("quelle"),
                        "zeit": self._jetzt() if bestell else gemerkt.get("zeit")}
        belege = list(((self.daten.get("google") or {}).get("belege") or {}).values())
        return {"heute": self._heute(), "stand": self.daten.get("stand"),
                # Google-Belege aus dem Postfach – mit dem peBs Assistenten (sonst nur, wenn schon welche da sind)
                "google": {"belege": belege} if belege or self._google_verfuegbar() else None,
                # PayPal-Belege aus dem Postfach (ab 1.40.0) – None, solange noch nie welche geholt wurden
                "paypal": list(((self.daten.get("paypal") or {}).get("belege") or {}).values()) or None,
                "anpassungen": copy.deepcopy(self.daten["anpassungen"]),
                "antworten": copy.deepcopy(self.daten["antworten"]),
                "bekannte_vertraege": copy.deepcopy(self.daten["vertraege_bekannt"]),
                "puffer": float(self.opt.get(CONF_PUFFER) or 0), "ablage": self._ablage_ziel(),
                "bestellungen": abgleich, "einkaeufe": einkauf}

    def _ablage_ziel(self) -> str:
        """Wohin ein neuer Export soll (für Hinweise): der Eingang des Assistenten, sonst der Finanzguru-Ordner."""
        a = self.ablage()
        return (a.get("eingang") or {}).get("text") or a["text"]

    async def async_berechnen(self, grund: str, speichern: bool = True) -> dict[str, Any]:
        async with self._sperre:
            bestell = await self._bestellungen_holen()
            bons = await self._einkaeufe_holen()
            kontext = self._kontext(bestell, bons)
            try:
                erg = await self.hass.async_add_executor_job(gesamt.berechnen, self.daten["buchungen"], kontext)
            except Exception as err:  # noqa: BLE001 – ein Fehler in einer Regel soll die Integration nicht stoppen
                _LOGGER.exception("Auswertung fehlgeschlagen")
                self.status.update({"zustand": "fehler", "meldungen": [f"Auswertung fehlgeschlagen: {err}"]})
                async_dispatcher_send(self.hass, SIGNAL_NEU)
                return {"status": "fehler", "fehler": str(err)}
            self.vorbereitet = erg.pop("_buchungen")
            self.daten["vertraege_bekannt"] = erg.pop("_bekannte_vertraege")
            e_zuordnung = erg.pop("_einkauf_zuordnung", None)
            if bons is not None and e_zuordnung is not None:
                self.daten["einkaeufe"] = {"zeit": self._jetzt(), "zuordnung": e_zuordnung}
            zuordnung = erg.pop("_bestell_zuordnung", None)
            unbekannt = erg.pop("_bestell_unbekannt", None)
            bestell_ab = erg.pop("_bestell_ab", None)
            if bestell is not None and zuordnung is not None:
                self.daten["bestellungen"] = {"zeit": self._jetzt(), "quelle": bestell.get("quelle"),
                                              "daten": bestell.get("daten"), "zuordnung": zuordnung,
                                              "unbekannt": unbekannt or {}, "ab": bestell_ab}
            if self.status.get("zustand") in ("startet", "prüft", "rechnet", "fehler"):
                self.status["zustand"] = "ok"
            self.status["letzte_auswertung"] = self._jetzt()
            self.status["grund_auswertung"] = grund
            erg["status"] = dict(self.status)
            erg["ablage"] = self.ablage()
            erg["importe"] = list(reversed(self.daten["importe"][-15:]))
            eigene = self.daten["anpassungen"].get("buchungen") or {}
            erg["anpassungen"] = {"regeln": self.daten["anpassungen"].get("regeln") or [],
                                  "namen": self.daten["anpassungen"].get("namen") or [],
                                  "warengruppen": self.daten["anpassungen"].get("warengruppen") or [],
                                  # zugeordnete Belege anderer Integrationen sind keine eigenen Angaben
                                  "buchungen": sum(1 for a in eigene.values() if set(a) - {"belege"}),
                                  "belege": sum(1 for a in eigene.values() if a.get("belege")),
                                  "vertraege": len(self.daten["anpassungen"].get("vertraege") or {})}
            self.ergebnis = erg
            if speichern:
                self._speichern_spaeter()
        async_dispatcher_send(self.hass, SIGNAL_NEU)
        # peBs-Verbund: die Zentrale im peBs Assistenten holt die Hinweise neu (ab 1.32.0)
        self.hass.bus.async_fire(VERBUND_EREIGNIS, {"herkunft": DOMAIN})
        kz = erg["kennzahlen"]
        return {"status": self.status["zustand"], "buchungen": kz["buchungen"], "vertraege": kz["vertraege_aktiv"],
                "hinweise_offen": kz["hinweise_offen"]}

    # ------------------------------------------------------------------ Eingaben

    async def async_vertrag(self, vid: str, felder: dict[str, Any]) -> dict[str, Any]:
        anp = self.daten["anpassungen"]["vertraege"]
        if "beendet" in felder:
            # gemerkt wird der Tag der letzten Zahlung: kommt danach wieder eine, läuft der Vertrag weiter
            if felder["beendet"]:
                v = next((x for x in (self.ergebnis or {}).get("vertraege") or [] if x.get("id") == vid), None)
                felder["beendet"] = str((v or {}).get("letzte") or self._heute())[:10]
            else:
                felder["beendet"] = None
        if felder.pop("zuruecksetzen", False):
            anp.pop(vid, None)
        else:
            eintrag = anp.setdefault(vid, {})
            for k, v in felder.items():
                if v in (None, ""):
                    eintrag.pop(k, None)
                else:
                    eintrag[k] = v
            if not eintrag:
                anp.pop(vid, None)
        await self.async_berechnen("Vertrag geändert")
        return {"vertrag": vid, "anpassung": anp.get(vid)}

    async def async_buchung(self, uid: str, felder: dict[str, Any]) -> dict[str, Any]:
        buchung = self.daten["buchungen"].get(uid)
        if buchung is None:
            return {"fehler": f"Buchung {uid} nicht gefunden"}
        anp = self.daten["anpassungen"]["buchungen"]
        alle = felder.pop("name_alle", None)
        if felder.pop("zuruecksetzen", False):
            alt = anp.pop(uid, None) or {}
            if alt.get("belege"):  # zugeordnete Rechnungen gehören nicht zu den eigenen Angaben – sie bleiben
                anp[uid] = {"belege": alt["belege"]}
        else:
            if isinstance(felder.get("name"), str):
                felder["name"] = felder["name"].strip()
            gegenpartei = buchung.get("gegenpartei")
            if alle is True and "name" in felder and gegenpartei:
                # Name für alle Buchungen der Gegenpartei (leer: entfernen); ein Name nur dieser Buchung entfällt
                self._namen_setzen(gegenpartei, felder["name"])
                felder["name"] = None
            elif alle is False and gegenpartei:
                self._namen_setzen(gegenpartei, None)  # gilt nicht mehr für alle, höchstens noch für diese Buchung
            eintrag = anp.setdefault(uid, {})
            for k, v in felder.items():
                if v in (None, ""):
                    eintrag.pop(k, None)
                else:
                    eintrag[k] = v
            if not eintrag:
                anp.pop(uid, None)
        await self.async_berechnen("Buchung geändert")
        return {"buchung": uid, "anpassung": anp.get(uid), "namen": self.daten["anpassungen"]["namen"]}

    async def async_belege(self, eintraege: list[dict[str, Any]]) -> dict[str, Any]:
        """Belege anderer Integrationen (z. B. Rechnungen aus dem peBs Assistenten) an Buchungen hängen oder lösen.
        Ändert nur Anzeige und Suche – deshalb ohne neue Auswertung: die vorbereiteten Buchungen werden direkt
        angepasst (unter der Sperre, damit eine laufende Auswertung die Änderung nicht überschreibt)."""
        async with self._sperre:
            anp = self.daten["anpassungen"]["buchungen"]
            erg = bu.belege_setzen(anp, eintraege, set(self.daten["buchungen"]))
            geaendert = set(erg["gesetzt"]) | set(erg["entfernt"])
            if geaendert:
                for b in self.vorbereitet:
                    if b["uid"] in geaendert:
                        belege = (anp.get(b["uid"]) or {}).get("belege")
                        if belege:
                            b["_belege"] = [dict(x) for x in belege]
                        else:
                            b.pop("_belege", None)
                if self.ergebnis.get("anpassungen"):
                    self.ergebnis["anpassungen"]["belege"] = sum(1 for a in anp.values() if a.get("belege"))
                self._speichern_spaeter()
        if geaendert:
            async_dispatcher_send(self.hass, SIGNAL_NEU)
        return {"ok": True, **erg}

    def _namen_setzen(self, gegenpartei: str, name: str | None) -> None:
        anp = self.daten["anpassungen"]
        anp["namen"] = kat.namen_setzen(anp.get("namen") or [], gegenpartei, name)

    async def async_umbenennen(self, gegenpartei: str, name: str | None) -> dict[str, Any]:
        """Eigener Name für alle Buchungen einer Gegenpartei (auch künftige); ohne Namen wird er entfernt."""
        self._namen_setzen(gegenpartei, name)
        await self.async_berechnen("Name geändert")
        return {"namen": self.daten["anpassungen"]["namen"]}

    async def async_regel(self, text: str, kategorie: str | None, richtung: str | None, loeschen: bool
                          ) -> dict[str, Any]:
        regeln = [r for r in self.daten["anpassungen"]["regeln"] if r.get("text", "").lower() != text.lower()]
        if not loeschen:
            regeln.append({"text": text, "kategorie": kategorie or "Sonstiges", "richtung": richtung or None})
        self.daten["anpassungen"]["regeln"] = regeln
        await self.async_berechnen("Regel geändert")
        return {"regeln": regeln}

    async def async_antwort(self, hid: str, antwort: str, notiz: str | None,
                            verbund_von: dict[str, Any] | None = None) -> dict[str, Any]:
        """Antwort auf einen Hinweis. ``verbund_von`` = kommt aus einer anderen Integration über die Zentrale
        (peBs-Verbund, ab 1.32.0) – dann nicht wieder an die Zentrale melden."""
        antworten = self.daten["antworten"]
        if antwort == "zuruecksetzen":
            antworten.pop(hid, None)
        else:
            alt = antworten.get(hid) or {}
            antworten[hid] = {"art": antwort if antwort != "notiz" else (alt.get("art") or "notiz"),
                              "notiz": notiz if notiz is not None else alt.get("notiz", ""), "zeit": self._jetzt()}
            if verbund_von:
                antworten[hid]["verbund"] = verbund_von
        await self._antworten_uebernehmen(f"Antwort {antwort}")
        if not verbund_von and antwort != "notiz":
            self.hass.async_create_task(self._verbund_melden(hid))
        return {"hinweis": hid, "antwort": antworten.get(hid)}

    # ------------------------------------------------------------------ peBs-Verbund (ab 1.32.0)

    def _hinweis(self, hid: str) -> dict[str, Any] | None:
        return next((h for h in (self.ergebnis or {}).get("hinweise") or [] if h.get("id") == hid), None)

    def verbund_eintraege(self) -> dict[str, Any]:
        return {"ok": True, "name": verbund.QUELLE_NAME, "karte": verbund.KARTE,
                "eintraege": verbund.eintraege((self.ergebnis or {}).get("hinweise") or [])}

    def verbund_suchen(self, bezuege: list[str]) -> dict[str, Any]:
        return {"ok": True, "name": verbund.QUELLE_NAME, "karte": verbund.KARTE,
                "treffer": verbund.suchen(self.vorbereitet, (self.ergebnis or {}).get("vertraege") or [], bezuege)}

    async def async_verbund_status(self, hid: str, status: str, von: str, von_name: str | None,
                                   notiz: str | None) -> dict[str, Any]:
        """Status aus der Zentrale: in einer anderen Integration erledigt, ignoriert oder wieder geöffnet."""
        h = self._hinweis(hid)
        if not h:
            return {"ok": False, "fehler": "Hinweis nicht gefunden"}
        if verbund.status(h) == status:
            return {"ok": True, "unveraendert": True}
        antwort = {"erledigt": "erledigt", "ignoriert": "ignorieren", "spaeter": "spaeter"}.get(status, "zuruecksetzen")
        name = von_name or von
        text = notiz or (f"In {name} erledigt" if status == "erledigt" else
                         f"In {name} ignoriert" if status == "ignoriert" else "")
        erg = await self.async_antwort(hid, antwort, text if antwort != "zuruecksetzen" else None,
                                       verbund_von={"von": von, "von_name": name, "status": status,
                                                    "zeit": self._jetzt()})
        return {"ok": True, **erg}

    async def _verbund_melden(self, hid: str) -> None:
        """Eigene Antwort an die Zentrale (peBs Assistent) – die erledigt dasselbe in den anderen Integrationen."""
        domain, dienst = VERBUND_ZENTRALE
        h = self._hinweis(hid)
        if not h or not self.hass.services.has_service(domain, dienst):
            return
        try:
            await self.hass.services.async_call(domain, dienst, {
                "herkunft": DOMAIN, "id": hid, "status": verbund.status(h), "titel": str(h.get("titel") or "")[:200],
                "schluessel": h.get("schluessel") or "", "bezuege": list(h.get("bezuege") or [])[:60]},
                blocking=True)
        except Exception as err:  # noqa: BLE001 – die Zentrale darf hier nichts kaputt machen
            _LOGGER.debug("peBs-Verbund: Melden an die Zentrale fehlgeschlagen: %s", err)

    async def _antworten_uebernehmen(self, grund: str) -> None:
        """Antworten auf Hinweise übernehmen, ohne neu auszuwerten (ab 1.33.0): Sie ändern nur, ob ein Hinweis offen
        ist, die Reihenfolge und die Zahl der offenen – eine ganze Auswertung kostet auf dem Home Assistant Yellow eine
        halbe Minute und mehr (so lange wartete jeder Knopf „Erledigt“). Ohne Ergebnis wie bisher neu auswerten. Danach
        wie nach einer Auswertung: Karten benachrichtigen, die Zentrale (peBs-Verbund) holt die Hinweise neu."""
        if not self.ergebnis.get("hinweise"):
            await self.async_berechnen(grund)
            return
        async with self._sperre:  # läuft gerade eine Auswertung, erst danach (sie las die alten Antworten)
            hinweise = pruefungen.antworten_neu_anwenden(self.ergebnis.get("hinweise") or [], self.daten["antworten"],
                                                         self._heute())
            self.ergebnis["hinweise"] = hinweise
            kz = self.ergebnis.get("kennzahlen")
            if isinstance(kz, dict):
                kz["hinweise_offen"] = sum(1 for h in hinweise if h.get("offen"))
            self.status["grund_auswertung"] = grund
            self._speichern_spaeter()
        async_dispatcher_send(self.hass, SIGNAL_NEU)
        self.hass.bus.async_fire(VERBUND_EREIGNIS, {"herkunft": DOMAIN})

    async def async_eintrag_erledigt(self, ziel: str, auftrag: str = "", grund: str = "", antwort: str = "",
                                     rueckgaengig: bool = False, ziele: list[str] | None = None) -> dict[str, Any]:
        """Für den peBs Assistenten (ab 1.33.0, Dienst eintrag_erledigt): Claude hakt einen Hinweis ab, weil der
        Nutzer in seiner Rückfrage gesagt hat, dass es für ihn erledigt ist – samt den offenen Hinweisen derselben Art
        mit demselben Titel (dieselbe Sache). rueckgaengig: die damals abgehakten (ziele) wieder öffnen, aber nur,
        solange sie noch so stehen, wie Claude sie abgehakt hat. Wie eigene Antworten geht beides an die Zentrale
        (peBs-Verbund), damit dieselbe Sache auch in den anderen Integrationen erledigt bzw. wieder offen ist.
        Antwort {ok, text, ziele}."""
        if not ziel.startswith("hinweis:"):
            return {"ok": False, "text": "Diesen Eintrag gibt es in peBs Kontoauszüge nicht zum Abhaken.", "ziele": []}
        hid = ziel.split(":", 1)[1]
        antworten = self.daten["antworten"]
        hinweise = self.ergebnis.get("hinweise") or []
        titel = next((h.get("titel") for h in hinweise if h.get("id") == hid), "") or "Hinweis"
        if rueckgaengig:
            ids = [z.split(":", 1)[1] for z in (ziele or [ziel]) if z.startswith("hinweis:")]
            offen = [i for i in ids if (antworten.get(i) or {}).get("von") == "claude"
                     and (not auftrag or antworten[i].get("auftrag") == auftrag)]
            if not offen:
                return {"ok": False, "ziele": [], "text": f"„{titel}“ wurde inzwischen von Hand geändert – nichts "
                                                          "zurückgenommen."}
            for i in offen:
                antworten.pop(i, None)
            await self._antworten_uebernehmen("Claude: Abhaken zurückgenommen")
            for i in offen:
                self.hass.async_create_task(self._verbund_melden(i))
            return {"ok": True, "ziele": [f"hinweis:{i}" for i in offen],
                    "text": f"Hinweis „{titel}“ steht wieder offen" + (f" ({len(offen)}×)." if len(offen) > 1 else ".")}
        treffer = pruefungen.gleiche_offene(hinweise, hid)
        if not treffer:
            h = next((x for x in hinweise if x.get("id") == hid), None)
            if h is not None:
                art = (h.get("antwort") or {}).get("art") or "erledigt"
                return {"ok": True, "ziele": [], "text": f"Hinweis „{titel}“ war schon {_ART_TEXT.get(art, art)}."}
            return {"ok": False, "ziele": [], "text": "Den Hinweis gibt es nicht mehr (etwa nach einem neuen Export)."}
        jetzt = self._jetzt()
        notiz = (f"Von Claude abgehakt – deine Antwort: {grund}" if grund else "Von Claude abgehakt")[:300]
        for h in treffer:
            antworten[h["id"]] = {"art": "erledigt", "notiz": notiz, "zeit": jetzt, "von": "claude",
                                  "auftrag": auftrag[:40]}
        await self._antworten_uebernehmen("Claude: Hinweis erledigt")
        for h in treffer:
            self.hass.async_create_task(self._verbund_melden(h["id"]))
        n = len(treffer)
        text = f"Hinweis „{treffer[0].get('titel') or titel}“ als erledigt markiert"
        return {"ok": True, "ziele": [f"hinweis:{h['id']}" for h in treffer],
                "text": text + (f" ({n}×)." if n > 1 else ".")}

    def einstellungen(self) -> dict[str, Any]:
        """Gespeicherte Ansicht-Einstellungen der Karte, mit Standardwerten ergänzt."""
        return {"pro_seite": PRO_SEITE_STANDARD, **self.daten["einstellungen"]}

    async def async_einstellungen(self, werte: dict[str, Any]) -> dict[str, Any]:
        """Ansicht-Einstellungen dauerhaft speichern (für alle Geräte gleich); None setzt auf Standard zurück."""
        gespeichert = self.daten["einstellungen"]
        for k, v in werte.items():
            if v is None:
                gespeichert.pop(k, None)
            else:
                gespeichert[k] = v
        self._speichern_spaeter()
        return {"einstellungen": self.einstellungen()}

    # ------------------------------------------------------------------ Abfragen

    def suchen(self, filter_: dict[str, Any]) -> dict[str, Any]:
        return bu.suchen(self.vorbereitet, filter_)

    def auszug(self, konto: str, monat: str) -> dict[str, Any]:
        # ohne Konto: alle Konten in einer Liste (ab 1.37.0)
        return bu.auszug(self.vorbereitet, konto, monat) if konto else bu.auszug_alle(self.vorbereitet, monat)
