"""Energietracker for Home Assistant: "To do", balance, consumption and forecast as sensors; deadlines and advance
payments as calendars, "To do" as a to-do list.

Reads ``/api/summary``, ``/api/todo`` and ``/api/calendar`` of a self-hosted Energietracker
(https://github.com/Bingerminger/energietracker) and ticks off items with ``POST /api/todo/done``. Nothing leaves the
home network unless the address you enter lies outside it.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EnergietrackerClient
from .const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DOMAIN
from .coordinator import (
    ISSUE_IDS,
    EnergietrackerConfigEntry,
    EnergietrackerCoordinator,
    instance_id,
    read_only_key_issue_id,
)
from .logic import all_meters

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.CALENDAR, Platform.TODO]


async def async_setup_entry(hass: HomeAssistant, entry: EnergietrackerConfigEntry) -> bool:
    session = async_get_clientsession(hass, verify_ssl=bool(entry.data.get(CONF_VERIFY_SSL, True)))
    client = EnergietrackerClient(session, entry.data[CONF_URL], entry.data.get(CONF_TOKEN))
    coordinator = EnergietrackerCoordinator(hass, entry, client)
    # Before the first fetch: when it fails, "Download diagnostics" still finds the coordinator and its last error
    entry.runtime_data = coordinator
    # A new key (reconfigured) may tick off; the next tick-off tells, the old notice goes
    ir.async_delete_issue(hass, DOMAIN, read_only_key_issue_id(entry))
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EnergietrackerConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: EnergietrackerConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """A meter deleted in Energietracker can be deleted in Home Assistant, a current one cannot."""
    instance = instance_id(entry)
    current = {instance} | {f"{instance}_{m['key']}" for m in all_meters(entry.runtime_data.data.summary)}
    return not any(domain == DOMAIN and ident in current for domain, ident in device_entry.identifiers)


async def async_remove_entry(hass: HomeAssistant, entry: EnergietrackerConfigEntry) -> None:
    """The repair issues of the entry ("too old", "other currency", "key may only read") go with it."""
    for issue_id in ISSUE_IDS:
        ir.async_delete_issue(hass, DOMAIN, issue_id(entry))
