"""Calendars (Energietracker 3.15.0, issue #83): "Deadlines and dates" and "Advance payments".

Both read ``GET /api/calendar`` through the coordinator: the dated entries of the app's calendar subscription (same
uids) and the advance payments. All-day entries; a done one keeps its place with "✓ " in front. Read only: nothing is
written back from a calendar. Unavailable while the app is older than 3.15.0 (repair issue ``features_too_old``).
"""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import EnergietrackerConfigEntry, EnergietrackerCoordinator, instance_id
from .logic import CALENDARS, asked_days, calendar_events, current_event, events_between
from .sensor import EnergietrackerEntity

PARALLEL_UPDATES = 0   # the coordinator fetches, the entities only read


async def async_setup_entry(
    hass: HomeAssistant, entry: EnergietrackerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    instance = instance_id(entry)
    async_add_entities(EnergietrackerCalendar(coordinator, instance, key) for key in CALENDARS)


def _event(e: dict) -> CalendarEvent:
    return CalendarEvent(start=e["start"], end=e["end"], summary=e["summary"], description=e["description"], uid=e["uid"] or None)


class EnergietrackerCalendar(EnergietrackerEntity, CalendarEntity):
    """One calendar of the installation: ``deadlines`` or ``payments``."""

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str, key: str) -> None:
        super().__init__(coordinator, instance)
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{instance}_calendar_{key}"
        self._attr_device_info = self._installation()

    def _events(self) -> list[dict]:
        return calendar_events(self.coordinator.data.calendar, self._key)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.calendar is not None

    @property
    def event(self) -> CalendarEvent | None:
        e = current_event(self._events(), dt_util.now().date())
        return _event(e) if e else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        first, after = asked_days(dt_util.as_local(start_date), dt_util.as_local(end_date))
        return [_event(e) for e in events_between(self._events(), first, after)]
