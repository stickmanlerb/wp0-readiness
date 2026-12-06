"""Offline reader for a SYNTHETIC saved-preset XML format.

The format here is invented for WP-0. It is not the Blackmagic export schema;
mapping the real schema is an open decision and needs a sanitized sample.

A saved preset file is never evidence of the live mixer state, so nothing in this
module produces a "passed" status. The best possible outcome is
"matches_saved_file", which no readiness check accepts.
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

EXPECTED_ROOT = "SyntheticSwitcherProfile"
FIELDS = ("video_mode", "program", "preview", "upstream_keys_on", "downstream_keys_on", "fade_to_black", "transition")

SAVED_FILE_NOTE = (
    "Comparison against a saved file only. It is not a readback of the live mixer "
    "and can never satisfy 'sunday_start_state_confirmed'."
)


def _error(code: str, message: str, source: dict) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}, "fields": None, "source": source}


def load_preset(path) -> dict:
    data = Path(path).read_bytes()
    source = {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    # Entity declarations are refused outright instead of relying on parser limits.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        return _error("doctype_not_allowed", "DOCTYPE/ENTITY declarations are not accepted.", source)
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        line, column = exc.position
        return _error("invalid_xml", f"XML is not well-formed (line {line}, column {column}): {exc}.", source)

    if root.tag != EXPECTED_ROOT:
        return _error("unexpected_root", f"Root element is '{root.tag}', expected '{EXPECTED_ROOT}'.", source)

    me = root.find("MixEffect")
    if me is None:
        return _error("missing_field", "MixEffect element is missing.", source)
    fields = {}
    for name in FIELDS:
        value = me.get(name) if name != "video_mode" else root.get("video_mode")
        if value is None:
            return _error("missing_field", f"Field '{name}' is missing.", source)
        fields[name] = value
    return {"ok": True, "error": None, "fields": fields, "source": source}


def compare_to_intended(preset: dict, intended: dict) -> dict:
    """Return error | differs_from_intended | matches_saved_file. Never 'passed'."""
    if not preset.get("ok"):
        return {"status": "error", "differences": [], "error": preset.get("error"), "note": SAVED_FILE_NOTE}
    differences = [
        {"field": name, "intended": want, "saved": preset["fields"].get(name)}
        for name, want in intended.items()
        if preset["fields"].get(name) != want
    ]
    status = "differs_from_intended" if differences else "matches_saved_file"
    return {"status": status, "differences": differences, "error": None, "note": SAVED_FILE_NOTE}
