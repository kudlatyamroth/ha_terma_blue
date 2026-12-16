"""Home Assistant errors with a translation key and an English fallback message (SPEC-009)."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

# The fallback is the EN translation itself, so logs and tests read the same text as the UI.
EN_MESSAGES: dict[str, str] = {
    key: item["message"]
    for key, item in json.loads(
        (Path(__file__).parent / "translations" / "en.json").read_text(encoding="utf-8")
    )["exceptions"].items()
}


def translated[E: HomeAssistantError](cls: type[E], key: str, /, **placeholders: object) -> E:
    """`cls` with `translation_key=key`; the UI shows it in the user's language."""
    values = {name: str(value) for name, value in placeholders.items()}
    return cls(
        EN_MESSAGES[key].format(**values),
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=values,
    )
