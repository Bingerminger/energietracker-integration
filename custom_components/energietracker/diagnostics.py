"""Download diagnostics: structure and versions for a fault report, without the key and without the household's data.

What is masked and why: logic.mask and logic.diagnostics.
"""

from __future__ import annotations

from typing import Any

from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .coordinator import EnergietrackerConfigEntry
from .logic import diagnostics, entity_view


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: EnergietrackerConfigEntry) -> dict[str, Any]:
    # Also when the first fetch failed (the coordinator is there, its data not yet): then the last error tells why.
    coordinator = getattr(entry, "runtime_data", None)
    data = getattr(coordinator, "data", None)
    integration = await async_get_integration(hass, DOMAIN)
    summary = getattr(data, "summary", None)
    answers = {name: getattr(data, name, None) for name in ("summary", "todo", "calendar")}

    entities = []
    for reg in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        state = hass.states.get(reg.entity_id)
        entities.append(entity_view(reg.domain, reg.translation_key, reg.disabled_by is not None, state.state if state else None))

    # Repair issues of this entry: our own (their id ends with the entry id) and the re-login Home Assistant raises itself
    issues = [
        str(issue.translation_key)
        for issue in ir.async_get(hass).issues.values()
        if (issue.domain == DOMAIN and issue.issue_id.endswith(entry.entry_id))
        or (issue.issue_domain == DOMAIN and issue.issue_id == f"config_entry_reauth_{DOMAIN}_{entry.entry_id}")
    ]

    return diagnostics(
        entry_data=dict(entry.data),
        versions={
            "home_assistant": HA_VERSION,
            "integration": str(integration.version) if integration.version else None,
            "app": (summary or {}).get("app_version") if isinstance(summary, dict) else None,
        },
        last_update_success=bool(getattr(coordinator, "last_update_success", False)),
        last_exception=getattr(coordinator, "last_exception", None),
        answers=answers,
        entities=entities,
        issues=issues,
    )
