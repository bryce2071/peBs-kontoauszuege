"""Logik-Module ohne Home Assistant laden: das Paket wird ohne __init__.py (HA-Teil) registriert."""

from __future__ import annotations

import sys
import types
from pathlib import Path

PAKET = Path(__file__).resolve().parents[1] / "custom_components" / "pebs_kontoauszuege"

_cc = sys.modules.get("custom_components") or types.ModuleType("custom_components")
_cc.__path__ = [str(PAKET.parent)]  # type: ignore[attr-defined]
sys.modules["custom_components"] = _cc
_pk = types.ModuleType("custom_components.pebs_kontoauszuege")
_pk.__path__ = [str(PAKET)]  # type: ignore[attr-defined]
sys.modules["custom_components.pebs_kontoauszuege"] = _pk
sys.path.insert(0, str(Path(__file__).resolve().parent))
