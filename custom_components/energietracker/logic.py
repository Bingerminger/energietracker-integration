"""Pure helpers of the Energietracker integration.

No Home Assistant imports here, so the logic can be tested with the standard
library alone (tests/test_logic.py).

Energietracker answers every API call as ``{"success": true, "data": ...}``.
The integration reads two endpoints:

* ``GET /api/summary``: key figures per meter (stability class A,
  ``summary_version``),
* ``GET /api/todo``: the "To do" list (stability class A, ``todo_version``).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import ipaddress
import re
from typing import Any
import unicodedata
from urllib.parse import urlsplit

API_PREFIX = "/api.php/api"

#: Oldest Energietracker the integration works with: ``GET /api/todo`` came
#: with 3.9.0. Older installations get a repair issue instead of empty sensors.
MIN_APP_VERSION = (3, 9, 0)

#: Sensors per meter, in this order.
METER_SENSORS = ("balance", "year_to_date", "forecast_12m", "days_since_reading")

#: Heating oil and pellets (Energietracker ``tank``): stock in the unit of the
#: tank (L or kg) and fill level in per cent.
TANK_SENSORS = ("tank_stock", "tank_level")

#: Feed-in (Energietracker 3.13.0, ``contract.payouts_*``): paid out in the
#: billing year, still outstanding up to today and at settlement.
PAYOUT_SENSORS = ("payouts_received", "payouts_open", "payouts_open_at_settle")

#: A group with a group contract (Energietracker 3.13.0,
#: ``group_forecast_12m``): forecast of the next 12 months and its costs with
#: standing charge.
GROUP_FORECAST_SENSORS = ("forecast_12m", "forecast_12m_cost")

#: Every sensor key a meter or a group can get.
ALL_METER_SENSORS = tuple(dict.fromkeys(METER_SENSORS + TANK_SENSORS + PAYOUT_SENSORS + GROUP_FORECAST_SENSORS))

#: Attributes of the balance sensor, taken from the meter's ``contract``
#: (Energietracker 3.10.0; older versions leave them empty).
BALANCE_ATTRIBUTES = (
    "projected_end_balance",
    "projected_end_balance_total",
    "projected_end_range_total",
    "measured_balance",
    "measured_until",
)

#: Attributes of the stock sensor, taken from the meter's ``tank``.
TANK_ATTRIBUTES = ("capacity", "estimated_from")

#: Units of a tank that get a device class; any other unit stays as it is.
TANK_UNIT_CLASSES = {"L": "volume_storage", "kg": "weight"}

#: Symbol of each utility, by its key in Energietracker (``utility`` in /api/summary), for consumption and
#: forecast. Without it Home Assistant shows the symbol of the device class: a lightning bolt for every kWh, also
#: for gas, heating oil, pellets and district heating. An unknown utility keeps that symbol.
UTILITY_ICONS = {
    "gas": "mdi:fire",
    "strom": "mdi:lightning-bolt",
    "wasser": "mdi:water",
    "fernwaerme": "mdi:home-thermometer",
    "heizoel": "mdi:barrel",
    "pellets": "mdi:grain",
    "pv_einspeisung": "mdi:transmission-tower-export",
    "pv_erzeugung": "mdi:solar-power",
    "waerme": "mdi:radiator",
}

#: Sensors that show the symbol of their utility.
UTILITY_ICON_SENSORS = ("year_to_date", "forecast_12m")

#: Sensors without a device class get a symbol of their own.
SENSOR_ICONS = {"tank_level": "mdi:gauge"}

#: Prices for the energy dashboard (Energietracker 3.15.0, ``price`` per meter, ``group_contract.price``): sensor key
#: → field of the block. The feed-in gets its tariff under a name of its own; the group device only the standing charge.
PRICE_FIELDS = {
    "working_price": "working_price",
    "feed_in_tariff": "working_price",
    "working_price_m3": "working_price_m3",
    "base_price_day": "base_price_day",
}
PRICE_SENSORS = tuple(PRICE_FIELDS)

#: Attributes of the price sensors (not recorded): the next change, whether the contract runs on as assumed, the gas
#: factor of the day (gas) and the two parts of the water price (water).
PRICE_ATTRIBUTES = ("next_change", "next_value", "assumed", "gas_factor", "drinking_water_price", "wastewater_price")

#: The standing charge switches a little before midnight: Home Assistant books fixed costs at the start of the day with
#: the state the entity has then, so the new value must already stand. A unit price switches exactly at midnight.
PRICE_LEAD = {"base_price_day": timedelta(seconds=10)}

#: After a switch the integration asks Energietracker for the following change.
REFRESH_AFTER_SWITCH = timedelta(seconds=90)

#: Fields of a "To do" item that go into state attributes.
ITEM_FIELDS = ("title", "date", "kind", "severity")

#: How many "To do" items go into the attribute ``items`` (state attributes
#: are stored in the recorder; keep them small).
MAX_ITEMS = 20


def normalize_url(raw: str) -> str:
    """Base address of the app, without a trailing slash and without ``/api.php``.

    Accepts what people paste: ``http://nas.local:8080/``,
    ``http://nas.local:8080/energietracker/api.php`` or the address of the
    app in Home Assistant (``http://1a2b3c4d-energietracker``).
    """
    url = (raw or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("invalid_url")
    if parts.query or parts.fragment or parts.username or parts.password:
        raise ValueError("invalid_url")
    path = parts.path.rstrip("/")
    for tail in ("/api.php/api", "/api.php", "/index.php"):
        if path.endswith(tail):
            path = path[: -len(tail)]
    netloc = parts.netloc
    return f"{parts.scheme}://{netloc}{path}"


def url_label(base: str) -> str:
    """Host, port and folder of a base address, for the title of the entry.

    ``http://nas.local:8080`` and ``http://nas.local/energietracker`` stay
    apart, where the host name alone would read the same twice.
    """
    parts = urlsplit(base)
    return f"{parts.netloc}{parts.path}"


def endpoint(base: str, name: str) -> str:
    """Full address of an endpoint (``summary``, ``todo``)."""
    return f"{base}{API_PREFIX}/{name}"


def clean_token(raw: str | None) -> str:
    """A read key as pasted, without a copied ``Bearer``."""
    token = (raw or "").strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return token


def auth_headers(token: str | None) -> dict[str, str]:
    """Headers for a request; without a key none (sign-in switched off)."""
    token = clean_token(token)
    return {"Authorization": f"Bearer {token}"} if token else {}


def unwrap(payload: Any) -> dict[str, Any]:
    """The ``data`` of an answer; anything else is an invalid response."""
    if not isinstance(payload, dict) or payload.get("success") is not True or not isinstance(payload.get("data"), dict):
        raise ValueError("invalid_response")
    return payload["data"]


def error_code(payload: Any) -> str | None:
    """The catalogue key of an error answer (``{"success": false, "code": "errors.auth.readOnlyKey"}``), else ``None``.

    Decisions hang on this key, never on the text of the message: the text follows the language of the app.
    """
    code = payload.get("code") if isinstance(payload, dict) else None
    return code if isinstance(code, str) and code else None


def answer_kind(method: str, status: int, code: str | None, optional: bool = False) -> str:
    """What an answer of the app means for the integration (api.EnergietrackerClient raises accordingly):

    * ``ok``: 200, or 201 for a write;
    * ``read_only_key``: 403 ``errors.auth.readOnlyKey``, the key may only read. A write needs another key; this is no
      re-login, the reading goes on;
    * ``invalid_auth``: any other 401 or 403, the key is wrong or missing (Home Assistant asks for a new one);
    * ``not_supported``: 404 of an endpoint marked ``optional``, it came with a later version of the app;
    * ``refused``: a write the app turns down for a reason of its own (404 gone, 409 changed meanwhile, 422 not allowed);
    * ``invalid_response``: anything else.
    """
    if status == 403 and code == "errors.auth.readOnlyKey":
        return "read_only_key"
    if status in (401, 403):
        return "invalid_auth"
    if status == 404 and optional:
        return "not_supported"
    if method.upper() != "GET" and status in (404, 409, 422):
        return "refused"
    if status == 200 or (status == 201 and method.upper() != "GET"):
        return "ok"
    return "invalid_response"


def meter_sensor_keys(meter: dict[str, Any]) -> list[str]:
    """Which sensors a meter gets.

    The balance only with a current contract, the forecast not for heating
    oil and pellets (deliveries, ``tank``); consumption since 1 January and
    days since the last reading always. A tank adds stock and fill level, a
    feed-in contract with ``payouts_received`` (Energietracker 3.13.0) the
    three payout sensors.

    A group gets the balance and, from Energietracker 3.13.0 on, the forecast
    of the group contract.
    """
    if meter.get("group"):
        return ["balance"] + (list(GROUP_FORECAST_SENSORS) if "forecast_12m" in meter else [])
    keys = []
    for key in METER_SENSORS:
        if key == "balance" and meter.get("contract") is None:
            continue
        if key == "forecast_12m" and meter.get("tank") is not None:
            continue
        keys.append(key)
    if isinstance(meter.get("tank"), dict):
        keys.extend(TANK_SENSORS)
    contract = meter.get("contract")
    if isinstance(contract, dict) and contract.get("payouts_received") is not None:
        keys.extend(PAYOUT_SENSORS)
    return keys


def group_meters(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """One stand-in meter per group with a current group contract.

    The balance of a group contract (Energietracker 3.9.0, ``group_contract``
    at each member) belongs to the group; the members carry ``contract:
    null``. One balance sensor per group, so a sum over the balance sensors
    counts it once. Consumption stays with the members.

    Energietracker 3.13.0 adds ``group_forecast_12m`` at each member: the
    forecast of the group with standing charge and advance payment. The
    stand-in carries it as its ``forecast_12m`` (the key only when the app
    sends it, so an older app gets no forecast sensor for the group).
    """
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for meter in summary.get("meters") or []:
        gc = meter.get("group_contract") if isinstance(meter, dict) else None
        if not isinstance(gc, dict) or not gc.get("group_id") or not isinstance(gc.get("contract"), dict):
            continue
        key = f"{meter.get('utility')}.group.{gc['group_id']}"
        if key in seen:
            continue
        seen.add(key)
        group = {
            "key": key,
            "utility": meter.get("utility"),
            "utility_label": meter.get("utility_label"),
            "name": gc.get("name") or gc["group_id"],
            "consumption_unit": meter.get("consumption_unit"),
            "contract": gc["contract"],
            "group": True,
        }
        if "group_forecast_12m" in meter:
            group["forecast_12m"] = meter.get("group_forecast_12m")
        # Energietracker 3.15.0: the standing charge per day of the group, once, on the group's device
        if isinstance(gc.get("price"), dict):
            group["price"] = gc["price"]
        out.append(group)
    return out


def all_meters(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """The meters of the summary and one stand-in per group contract."""
    meters = [m for m in summary.get("meters") or [] if isinstance(m, dict) and m.get("key")]
    return meters + group_meters(summary)


def meter_value(meter: dict[str, Any], key: str) -> float | int | None:
    """Value of one meter sensor, ``None`` when Energietracker has none."""
    if key == "balance":
        return (meter.get("contract") or {}).get("balance")
    if key == "year_to_date":
        return (meter.get("year_to_date") or {}).get("value")
    if key == "forecast_12m":
        return (meter.get("forecast_12m") or {}).get("value")
    if key == "days_since_reading":
        return meter.get("days_since_reading")
    if key == "forecast_12m_cost":
        return (meter.get("forecast_12m") or {}).get("cost")
    if key == "tank_stock":
        return (meter.get("tank") or {}).get("stock")
    if key == "tank_level":
        return (meter.get("tank") or {}).get("percent")
    if key == "payouts_received":
        # Energietracker 3.15.0: with an advance plan at the feed-in, "already paid out" on the balance card is the
        # advances up to today plus the payouts outside the plan (``payouts_paid_to_date``); ``payouts_received`` then
        # counts only the payouts outside the plan. Older apps do not send the field.
        contract = meter.get("contract") or {}
        paid = contract.get("payouts_paid_to_date")
        return paid if paid is not None else contract.get("payouts_received")
    if key in PAYOUT_SENSORS:
        return (meter.get("contract") or {}).get(key)
    raise KeyError(key)


def balance_attributes(meter: dict[str, Any]) -> dict[str, Any]:
    """Expected and measured balance next to the balance up to today.

    ``projected_end_balance_total`` is what Energietracker's balance card shows
    as "expected at settlement" (the sum when one bill settles several
    contracts); ``projected_end_range_total`` is ``[low, high]`` when the
    estimate is uncertain, otherwise ``None``; ``measured_balance`` is the
    balance up to the last reading on ``measured_until``.
    """
    contract = meter.get("contract") or {}
    return {key: contract.get(key) for key in BALANCE_ATTRIBUTES}


def tank_attributes(meter: dict[str, Any]) -> dict[str, Any]:
    """Capacity of the tank (in the unit of the stock) and the day from which the stock is estimated.

    ``estimated_from`` is the last day with a known stock (initial stock, a
    delivery "filled up" or a tank reading); from then on Energietracker
    estimates the stock.
    """
    tank = meter.get("tank") or {}
    return {key: tank.get(key) for key in TANK_ATTRIBUTES}


def meter_kind(meter: dict[str, Any], key: str) -> tuple[str | None, str | None]:
    """(device class, unit) of a meter sensor as plain strings.

    ``energy`` for kWh, ``water`` for m³ of the utility ``wasser``,
    ``monetary`` in the currency of the installation, ``duration`` in days.
    The stock of a tank in its own unit: ``volume_storage`` for L,
    ``weight`` for kg, any other unit without a device class.
    """
    if key in ("balance", "forecast_12m_cost") or key in PAYOUT_SENSORS:
        return "monetary", None   # unit: the currency, from the summary
    if key == "days_since_reading":
        return "duration", "d"
    if key == "tank_level":
        return None, "%"
    if key == "tank_stock":
        unit = (meter.get("tank") or {}).get("unit") or None
        return TANK_UNIT_CLASSES.get(unit or ""), unit
    unit = meter.get("consumption_unit") or None
    if unit == "kWh":
        return "energy", "kWh"
    if unit == "m³":
        return ("water" if meter.get("utility") == "wasser" else None), "m³"
    return None, unit


def meter_icon(meter: dict[str, Any], key: str) -> str | None:
    """Symbol of a meter sensor, ``None`` for the symbol of its device class.

    Consumption and forecast show the symbol of the utility (``utility``, never the name of the meter); money,
    days and stock keep the symbol of their device class.
    """
    if key in SENSOR_ICONS:
        return SENSOR_ICONS[key]
    if key in UTILITY_ICON_SENSORS:
        return UTILITY_ICONS.get(str(meter.get("utility") or ""))
    return None


def _comparable(text: str) -> str:
    """Words for a comparison: one form of each letter, without case; hyphens, brackets and spaces separate alike."""
    return " ".join(w for w in re.split(r"[\W_]+", unicodedata.normalize("NFKC", text).casefold()) if w)


def device_name(meter: dict[str, Any]) -> str:
    """``Strom Hauptzähler`` — name of the utility and of the meter.

    The utility goes in front only when the name of the meter already
    contains it at the start of a word (``Hauptzähler Gas``,
    ``Fernwärme-Hauptzähler``, ``Heizöltank``; case does not count, a hyphen
    counts as a space). Inside a word it does not count: in the seven
    languages of the app a short name such as ``Eau`` hides in ``Bureau``.
    Only the name of the device changes: Home Assistant keeps the entity ids
    it once gave, it finds the entities by their unique id and the devices by
    their identifiers.

    ``utility_label`` comes with Energietracker 3.9.0; before that the key of
    the utility stands in.
    """
    label = str(meter.get("utility_label") or meter.get("utility") or "")
    name = str(meter.get("name") or "")
    if label and name and f" {_comparable(label)}" in f" {_comparable(name)}":
        return name.strip()
    return f"{label} {name or meter.get('meter_id') or ''}".strip()


# ── Prices for the energy dashboard (Energietracker 3.15.0) ────────────────
#
# Home Assistant prices every change of its own energy sensor with the state the price entity has at that moment, and
# (from the version with fixed costs on) books a standing charge at the start of each day. Energietracker sends the
# prices of today and the next change (``next.at``: midnight in its time zone, with offset). The value of a sensor is a
# function of the data and of the time alone: from ``next.at`` on (the standing charge a little earlier, PRICE_LEAD)
# it is the value of ``next``, also when the last answer is a few minutes old.


def parse_instant(value: Any) -> datetime | None:
    """``2027-01-01T00:00:00+01:00`` to an aware datetime; without an offset or unreadable ``None``."""
    if not isinstance(value, str):
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def _price(meter: dict[str, Any]) -> dict[str, Any] | None:
    price = meter.get("price")
    return price if isinstance(price, dict) else None


def _next(price: dict[str, Any]) -> dict[str, Any]:
    nxt = price.get("next")
    return nxt if isinstance(nxt, dict) else {}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def price_sensor_keys(meter: dict[str, Any]) -> list[str]:
    """Which price sensors a meter or a group gets: only for a value Energietracker sends, today or at the next change.

    The unit price on a meter (the feed-in tariff on the feed-in), per m³ only for gas, the standing charge per day
    where the contract carries one (on the group's device for a group contract, never on its registers). Without
    ``price`` (Energietracker before 3.15.0, utilities without contracts, tanks) none.
    """
    price = _price(meter)
    if price is None:
        return []
    nxt = _next(price)
    has = lambda field: _number(price.get(field)) is not None or _number(nxt.get(field)) is not None  # noqa: E731
    keys = []
    if has("working_price"):
        keys.append("feed_in_tariff" if meter.get("utility") == "pv_einspeisung" else "working_price")
    if has("working_price_m3"):
        keys.append("working_price_m3")
    if has("base_price_day"):
        keys.append("base_price_day")
    return keys


def price_switch_at(meter: dict[str, Any], key: str) -> datetime | None:
    """When the sensor takes the value of ``next``: ``next.at``, the standing charge PRICE_LEAD earlier."""
    price = _price(meter)
    at = parse_instant(_next(price).get("at")) if price else None
    return at - PRICE_LEAD.get(key, timedelta(0)) if at is not None else None


def _source(meter: dict[str, Any], key: str, now: datetime) -> tuple[dict[str, Any], bool]:
    """The block that holds now (today's or ``next``) and whether ``next`` has taken over."""
    price = _price(meter) or {}
    switch = price_switch_at(meter, key)
    if switch is not None and now >= switch:
        return _next(price), True
    return price, False


def price_value(meter: dict[str, Any], key: str, now: datetime) -> float | None:
    """Value of a price sensor at ``now`` (aware), ``None`` without a price."""
    block, _ = _source(meter, key, now)
    return _number(block.get(PRICE_FIELDS[key]))


def price_unit(meter: dict[str, Any], key: str, currency: str) -> str:
    """``EUR/kWh`` (per unit of consumption), ``EUR/m³`` (gas per m³) or ``EUR/day`` (standing charge).

    Home Assistant takes a price entity whose unit ends in the unit of the energy sensor; a standing charge in the
    currency or the currency per period of the fixed cost (day). It does not check the currency, so the integration
    does (currency_matches).
    """
    if key == "working_price_m3":
        return f"{currency}/m³"
    if key == "base_price_day":
        return f"{currency}/day"
    return f"{currency}/{meter.get('consumption_unit') or 'kWh'}"


def price_attributes(meter: dict[str, Any], key: str, now: datetime) -> dict[str, Any]:
    """The next change and its value (only before it), whether the contract runs on as assumed, the gas factor (gas
    sensors) and the two parts of the water price (water)."""
    price = _price(meter) or {}
    block, switched = _source(meter, key, now)
    nxt = _next(price)
    field = PRICE_FIELDS[key]
    out: dict[str, Any] = {
        "next_change": None if switched else nxt.get("date"),
        "next_value": None if switched else _number(nxt.get(field)),
        "assumed": price.get("assumed") if not switched else None,
    }
    if meter.get("utility") == "gas" and key != "base_price_day":
        out["gas_factor"] = _number(block.get("gas_factor"))
    if meter.get("utility") == "wasser" and key == "working_price":
        out["drinking_water_price"] = _number(block.get("drinking_water_price"))
        out["wastewater_price"] = _number(block.get("wastewater_price"))
    return out


def currency_matches(app_currency: Any, ha_currency: Any) -> bool:
    """Energietracker and Home Assistant count in the same currency (Home Assistant does not check a price's unit)."""
    return isinstance(app_currency, str) and isinstance(ha_currency, str) and app_currency.strip().upper() == ha_currency.strip().upper()


def todo_next(todo: dict[str, Any]) -> dict[str, Any] | None:
    """The next due item (overdue first, then urgent, then by date)."""
    nxt = todo.get("next")
    return nxt if isinstance(nxt, dict) else None


def todo_upcoming(todo: dict[str, Any]) -> dict[str, Any] | None:
    """The next appointment that is not due yet (Energietracker 3.10.0)."""
    nxt = todo.get("next_upcoming")
    return nxt if isinstance(nxt, dict) else None


def item_fields(item: dict[str, Any] | None) -> dict[str, Any] | None:
    """Only the fields a card needs."""
    return {k: item.get(k) for k in ITEM_FIELDS} if isinstance(item, dict) else None


def todo_items(todo: dict[str, Any]) -> list[dict[str, Any]]:
    """The first MAX_ITEMS items, only the fields a card needs."""
    return [item_fields(item) for item in (todo.get("items") or [])[:MAX_ITEMS] if isinstance(item, dict)]


def todo_attributes(todo: dict[str, Any]) -> dict[str, Any]:
    """Attributes of the sensor "To do".

    ``soon`` counts the appointments that fall due within the lead time of
    "due soon" in Energietracker, ``next_upcoming`` is the next of them (both
    3.10.0; ``None`` before).
    """
    return {
        "overdue": todo.get("overdue"),
        "soon": todo.get("soon"),
        "next_upcoming": item_fields(todo_upcoming(todo)),
        "items": todo_items(todo),
    }


# ── Calendars and to-do lists (Energietracker 3.15.0, issue #83) ───────────
#
# ``GET /api/calendar``: the dated entries of the calendar subscription (deadlines, dates, key dates; hints standing on
# "today" stay in "To do") and the advance payments, each list a calendar of its own. ``GET /api/todo`` names per item
# whether and how it can be ticked off (``can_mark_done``, ``done_hint``); the integration shows two lists: "To do" (can
# be ticked off, as in the app) and "Notices" (clear themselves once the data fit, no checkbox). Ticking off goes to
# ``POST /api/todo/done`` with the item's occurrence; undo stays in the app.

#: Energietracker version with calendar and to-do lists; an older app keeps its sensors and gets a repair issue.
FEATURES_APP_VERSION = (3, 15, 0)

#: The two calendars: key of the entity → list in ``/api/calendar``.
CALENDARS = {"deadlines": "events", "payments": "payments"}

#: The two to-do lists: key of the entity → whether its items can be ticked off.
TODO_LISTS = {"todo_list": True, "notices": False}

#: Mark in front of an entry that is done (as in the calendar subscription of the app).
DONE_MARK = "✓ "


def features_app_version() -> str:
    return ".".join(str(n) for n in FEATURES_APP_VERSION)


def calendar_events(calendar: dict[str, Any] | None, key: str) -> list[dict[str, Any]]:
    """The entries of one calendar as plain dicts, sorted by start: ``uid``, ``start``, ``end`` (dates, the end the day
    after, as Home Assistant counts all-day events), ``summary`` (done with "✓ " in front) and ``description``.
    Entries without a readable date are left out."""
    if not isinstance(calendar, dict):
        return []
    out = []
    for raw in calendar.get(CALENDARS[key]) or []:
        if not isinstance(raw, dict):
            continue
        start = parse_date(raw.get("date"))
        end = parse_date(raw.get("end"))
        if start is None:
            continue
        if end is None or end <= start:
            end = start + timedelta(days=1)
        title = str(raw.get("title") or "")
        out.append({
            "uid": str(raw.get("uid") or ""),
            "start": start,
            "end": end,
            "summary": (DONE_MARK if raw.get("done") is True else "") + title,
            "description": raw.get("description") if isinstance(raw.get("description"), str) else None,
        })
    out.sort(key=lambda e: (e["start"], e["summary"], e["uid"]))
    return out


def events_between(events: list[dict[str, Any]], start: date, end: date) -> list[dict[str, Any]]:
    """Entries that overlap the days ``start`` up to before ``end`` (what Home Assistant asks for a view)."""
    return [e for e in events if e["start"] < end and e["end"] > start]


def asked_days(start: datetime, end: datetime) -> tuple[date, date]:
    """The days of a view Home Assistant asks for (local times): from the day of ``start`` up to before the returned
    day. An end exactly at midnight ends before that day; any later time includes its day."""
    after = end.date()
    if (end.hour, end.minute, end.second, end.microsecond) != (0, 0, 0, 0):
        after += timedelta(days=1)
    return start.date(), after


def current_event(events: list[dict[str, Any]], today: date) -> dict[str, Any] | None:
    """The entry of today or the next one (the state of a calendar entity), otherwise ``None``."""
    for e in events:
        if e["end"] > today:
            return e
    return None


def todo_list_items(todo: dict[str, Any] | None, key: str) -> list[dict[str, Any]]:
    """The items of one to-do list: "To do" those the app lets you tick off, "Notices" the others. ``uid`` is the
    occurrence (a ticked appointment comes back as a new item), ``due`` the date, ``description`` what ticking off means.
    Items without ``occurrence`` (app before 3.15.0) are not listed."""
    tickable = TODO_LISTS[key]
    out = []
    for raw in (todo or {}).get("items") or []:
        if not isinstance(raw, dict) or not raw.get("occurrence"):
            continue
        if bool(raw.get("can_mark_done")) is not tickable:
            continue
        out.append({
            "uid": str(raw["occurrence"]),
            "event_uid": str(raw.get("uid") or ""),
            "summary": str(raw.get("title") or "")[:255],
            "due": parse_date(raw.get("date")),
            "description": raw.get("done_hint") if isinstance(raw.get("done_hint"), str) else None,
        })
    return out


def find_todo_item(todo: dict[str, Any] | None, occurrence: str) -> dict[str, Any] | None:
    """The item of "To do" with this occurrence that can be ticked off, otherwise ``None``."""
    for item in todo_list_items(todo, "todo_list"):
        if item["uid"] == occurrence:
            return item
    return None


def tick_refusal(current: dict[str, Any] | None, summary: Any, due: Any, description: Any, completed: bool) -> str | None:
    """Why a change from the list "To do" is refused (translation key), ``None`` for a plain tick-off.

    Home Assistant sends the whole item back (the card: rename, status, description, due date). Only the status may
    change, and only to completed: a gone item first, then a changed text, date or description (``todo_read_only``,
    also when the status stays), then un-ticking (``todo_undo_in_app``: undo is in Energietracker).
    """
    if current is None:
        return "todo_gone"
    if (summary or "") != current["summary"] or due != current["due"] or (description or None) != current["description"]:
        return "todo_read_only"
    if not completed:
        return "todo_undo_in_app"
    return None


#: Why a tick-off did not happen: answer of the app (``code``) → translation key of the error in Home Assistant.
REFUSED = {
    "errors.activity.notManual": "todo_not_tickable",
    "errors.activity.eventNotFound": "todo_gone",
    "errors.activity.occurrenceChanged": "todo_changed",
}


def refused_key(code: str | None) -> str:
    """Translation key for a refused tick-off; an unknown reason is ``todo_refused``."""
    return REFUSED.get(code or "", "todo_refused")


def parse_version(value: Any) -> tuple[int, int, int] | None:
    """``"3.10.0"`` to ``(3, 10, 0)``; a suffix such as ``-dev`` is ignored."""
    if not isinstance(value, str):
        return None
    parts = []
    for part in value.strip().lstrip("vV").split(".")[:3]:
        digits = ""
        for ch in part:
            if not ch.isdigit():
                break
            digits += ch
        if digits == "":
            return None
        parts.append(int(digits))
    if len(parts) != 3:
        return None
    return parts[0], parts[1], parts[2]


def app_too_old(summary: dict[str, Any]) -> str | None:
    """The app version when it is older than MIN_APP_VERSION, otherwise ``None``.

    An unreadable version counts as new enough: the integration then tries
    and reports a missing endpoint as an invalid response.
    """
    version = parse_version(summary.get("app_version"))
    if version is None or version >= MIN_APP_VERSION:
        return None
    return str(summary.get("app_version")).strip()


def min_app_version() -> str:
    return ".".join(str(n) for n in MIN_APP_VERSION)


def parse_date(value: Any) -> date | None:
    """``YYYY-MM-DD`` to a date; anything else ``None``."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


# ── Devices, across the Home Assistant versions ────────────────────────────
#
# Home Assistant 2026.11 made DeviceInfo a dataclass, before it was a
# TypedDict. Using a device info like a dict (unpacking it, ``in``, the key
# sets of the TypedDict) is deprecated in 2026.12 and stops working in
# 2027.12. Both helpers look for a feature, not for a version number, so the
# same code runs from Home Assistant 2026.3 on. They take the class and the
# registry as arguments and import nothing from Home Assistant.


def device_info_has(info_class: Any, field: str) -> bool:
    """Whether the device info of this Home Assistant knows a field.

    ``__annotations__`` lists the fields of the dataclass (2026.11 and later)
    and the keys of the TypedDict before it.
    """
    return field in getattr(info_class, "__annotations__", {})


def hub_link(info_class: Any, hub_id: str, hub_identifier: tuple[str, str]) -> dict[str, Any]:
    """How a meter names its hub, the device "Energietracker".

    By the registry id (``via_device_id``, Home Assistant 2026.8 and later)
    where the device info knows it, otherwise by the identifier pair
    (``via_device``, deprecated and gone in 2027.8).
    """
    if device_info_has(info_class, "via_device_id"):
        return {"via_device_id": hub_id}
    return {"via_device": hub_identifier}


def register_device(registry: Any, config_entry_id: str, device_info: Any) -> Any:
    """Create or update a device in the registry and return it.

    From 2026.11 the registry takes the device info as it is
    (``async_get_or_create_from_info``); before that, its fields as keywords.
    """
    from_info = getattr(registry, "async_get_or_create_from_info", None)
    if from_info is not None:
        return from_info(config_entry_id=config_entry_id, device_info=device_info)
    return registry.async_get_or_create(config_entry_id=config_entry_id, **device_info)


# ── Diagnostics (integration 1.3.0, issue #86) ─────────────────────────────
#
# "Download diagnostics" often ends up attached to a public issue. Titles name suppliers and meters, amounts and dates
# are the household's own. So the file shows the structure, not the content: every field of the answers stays, but a
# text, an id, a date or a number only as its kind. An allow-list keeps what helps to find a fault and says nothing about
# the household: versions, counts, units, currency, kinds and flags. The key never appears, the address only as its kind.

#: Fields whose value stays in the diagnostics (everything else shows only its kind).
DIAGNOSTICS_KEEP = frozenset({
    # versions of the answers and of the app
    "summary_version", "todo_version", "calendar_version", "app_version",
    # counts
    "count", "overdue", "soon", "due", "warnings",
    # units, currency, kinds and states (values the app defines, never typed in by a person)
    "currency", "unit", "consumption_unit", "utility", "utility_label", "role", "capture", "verdict", "kind", "severity",
    "projection_missing", "done_means",
})

#: What a masked value shows instead of itself.
MASK_TEXT, MASK_NUMBER, MASK_DATE, MASK_DATETIME = "<text>", "<number>", "<date>", "<datetime>"

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")

#: Host names that only resolve at home (besides private addresses and names without a dot).
LOCAL_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain", ".fritz.box")


def mask(value: Any, key: str | None = None) -> Any:
    """A value of an answer as the diagnostics show it: structure and kind, the content only for DIAGNOSTICS_KEEP.

    Dictionaries keep their keys (field names of the API), lists their length; ``None`` and true/false stay (they say
    whether a value is there). An empty text stays empty.
    """
    if isinstance(value, dict):
        return {str(k): mask(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v, key) for v in value]
    if value is None or isinstance(value, bool):
        return value
    if key in DIAGNOSTICS_KEEP and isinstance(value, (int, float, str)):
        return value
    if isinstance(value, (int, float)):
        return MASK_NUMBER
    if isinstance(value, str):
        if value == "":
            return ""
        if _ISO_DATE.match(value):
            return MASK_DATE
        if _ISO_DATETIME.match(value):
            return MASK_DATETIME
        return MASK_TEXT
    return f"<{type(value).__name__}>"


def host_kind(host: str) -> str:
    """``ip_private``, ``ip_public``, ``local_name`` (only at home) or ``domain``: what kind of address, not which."""
    host = (host or "").strip("[]").lower()
    if not host:
        return "none"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host or host.endswith(LOCAL_SUFFIXES):
            return "local_name"
        return "domain"
    return "ip_private" if ip.is_private or ip.is_loopback or ip.is_link_local else "ip_public"


def url_view(url: Any) -> dict[str, Any]:
    """The address of the app as the diagnostics show it: scheme, port, whether a sub-folder follows, kind of host."""
    parts = urlsplit(url if isinstance(url, str) else "")
    try:
        port = parts.port
    except ValueError:
        port = None
    return {
        "scheme": parts.scheme or None,
        "host": host_kind(parts.hostname or ""),
        "port": port,
        "sub_folder": bool(parts.path.strip("/")),
    }


def entry_view(entry_data: dict[str, Any]) -> dict[str, Any]:
    """The settings of the entry without the key: only whether one is set."""
    return {
        "url": url_view(entry_data.get("url")),
        "token": "set" if clean_token(entry_data.get("token")) else "empty",
        "verify_ssl": bool(entry_data.get("verify_ssl", True)),
    }


def entity_view(platform: str, translation_key: str | None, disabled: bool, state: Any) -> dict[str, Any]:
    """One entity: platform, its key in the translations, whether it is switched off and whether it has a value."""
    if state is None or state in ("unavailable", "unknown"):
        shown = state
    else:
        shown = "<value>"
    return {"platform": platform, "translation_key": translation_key, "disabled": bool(disabled), "state": shown}


def error_view(err: BaseException | None) -> dict[str, Any] | None:
    """The last error of the coordinator: its class and translation key, never its message (it may hold the address)."""
    if err is None:
        return None
    return {"type": type(err).__name__, "translation_key": getattr(err, "translation_key", None)}


def diagnostics(
    *,
    entry_data: dict[str, Any],
    versions: dict[str, Any],
    last_update_success: bool,
    last_exception: BaseException | None,
    answers: dict[str, Any],
    entities: list[dict[str, Any]],
    issues: list[str],
) -> dict[str, Any]:
    """Everything "Download diagnostics" shows. ``answers``: the last answers of the app by endpoint (``summary``,
    ``todo`` …), masked here; ``issues``: translation keys of the open repair issues of this entry."""
    return {
        "versions": {k: v for k, v in versions.items()},
        "entry": entry_view(entry_data),
        "last_update_success": bool(last_update_success),
        "last_error": error_view(last_exception),
        "issues": sorted(set(issues)),
        "entities": sorted(entities, key=lambda e: (str(e.get("platform")), str(e.get("translation_key")))),
        "answers": {name: mask(answer) for name, answer in answers.items()},
    }
