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
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import buchungen as bu
from . import ablageorte, finanzguru, gesamt, hilfen, quellen
from . import kategorien as kat
from .const import (
    ORDNER_THEMEN,
    ABLAGE_HILFE,
    ABLAGE_HILFE_EINGANG,
    ASSISTENT_DOMAIN,
    EINGANG_RUHE_MIN,
    ANDERE_DIENSTE,
    CONF_ANDERE,
    CONF_INTERVALL,
    CONF_ORDNER,
    CONF_PUFFER,
    CONF_WEBDAV,
    DOMAIN,
    EREIGNIS_IMPORT,
    LESER_VERSION,
    NAME,
    PRO_SEITE_STANDARD,
    REPO,
    SIGNAL_NEU,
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
    "anpassungen": {"vertraege": {}, "buchungen": {}, "regeln": [], "namen": []},
    "antworten": {},
    "vertraege_bekannt": {},
    "einstellungen": {},  # Ansicht der Karte, z. B. {"pro_seite": 100}
}
IMPORTE_MAX = 60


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

    async def async_stop(self) -> None:
        for ab in self._abmelden:
            ab()
        self._abmelden.clear()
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

    # ------------------------------------------------------------------ Auswertung

    def _kontext(self) -> dict[str, Any]:
        return {"heute": self._heute(), "stand": self.daten.get("stand"),
                "anpassungen": copy.deepcopy(self.daten["anpassungen"]),
                "antworten": copy.deepcopy(self.daten["antworten"]),
                "bekannte_vertraege": copy.deepcopy(self.daten["vertraege_bekannt"]),
                "puffer": float(self.opt.get(CONF_PUFFER) or 0), "ablage": self._ablage_ziel()}

    def _ablage_ziel(self) -> str:
        """Wohin ein neuer Export soll (für Hinweise): der Eingang des Assistenten, sonst der Finanzguru-Ordner."""
        a = self.ablage()
        return (a.get("eingang") or {}).get("text") or a["text"]

    async def async_berechnen(self, grund: str, speichern: bool = True) -> dict[str, Any]:
        async with self._sperre:
            kontext = self._kontext()
            try:
                erg = await self.hass.async_add_executor_job(gesamt.berechnen, self.daten["buchungen"], kontext)
            except Exception as err:  # noqa: BLE001 – ein Fehler in einer Regel soll die Integration nicht stoppen
                _LOGGER.exception("Auswertung fehlgeschlagen")
                self.status.update({"zustand": "fehler", "meldungen": [f"Auswertung fehlgeschlagen: {err}"]})
                async_dispatcher_send(self.hass, SIGNAL_NEU)
                return {"status": "fehler", "fehler": str(err)}
            self.vorbereitet = erg.pop("_buchungen")
            self.daten["vertraege_bekannt"] = erg.pop("_bekannte_vertraege")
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
                                  # zugeordnete Belege anderer Integrationen sind keine eigenen Angaben
                                  "buchungen": sum(1 for a in eigene.values() if set(a) - {"belege"}),
                                  "belege": sum(1 for a in eigene.values() if a.get("belege")),
                                  "vertraege": len(self.daten["anpassungen"].get("vertraege") or {})}
            self.ergebnis = erg
            if speichern:
                self._speichern_spaeter()
        async_dispatcher_send(self.hass, SIGNAL_NEU)
        kz = erg["kennzahlen"]
        return {"status": self.status["zustand"], "buchungen": kz["buchungen"], "vertraege": kz["vertraege_aktiv"],
                "hinweise_offen": kz["hinweise_offen"]}

    # ------------------------------------------------------------------ Eingaben

    async def async_vertrag(self, vid: str, felder: dict[str, Any]) -> dict[str, Any]:
        anp = self.daten["anpassungen"]["vertraege"]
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

    async def async_antwort(self, hid: str, antwort: str, notiz: str | None) -> dict[str, Any]:
        antworten = self.daten["antworten"]
        if antwort == "zuruecksetzen":
            antworten.pop(hid, None)
        else:
            alt = antworten.get(hid) or {}
            antworten[hid] = {"art": antwort if antwort != "notiz" else (alt.get("art") or "notiz"),
                              "notiz": notiz if notiz is not None else alt.get("notiz", ""), "zeit": self._jetzt()}
        await self.async_berechnen(f"Antwort {antwort}")
        return {"hinweis": hid, "antwort": antworten.get(hid)}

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
        return bu.auszug(self.vorbereitet, konto, monat)
