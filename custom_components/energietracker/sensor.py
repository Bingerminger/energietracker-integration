"""Sensors: "To do" for the installation; balance, consumption, forecast, tank and payouts per meter."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfMass, UnitOfTime, UnitOfVolume
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_URL, DOMAIN
from .coordinator import EnergietrackerConfigEntry, EnergietrackerCoordinator, instance_id
from .logic import (
    PRICE_ATTRIBUTES,
    REFRESH_AFTER_SWITCH,
    all_meters,
    balance_attributes,
    currency_matches,
    device_name,
    hub_link,
    item_fields,
    meter_icon,
    meter_kind,
    meter_sensor_keys,
    meter_value,
    parse_date,
    price_attributes,
    price_sensor_keys,
    price_switch_at,
    price_unit,
    price_value,
    register_device,
    tank_attributes,
    todo_attributes,
    todo_next,
    todo_upcoming,
)

PARALLEL_UPDATES = 0   # the coordinator fetches, the entities only read

DEVICE_CLASSES = {
    "energy": SensorDeviceClass.ENERGY,
    "water": SensorDeviceClass.WATER,
    "monetary": SensorDeviceClass.MONETARY,
    "duration": SensorDeviceClass.DURATION,
    "volume_storage": SensorDeviceClass.VOLUME_STORAGE,
    "weight": SensorDeviceClass.WEIGHT,
}
UNITS = {
    "kWh": UnitOfEnergy.KILO_WATT_HOUR,
    "m³": UnitOfVolume.CUBIC_METERS,
    "d": UnitOfTime.DAYS,
    "L": UnitOfVolume.LITERS,
    "kg": UnitOfMass.KILOGRAMS,
    "%": PERCENTAGE,
}

#: Whole litres, kilograms and per cent; amounts in cents; the rest with one decimal.
DISPLAY_PRECISION = {"tank_stock": 0, "tank_level": 0}


def installation_device(coordinator: EnergietrackerCoordinator, instance: str) -> DeviceInfo:
    """The device "Energietracker" (one per installation)."""
    return DeviceInfo(
        identifiers={(DOMAIN, instance)},
        name="Energietracker",
        manufacturer="Energietracker",
        sw_version=str(coordinator.data.summary.get("app_version") or "") or None,
        configuration_url=coordinator.config_entry.data.get(CONF_URL),
    )


async def async_setup_entry(
    hass: HomeAssistant, entry: EnergietrackerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    instance = instance_id(entry)
    # The installation first, so the meters can name it as their hub. How the
    # registry takes a device and how a meter names its hub depend on the
    # version of Home Assistant (logic.register_device, logic.hub_link).
    hub = register_device(dr.async_get(hass), entry.entry_id, installation_device(coordinator, instance))
    via = hub_link(DeviceInfo, hub.id, (DOMAIN, instance))
    entities: list[SensorEntity] = [
        TodoCountSensor(coordinator, instance),
        TodoNextSensor(coordinator, instance),
        TodoNextDateSensor(coordinator, instance),
        TodoUpcomingSensor(coordinator, instance),
        TodoUpcomingDateSensor(coordinator, instance),
    ]
    # Meters (and groups with a group contract) as they are now; a new meter in
    # Energietracker appears after reloading the integration.
    for meter in all_meters(coordinator.data.summary):
        entities.extend(MeterSensor(coordinator, instance, meter, key, via) for key in meter_sensor_keys(meter))
        # Energietracker 3.15.0: prices for the energy dashboard
        entities.extend(PriceSensor(coordinator, instance, meter, key, via) for key in price_sensor_keys(meter))
    async_add_entities(entities)


class EnergietrackerEntity(CoordinatorEntity[EnergietrackerCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str) -> None:
        super().__init__(coordinator)
        self._instance = instance

    def _installation(self) -> DeviceInfo:
        return installation_device(self.coordinator, self._instance)


# ── "To do" ────────────────────────────────────────────────────────────────


class TodoCountSensor(EnergietrackerEntity, SensorEntity):
    """Number of due items; overdue, due soon, next appointment and the items as attributes."""

    _attr_translation_key = "todo_count"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:clipboard-check-outline"
    # The list changes with every title; the recorder keeps only the numbers.
    _unrecorded_attributes = frozenset({"items", "next_upcoming"})

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str) -> None:
        super().__init__(coordinator, instance)
        self._attr_unique_id = f"{instance}_todo_count"
        self._attr_device_info = self._installation()

    @property
    def native_value(self) -> int | None:
        count = self.coordinator.data.todo.get("count")
        return int(count) if isinstance(count, int) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return todo_attributes(self.coordinator.data.todo)


class TodoNextSensor(EnergietrackerEntity, SensorEntity):
    """Title of the next item (overdue first, then urgent, then by date)."""

    _attr_translation_key = "todo_next"
    _attr_icon = "mdi:calendar-alert"

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str) -> None:
        super().__init__(coordinator, instance)
        self._attr_unique_id = f"{instance}_todo_next"
        self._attr_device_info = self._installation()

    @property
    def native_value(self) -> str | None:
        nxt = todo_next(self.coordinator.data.todo)
        return str(nxt.get("title"))[:255] if nxt else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nxt = todo_next(self.coordinator.data.todo) or {}
        return {k: nxt.get(k) for k in ("date", "kind", "severity")}


class TodoNextDateSensor(EnergietrackerEntity, SensorEntity):
    """When the next item is due."""

    _attr_translation_key = "todo_next_date"
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str) -> None:
        super().__init__(coordinator, instance)
        self._attr_unique_id = f"{instance}_todo_next_date"
        self._attr_device_info = self._installation()

    @property
    def native_value(self) -> date | None:
        nxt = todo_next(self.coordinator.data.todo)
        return parse_date(nxt.get("date")) if nxt else None


class TodoUpcomingSensor(EnergietrackerEntity, SensorEntity):
    """Title of the next appointment that is not due yet (Energietracker 3.10.0)."""

    _attr_translation_key = "todo_upcoming"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str) -> None:
        super().__init__(coordinator, instance)
        self._attr_unique_id = f"{instance}_todo_upcoming"
        self._attr_device_info = self._installation()

    @property
    def native_value(self) -> str | None:
        nxt = todo_upcoming(self.coordinator.data.todo)
        return str(nxt.get("title"))[:255] if nxt else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nxt = item_fields(todo_upcoming(self.coordinator.data.todo)) or {}
        return {k: nxt.get(k) for k in ("date", "kind", "severity")}


class TodoUpcomingDateSensor(EnergietrackerEntity, SensorEntity):
    """When the next appointment is."""

    _attr_translation_key = "todo_upcoming_date"
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str) -> None:
        super().__init__(coordinator, instance)
        self._attr_unique_id = f"{instance}_todo_upcoming_date"
        self._attr_device_info = self._installation()

    @property
    def native_value(self) -> date | None:
        nxt = todo_upcoming(self.coordinator.data.todo)
        return parse_date(nxt.get("date")) if nxt else None


# ── per meter ──────────────────────────────────────────────────────────────


class MeterSensor(EnergietrackerEntity, SensorEntity):
    """Balance, consumption since 1 January, forecast of the next 12 months, days since the last reading.

    Heating oil and pellets add stock and fill level of the tank, a feed-in
    contract the payouts (Energietracker 3.13.0). A group with a group
    contract gets its own device with the balance and, from Energietracker
    3.13.0 on, the forecast of the group contract and its costs.

    Balance with Energietracker's sign: positive = back-payment (feed-in:
    payout), negative = refund; the state is the balance up to today, the
    attributes add the balance expected at settlement and the measured balance
    up to the last reading. No state class: these are evaluations, not meter
    readings; for the energy dashboard use the meters of Home Assistant.
    """

    def __init__(
        self, coordinator: EnergietrackerCoordinator, instance: str, meter: dict[str, Any], key: str, via: dict[str, Any]
    ) -> None:
        super().__init__(coordinator, instance)
        self._meter_key = str(meter["key"])
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{instance}_{self._meter_key}_{key}"
        device_class, unit = meter_kind(meter, key)
        self._attr_device_class = DEVICE_CLASSES.get(device_class or "")
        if device_class == "monetary":
            unit = str(coordinator.data.summary.get("currency") or "EUR")
            self._attr_suggested_display_precision = 2
        elif key in DISPLAY_PRECISION:
            self._attr_suggested_display_precision = DISPLAY_PRECISION[key]
        elif key != "days_since_reading":
            self._attr_suggested_display_precision = 1
        # Symbol of the utility for consumption and forecast (otherwise a lightning bolt for every kWh)
        if icon := meter_icon(meter, key):
            self._attr_icon = icon
        self._attr_native_unit_of_measurement = UNITS.get(unit or "", unit)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{instance}_{self._meter_key}")},
            name=device_name(meter),
            manufacturer="Energietracker",
            model=str(meter.get("utility_label") or meter.get("utility") or "") or None,
            **via,
        )

    def _meter(self) -> dict[str, Any] | None:
        for m in all_meters(self.coordinator.data.summary):
            if m.get("key") == self._meter_key:
                return m
        return None

    @property
    def available(self) -> bool:
        return super().available and self._meter() is not None

    @property
    def native_value(self) -> float | int | None:
        meter = self._meter()
        return meter_value(meter, self._key) if meter else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The balance carries the expected and the measured balance (Energietracker 3.10.0), the stock the capacity."""
        if self._key not in ("balance", "tank_stock"):
            return None
        meter = self._meter()
        if not meter:
            return None
        return balance_attributes(meter) if self._key == "balance" else tank_attributes(meter)


class PriceSensor(MeterSensor):
    """Price for the energy dashboard (Energietracker 3.15.0): unit price (feed-in tariff), per m³ for gas, standing
    charge per day.

    For "Use an entity with current price" and, from the Home Assistant version with fixed costs on, for the standing
    charge. No device class (a price is no amount of money), state class measurement for a price curve in the
    statistics, unit in the currency of Energietracker. The value switches to the next change by itself
    (logic.price_value); a timer only writes the state at that moment and asks for the following change afterwards.
    Unavailable when Energietracker counts in another currency than Home Assistant (repair issue).
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset(PRICE_ATTRIBUTES)

    def __init__(
        self, coordinator: EnergietrackerCoordinator, instance: str, meter: dict[str, Any], key: str, via: dict[str, Any]
    ) -> None:
        super().__init__(coordinator, instance, meter, key, via)
        self._attr_device_class = None
        self._attr_suggested_display_precision = 4
        self._attr_icon = "mdi:cash-clock" if key == "base_price_day" else "mdi:cash"
        self._currency = str(coordinator.data.summary.get("currency") or "EUR")
        self._attr_native_unit_of_measurement = price_unit(meter, key, self._currency)
        self._unsub_switch: CALLBACK_TYPE | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._cancel_switch)
        self._schedule_switch()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._schedule_switch()
        super()._handle_coordinator_update()

    @callback
    def _cancel_switch(self) -> None:
        if self._unsub_switch is not None:
            self._unsub_switch()
            self._unsub_switch = None

    @callback
    def _schedule_switch(self) -> None:
        self._cancel_switch()
        meter = self._meter()
        when = price_switch_at(meter, self._key) if meter else None
        if when is not None and when > dt_util.utcnow():
            self._unsub_switch = async_track_point_in_utc_time(self.hass, self._switch, when)

    @callback
    def _switch(self, _now: datetime) -> None:
        self._unsub_switch = None
        self.async_write_ha_state()
        async_call_later(self.hass, REFRESH_AFTER_SWITCH, self._refresh)

    async def _refresh(self, _now: datetime) -> None:
        await self.coordinator.async_request_refresh()

    @property
    def available(self) -> bool:
        summary = self.coordinator.data.summary
        return super().available and currency_matches(summary.get("currency"), self.hass.config.currency) \
            and str(summary.get("currency") or "EUR") == self._currency

    @property
    def native_value(self) -> float | None:
        meter = self._meter()
        return price_value(meter, self._key, dt_util.utcnow()) if meter else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        meter = self._meter()
        return price_attributes(meter, self._key, dt_util.utcnow()) if meter else None
