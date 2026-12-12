"""Synology Drive (WebDAV): Ordner mit Finanzguru-Exporten finden, Dateien auflisten und lesen.

Es werden keine eigenen Zugangsdaten gespeichert – die Integration nutzt den Zugang der WebDAV-Integration und
liest nur (PROPFIND und GET).
"""

from __future__ import annotations

import asyncio
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import finanzguru
from .const import KEIN, MAX_GROESSE, WEBDAV_DOMAIN, ZEITLIMIT_S

_DAV = "{DAV:}"
_KOERPER = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getetag/>'
            '<d:getlastmodified/><d:getcontentlength/></d:prop></d:propfind>')
# Freigaben, in denen kein Finanzguru-Export liegt (spart Abfragen bei der Suche)
_AUSLASSEN = re.compile(r"^(?:docker|_?backup|#recycle|@.*|\..*|immich|photos?|video|music|web|web_packages|"
                        r"surveillance|homes|activebackupforbusiness|netbackup|usbshare\d*)$", re.IGNORECASE)


class QuellenFehler(Exception):
    """WebDAV ist nicht erreichbar oder liefert Unerwartetes."""


def webdav_eintraege(hass: HomeAssistant) -> list[Any]:
    return [e for e in hass.config_entries.async_entries(WEBDAV_DOMAIN) if not getattr(e, "disabled_by", None)]


def webdav_zugang(hass: HomeAssistant, wahl: str | None) -> dict[str, Any] | None:
    if wahl == KEIN:
        return None
    eintraege = webdav_eintraege(hass)
    if wahl:
        e = next((x for x in eintraege if x.entry_id == wahl), None)
    else:
        eintraege.sort(key=lambda x: getattr(x, "state", None) is not ConfigEntryState.LOADED)
        e = eintraege[0] if eintraege else None
    if not e:
        return None
    d = dict(e.data or {})
    url = str(d.get("url") or "").strip().rstrip("/")
    if not url:
        return None
    return {"url": url, "user": d.get("username") or "", "pw": d.get("password") or "",
            "ssl": bool(d.get("verify_ssl", True)), "titel": e.title}


def _lesen(xml_text: str) -> list[dict[str, Any]]:
    aus = []
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError as err:
        raise QuellenFehler(f"WebDAV-Antwort nicht lesbar: {err}") from err
    for r in wurzel.findall(f"{_DAV}response"):
        href = unquote(r.findtext(f"{_DAV}href") or "")
        prop = r.find(f"{_DAV}propstat/{_DAV}prop")
        if prop is None:
            continue
        aus.append({"pfad": urlsplit(href).path if "://" in href else href,
                    "ordner": prop.find(f"{_DAV}resourcetype/{_DAV}collection") is not None,
                    "etag": (prop.findtext(f"{_DAV}getetag") or "").strip('"'),
                    "geaendert": prop.findtext(f"{_DAV}getlastmodified") or "",
                    "groesse": int(prop.findtext(f"{_DAV}getcontentlength") or 0)})
    return aus


async def propfind(hass: HomeAssistant, zugang: dict[str, Any], pfad: str) -> list[dict[str, Any]] | None:
    """Einträge eines Ordners (Tiefe 1); None, wenn der Ordner nicht lesbar ist."""
    import aiohttp  # noqa: PLC0415

    session = async_get_clientsession(hass, verify_ssl=zugang["ssl"])
    basis = urlsplit(zugang["url"])
    url = f"{basis.scheme}://{basis.netloc}{quote(pfad.rstrip('/') + '/')}"
    try:
        async with asyncio.timeout(ZEITLIMIT_S):
            async with session.request("PROPFIND", url, auth=aiohttp.BasicAuth(zugang["user"], zugang["pw"]),
                                       data=_KOERPER, headers={"Depth": "1", "Content-Type": "application/xml"}) as a:
                if a.status in (401, 403):
                    raise QuellenFehler("WebDAV lehnt den Zugang ab – Benutzer/Passwort der WebDAV-Integration prüfen.")
                if a.status >= 400:
                    return None
                text = await a.text()
    except (TimeoutError, aiohttp.ClientError):
        return None
    return [e for e in _lesen(text) if e["pfad"].rstrip("/") != pfad.rstrip("/")]


def voller_pfad(zugang: dict[str, Any], ordner: str) -> str:
    wurzel = urlsplit(zugang["url"]).path.rstrip("/")
    o = ordner.strip()
    if wurzel and o.startswith(wurzel):
        return o.rstrip("/")
    return wurzel + ("/" + o.strip("/") if o.strip("/") else "")


def kurzer_pfad(zugang: dict[str, Any], pfad: str) -> str:
    wurzel = urlsplit(zugang["url"]).path.rstrip("/")
    return (pfad[len(wurzel):] if wurzel and pfad.startswith(wurzel) else pfad) or "/"


async def finanzguru_suchen(hass: HomeAssistant, zugang: dict[str, Any], max_abfragen: int = 250) -> list[str]:
    """Ordner mit Finanzguru-Exporten: Ordnername mit „finanzguru“ oder ein Export liegt darin.

    Gesucht wird in den Team-Ordnern und in „Meine Dateien“ von Synology Drive, bis vier Ebenen tief.
    """
    wurzel = urlsplit(zugang["url"]).path.rstrip("/")
    gefunden: list[str] = []
    gesehen: set[str] = set()
    offen = [(wurzel + s, 0) for s in ("", "/home/Drive")]
    abfragen = 0
    while offen and abfragen < max_abfragen and len(gefunden) < 5:
        pfad, tiefe = offen.pop(0)
        if pfad in gesehen:
            continue
        gesehen.add(pfad)
        abfragen += 1
        eintraege = await propfind(hass, zugang, pfad)
        if not eintraege:
            if re.search(r"finanzguru", pfad.rsplit("/", 1)[-1], re.IGNORECASE):
                gefunden.append(kurzer_pfad(zugang, pfad))  # leerer Finanzguru-Ordner: dort ablegen
            continue
        if any(not e["ordner"] and finanzguru.ist_export(e["pfad"]) for e in eintraege):
            gefunden.append(kurzer_pfad(zugang, pfad))
            continue
        for e in eintraege:
            kind = e["pfad"].rstrip("/")
            name = kind.rsplit("/", 1)[-1]
            if not e["ordner"] or kind in gesehen or _AUSLASSEN.match(name):
                continue
            if re.search(r"finanzguru", name, re.IGNORECASE):
                offen.insert(0, (kind, tiefe + 1))  # zuerst hineinschauen
            elif tiefe + 1 <= 3:
                offen.append((kind, tiefe + 1))
    return gefunden


async def finanzguru_in(hass: HomeAssistant, zugang: dict[str, Any], ordner: list[str]) -> list[str]:
    """Finanzguru-Ablage in den Ordnern aus peBs Ordnerstruktur: ein Unterordner mit „finanzguru“ im Namen oder der
    Ordner selbst, wenn darin schon ein Export liegt. Ordner ohne beides und solche, die es nicht gibt, fallen weg."""
    aus: list[str] = []
    for o in ordner:
        eintraege = await propfind(hass, zugang, voller_pfad(zugang, o))
        if not eintraege:
            continue
        unter = next((e for e in eintraege if e["ordner"] and re.search(r"finanzguru", e["pfad"].rstrip("/")
                                                                           .rsplit("/", 1)[-1], re.IGNORECASE)), None)
        if unter is not None:
            aus.append(kurzer_pfad(zugang, unter["pfad"].rstrip("/")))
        elif any(not e["ordner"] and finanzguru.ist_export(e["pfad"]) for e in eintraege):
            aus.append(kurzer_pfad(zugang, voller_pfad(zugang, o)))
    return list(dict.fromkeys(aus))


async def exporte(hass: HomeAssistant, zugang: dict[str, Any], ordner: list[str]) -> list[dict[str, Any]]:
    """Finanzguru-Exporte direkt in den Ordnern (ohne Unterordner)."""
    aus: list[dict[str, Any]] = []
    for o in ordner:
        eintraege = await propfind(hass, zugang, voller_pfad(zugang, o))
        if eintraege is None:
            raise QuellenFehler(f"Ordner „{o}“ ist auf dem WebDAV-Server nicht lesbar.")
        for e in eintraege:
            if not e["ordner"] and finanzguru.ist_export(e["pfad"]) and 0 < e["groesse"] <= MAX_GROESSE:
                aus.append(e)
    return aus


async def datei(hass: HomeAssistant, zugang: dict[str, Any], pfad: str) -> bytes:
    import aiohttp  # noqa: PLC0415

    session = async_get_clientsession(hass, verify_ssl=zugang["ssl"])
    basis = urlsplit(zugang["url"])
    url = f"{basis.scheme}://{basis.netloc}{quote(pfad)}"
    async with asyncio.timeout(ZEITLIMIT_S * 4):
        async with session.get(url, auth=aiohttp.BasicAuth(zugang["user"], zugang["pw"])) as antwort:
            if antwort.status >= 400:
                raise QuellenFehler(f"WebDAV: {pfad.rsplit('/', 1)[-1]} nicht lesbar ({antwort.status}).")
            return await antwort.read()
