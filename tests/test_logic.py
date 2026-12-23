"""Tests of the pure logic (custom_components/energietracker/logic.py).

Standard library only, no Home Assistant needed:

    python3 -I -m unittest discover -s tests

logic.py is loaded by its path: the package itself (``__init__.py``) imports
Home Assistant.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import importlib.util
from pathlib import Path
from typing import TypedDict
import unittest

_PATH = Path(__file__).resolve().parents[1] / "custom_components" / "energietracker" / "logic.py"
_SPEC = importlib.util.spec_from_file_location("energietracker_logic", _PATH)
logic = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(logic)

# A meter as /api/summary returns it (invented values).
STROM = {
    "key": "strom.m_strom_main", "utility": "strom", "meter_id": "m_strom_main", "name": "Hauptzähler",
    "unit": "kWh", "consumption_unit": "kWh", "days_since_reading": 7,
    "year_to_date": {"value": 2318.7, "estimated": True},
    "contract": {"balance": -41.3, "provider": "Stadtwerke Musterstadt",
                 # Energietracker 3.10.0: expected and measured balance
                 "projected_end_balance": -12.5, "projected_end_balance_total": -30.25,
                 "projected_end_range_total": [-80.0, 15.0], "measured_balance": -38.9,
                 "measured_until": "2026-10-27", "verdict": "refund"},
    "forecast_12m": {"value": 3120.4, "cost": 1080.55}, "tank": None, "capture": "counter",
    "utility_label": "Strom",
}
WASSER = {"key": "wasser.m_w", "utility": "wasser", "name": "Garten", "consumption_unit": "m³",
          "contract": None, "forecast_12m": None, "tank": None, "year_to_date": None, "days_since_reading": None}
HEIZOEL = {"key": "heizoel.m_t", "utility": "heizoel", "name": "Tank", "consumption_unit": "kWh",
           "contract": {"balance": None}, "forecast_12m": None, "tank": {"stock": 1200}}
# Energietracker 3.13.0: tank as /api/summary returns it (invented values)
OELTANK = {"key": "heizoel.m_oel", "utility": "heizoel", "utility_label": "Heizöl", "name": "Keller",
           "consumption_unit": "kWh", "contract": None, "forecast_12m": None, "days_since_reading": None,
           "year_to_date": {"value": 4120.0, "estimated": True},
           "tank": {"stock": 2631.8, "capacity": 3000.0, "unit": "L", "percent": 87.7, "estimated_from": "2025-09-17"}}
PELLETS = {"key": "pellets.m_lager", "utility": "pellets", "name": "Lager", "consumption_unit": "kWh",
           "contract": None, "forecast_12m": None,
           "tank": {"stock": 4635.4, "capacity": 5000.0, "unit": "kg", "percent": 92.7, "estimated_from": None}}
# Energietracker 3.13.0: feed-in with payouts in the billing year (invented values)
EINSPEISUNG = {"key": "pv_einspeisung.m_pv", "utility": "pv_einspeisung", "utility_label": "PV-Einspeisung",
               "name": "Netz", "consumption_unit": "kWh", "days_since_reading": 3, "tank": None,
               "year_to_date": {"value": 5210.4, "estimated": False}, "forecast_12m": {"value": 6542.6, "cost": 536.48},
               "contract": {"balance": 522.14, "projected_end_balance": 539.9,
                            "payouts_received": 60.0, "payouts_open": 462.14, "payouts_open_at_settle": 479.9}}


class UrlTest(unittest.TestCase):
    def test_what_people_paste(self):
        for raw, want in [
            ("http://nas.local:8080", "http://nas.local:8080"),
            ("  http://nas.local:8080/  ", "http://nas.local:8080"),
            ("http://nas.local/energietracker/api.php", "http://nas.local/energietracker"),
            ("http://nas.local/energietracker/api.php/api", "http://nas.local/energietracker"),
            ("https://192.168.178.20/energietracker/index.php", "https://192.168.178.20/energietracker"),
            ("http://1a2b3c4d-energietracker", "http://1a2b3c4d-energietracker"),
        ]:
            self.assertEqual(want, logic.normalize_url(raw), raw)

    def test_refused(self):
        for raw in ["", "nas.local:8080", "ftp://nas.local", "http://", "http://nas.local/?x=1",
                    "http://user:pw@nas.local", "http://nas.local/#a"]:
            with self.assertRaises(ValueError, msg=raw):
                logic.normalize_url(raw)

    def test_label_keeps_installations_apart(self):
        self.assertEqual("nas.local:8080", logic.url_label("http://nas.local:8080"))
        self.assertEqual("nas.local/energietracker", logic.url_label("https://nas.local/energietracker"))

    def test_endpoint(self):
        self.assertEqual("http://nas.local:8080/api.php/api/todo", logic.endpoint("http://nas.local:8080", "todo"))
        self.assertEqual("http://nas.local/et/api.php/api/summary", logic.endpoint("http://nas.local/et", "summary"))


class TokenTest(unittest.TestCase):
    def test_bearer_once(self):
        self.assertEqual({"Authorization": "Bearer etk_abc"}, logic.auth_headers("etk_abc"))
        self.assertEqual({"Authorization": "Bearer etk_abc"}, logic.auth_headers(" Bearer etk_abc "))
        self.assertEqual({}, logic.auth_headers(""))
        self.assertEqual({}, logic.auth_headers(None))


class ResponseTest(unittest.TestCase):
    def test_unwrap(self):
        self.assertEqual({"count": 0}, logic.unwrap({"success": True, "data": {"count": 0}}))
        for bad in [None, [], {"success": False, "error": "x"}, {"success": True, "data": []}, {"data": {}}]:
            with self.assertRaises(ValueError):
                logic.unwrap(bad)


class MeterTest(unittest.TestCase):
    def test_which_sensors(self):
        self.assertEqual(["balance", "year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(STROM))
        self.assertEqual(["year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(WASSER),
                         "without a contract no balance")
        self.assertEqual(["balance", "year_to_date", "days_since_reading", "tank_stock", "tank_level"],
                         logic.meter_sensor_keys(HEIZOEL), "deliveries have no forecast, but stock and fill level")

    def test_values_and_missing_values(self):
        self.assertEqual(-41.3, logic.meter_value(STROM, "balance"))
        self.assertEqual(2318.7, logic.meter_value(STROM, "year_to_date"))
        self.assertEqual(3120.4, logic.meter_value(STROM, "forecast_12m"))
        self.assertEqual(7, logic.meter_value(STROM, "days_since_reading"))
        for key in ("year_to_date", "forecast_12m", "days_since_reading"):
            self.assertIsNone(logic.meter_value(WASSER, key), key)
        self.assertIsNone(logic.meter_value(HEIZOEL, "balance"))
        with self.assertRaises(KeyError):
            logic.meter_value(STROM, "unknown")

    def test_device_class_and_unit(self):
        self.assertEqual(("energy", "kWh"), logic.meter_kind(STROM, "year_to_date"))
        self.assertEqual(("water", "m³"), logic.meter_kind(WASSER, "forecast_12m"))
        self.assertEqual(("monetary", None), logic.meter_kind(STROM, "balance"))
        self.assertEqual(("duration", "d"), logic.meter_kind(STROM, "days_since_reading"))
        self.assertEqual((None, "m³"), logic.meter_kind({"utility": "gas", "consumption_unit": "m³"}, "year_to_date"))

    def test_device_name(self):
        self.assertEqual("Strom Hauptzähler", logic.device_name(STROM))
        self.assertEqual("wasser Garten", logic.device_name(WASSER), "before 3.9.0 without utility_label")

    def test_device_name_without_the_utility_twice(self):
        """The name of the utility goes in front only when the name of the meter does not contain it yet.

        Case does not count, a hyphen counts as a space, so "Fernwärme-Hauptzähler" stays as it is.
        """
        for label, name, want in [
            ("Gas", "Hauptzähler Gas", "Hauptzähler Gas"),
            ("Fernwärme", "Fernwärme-Hauptzähler", "Fernwärme-Hauptzähler"),
            ("Strom", "STROM Keller", "STROM Keller"),
            ("Strom", "Stromzähler", "Stromzähler"),
            ("PV-Einspeisung", "PV Einspeisung Dach", "PV Einspeisung Dach"),
            ("PV-Einspeisung", "pv-einspeisung", "pv-einspeisung"),
            ("Fernwärme", "Fernwärme Keller", "Fernwärme Keller"),   # ä typed as a + combining diaeresis
            ("Strom", "Hauptzähler", "Strom Hauptzähler"),
            ("Heizöl", "Tank", "Heizöl Tank"),
            ("Strom", "HT/NT", "Strom HT/NT"),
            ("Gas", "", "Gas"),
            ("Heizöl", "Heizöltank Keller", "Heizöltank Keller"),
            ("Gas", "Werkstatt (Gas)", "Werkstatt (Gas)"),
            ("Chaleur", "Compteur de chaleur", "Compteur de chaleur"),
            # only at the start of a word: the label inside another word is not the utility
            ("Eau", "Compteur bureau", "Eau Compteur bureau"),
            ("Eau", "Réseau", "Eau Réseau"),
            ("Wasser", "Warmwasser", "Wasser Warmwasser"),
        ]:
            self.assertEqual(want, logic.device_name({"utility_label": label, "name": name}), (label, name))
        self.assertEqual("Gaszähler", logic.device_name({"utility": "gas", "name": "Gaszähler"}), "key before 3.9.0")
        self.assertEqual("Strom m_strom_main", logic.device_name({"utility_label": "Strom", "meter_id": "m_strom_main"}))

    def test_group_contract_once_per_group(self):
        gc = {"group_id": "g_wp", "name": "Wärmepumpe", "contract": {"balance": -23.6, "projected_end_balance": -10.0}}
        ht = {"key": "strom.m_ht", "utility": "strom", "utility_label": "Strom", "name": "WP HT", "contract": None,
              "group_contract": gc, "consumption_unit": "kWh", "tank": None}
        nt = dict(ht, key="strom.m_nt", name="WP NT")
        summary = {"meters": [STROM, ht, nt, WASSER, {"no": "key"}]}
        groups = logic.group_meters(summary)
        self.assertEqual(1, len(groups), "two members, one group")
        group = groups[0]
        self.assertEqual("strom.group.g_wp", group["key"])
        self.assertEqual(["balance"], logic.meter_sensor_keys(group), "consumption stays with the members")
        self.assertEqual(-23.6, logic.meter_value(group, "balance"))
        self.assertEqual(-10.0, logic.balance_attributes(group)["projected_end_balance"])
        self.assertEqual("Strom Wärmepumpe", logic.device_name(group))
        self.assertEqual(["year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(ht),
                         "members: no balance of their own")
        self.assertEqual(["strom.m_strom_main", "strom.m_ht", "strom.m_nt", "wasser.m_w", "strom.group.g_wp"],
                         [m["key"] for m in logic.all_meters(summary)])
        self.assertEqual([], logic.group_meters({"meters": [dict(ht, group_contract=None)]}))
        self.assertEqual([], logic.group_meters({"meters": [dict(ht, group_contract={"group_id": "g", "contract": None})]}))

    def test_summary_of_3_12_keeps_its_sensors(self):
        """Without the fields of 3.13.0 every meter keeps the sensors of integration 1.0."""
        self.assertEqual(["balance", "year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(STROM))
        feed_in_312 = dict(EINSPEISUNG, contract={"balance": 522.14, "projected_end_balance": 539.9})
        self.assertEqual(["balance", "year_to_date", "forecast_12m", "days_since_reading"],
                         logic.meter_sensor_keys(feed_in_312), "no payout keys, no payout sensors")
        tank_without_data = dict(OELTANK, tank=None)
        self.assertEqual(["year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(tank_without_data),
                         "a tank without stock (tank: null) stays as in 1.0")
        self.assertTrue(set(logic.METER_SENSORS) <= set(logic.ALL_METER_SENSORS))
        self.assertEqual(len(set(logic.ALL_METER_SENSORS)), len(logic.ALL_METER_SENSORS))

    def test_balance_attributes(self):
        self.assertEqual({
            "projected_end_balance": -12.5, "projected_end_balance_total": -30.25,
            "projected_end_range_total": [-80.0, 15.0], "measured_balance": -38.9, "measured_until": "2026-10-27",
        }, logic.balance_attributes(STROM), "only the five attributes, not provider or verdict")
        before_310 = {"contract": {"balance": 12.0, "projected_end_balance": 20.0}}
        attrs = logic.balance_attributes(before_310)
        self.assertEqual(20.0, attrs["projected_end_balance"])
        self.assertIsNone(attrs["projected_end_balance_total"], "Energietracker 3.9: key missing, attribute empty")
        self.assertEqual(set(logic.BALANCE_ATTRIBUTES), set(logic.balance_attributes(WASSER)))
        self.assertTrue(all(v is None for v in logic.balance_attributes(WASSER).values()))


class TankTest(unittest.TestCase):
    """Heating oil and pellets: stock and fill level from ``tank`` (Energietracker 3.13.0)."""

    def test_which_sensors(self):
        self.assertEqual(["year_to_date", "days_since_reading", "tank_stock", "tank_level"], logic.meter_sensor_keys(OELTANK))
        self.assertEqual(["year_to_date", "days_since_reading", "tank_stock", "tank_level"], logic.meter_sensor_keys(PELLETS))
        for meter in (STROM, WASSER, EINSPEISUNG):
            self.assertNotIn("tank_stock", logic.meter_sensor_keys(meter), meter["key"])

    def test_values(self):
        self.assertEqual(2631.8, logic.meter_value(OELTANK, "tank_stock"))
        self.assertEqual(87.7, logic.meter_value(OELTANK, "tank_level"))
        self.assertEqual(4635.4, logic.meter_value(PELLETS, "tank_stock"))
        self.assertEqual(92.7, logic.meter_value(PELLETS, "tank_level"))
        self.assertIsNone(logic.meter_value(dict(OELTANK, tank=None), "tank_stock"))
        self.assertIsNone(logic.meter_value(dict(OELTANK, tank={"stock": 10.0, "percent": None}), "tank_level"))

    def test_unit_as_in_the_app(self):
        self.assertEqual(("volume_storage", "L"), logic.meter_kind(OELTANK, "tank_stock"))
        self.assertEqual(("weight", "kg"), logic.meter_kind(PELLETS, "tank_stock"))
        self.assertEqual((None, "%"), logic.meter_kind(OELTANK, "tank_level"))
        other = dict(PELLETS, tank=dict(PELLETS["tank"], unit="Sack"))
        self.assertEqual((None, "Sack"), logic.meter_kind(other, "tank_stock"), "any other unit without a device class")
        self.assertEqual((None, None), logic.meter_kind(dict(PELLETS, tank=dict(PELLETS["tank"], unit="")), "tank_stock"))

    def test_attributes(self):
        self.assertEqual({"capacity": 3000.0, "estimated_from": "2025-09-17"}, logic.tank_attributes(OELTANK))
        self.assertEqual({"capacity": 5000.0, "estimated_from": None}, logic.tank_attributes(PELLETS))
        self.assertEqual({"capacity": None, "estimated_from": None}, logic.tank_attributes(dict(OELTANK, tank=None)))


class GroupForecastTest(unittest.TestCase):
    """``group_forecast_12m`` of a group with a group contract (Energietracker 3.13.0)."""

    GC = {"group_id": "g_wp", "name": "Wärmepumpe", "contract": {"balance": -23.6}}
    GF = {"group_id": "g_wp", "value": 773.1, "cost": 311.81, "low": 739.7, "high": 806.5}
    HT = {"key": "strom.m_ht", "utility": "strom", "utility_label": "Strom", "name": "WP HT", "contract": None,
          "group_contract": GC, "group_forecast_12m": GF, "consumption_unit": "kWh", "tank": None,
          "forecast_12m": {"value": 448.3, "cost": 122.86}}
    NT = dict(HT, key="strom.m_nt", name="WP NT", forecast_12m={"value": 324.8, "cost": 70.15})

    def group(self, *members):
        groups = logic.group_meters({"meters": list(members)})
        self.assertEqual(1, len(groups))
        return groups[0]

    def test_group_gets_forecast_and_costs(self):
        group = self.group(self.HT, self.NT)
        self.assertEqual(["balance", "forecast_12m", "forecast_12m_cost"], logic.meter_sensor_keys(group))
        self.assertEqual(773.1, logic.meter_value(group, "forecast_12m"), "HT + NT, from the group")
        self.assertEqual(311.81, logic.meter_value(group, "forecast_12m_cost"), "with standing charge")
        self.assertEqual(("energy", "kWh"), logic.meter_kind(group, "forecast_12m"), "unit of the members")
        self.assertEqual(("monetary", None), logic.meter_kind(group, "forecast_12m_cost"))

    def test_members_keep_their_sensors(self):
        self.assertEqual(["year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(self.HT))
        self.assertEqual(448.3, logic.meter_value(self.HT, "forecast_12m"), "the register's own forecast")

    def test_forecast_without_value(self):
        group = self.group(dict(self.HT, group_forecast_12m=None))
        self.assertEqual(["balance", "forecast_12m", "forecast_12m_cost"], logic.meter_sensor_keys(group),
                         "the app sends the key: the sensors exist, unknown until there is a forecast")
        self.assertIsNone(logic.meter_value(group, "forecast_12m"))
        self.assertIsNone(logic.meter_value(group, "forecast_12m_cost"))

    def test_app_before_3_13(self):
        member = {k: v for k, v in self.HT.items() if k != "group_forecast_12m"}
        group = self.group(member)
        self.assertEqual(["balance"], logic.meter_sensor_keys(group))
        self.assertNotIn("forecast_12m", group)


class PayoutTest(unittest.TestCase):
    """Payouts of the feed-in (Energietracker 3.13.0, ``contract.payouts_*``)."""

    def test_which_sensors(self):
        self.assertEqual(["balance", "year_to_date", "forecast_12m", "days_since_reading",
                          "payouts_received", "payouts_open", "payouts_open_at_settle"], logic.meter_sensor_keys(EINSPEISUNG))
        none_yet = dict(EINSPEISUNG, contract=dict(EINSPEISUNG["contract"], payouts_received=0.0,
                                                   payouts_open=522.14, payouts_open_at_settle=539.9))
        self.assertEqual(logic.meter_sensor_keys(EINSPEISUNG), logic.meter_sensor_keys(none_yet),
                         "0 received is a value: the sensors exist before the first payout")
        other = dict(STROM, contract=dict(STROM["contract"], payouts_received=None, payouts_open=None,
                                          payouts_open_at_settle=None))
        self.assertEqual(["balance", "year_to_date", "forecast_12m", "days_since_reading"], logic.meter_sensor_keys(other),
                         "other contracts carry the keys as null")

    def test_values_and_kind(self):
        self.assertEqual(60.0, logic.meter_value(EINSPEISUNG, "payouts_received"))
        self.assertEqual(462.14, logic.meter_value(EINSPEISUNG, "payouts_open"))
        self.assertEqual(479.9, logic.meter_value(EINSPEISUNG, "payouts_open_at_settle"))
        self.assertEqual(522.14, logic.meter_value(EINSPEISUNG, "balance"), "the balance stays the claim")
        planned = dict(EINSPEISUNG, contract=dict(EINSPEISUNG["contract"], payouts_received=0.0, payouts_paid_to_date=420.0))
        self.assertEqual(420.0, logic.meter_value(planned, "payouts_received"),
                         "with an advance plan (app 3.15) the sensor shows what the card shows: advances plus payouts")
        self.assertEqual(logic.meter_sensor_keys(EINSPEISUNG), logic.meter_sensor_keys(planned))
        for key in logic.PAYOUT_SENSORS:
            self.assertEqual(("monetary", None), logic.meter_kind(EINSPEISUNG, key), key)
            self.assertIsNone(logic.meter_value(dict(EINSPEISUNG, contract=None), key), key)

    def test_every_key_has_a_value_and_a_kind(self):
        for key in logic.ALL_METER_SENSORS:
            for meter in (STROM, OELTANK, EINSPEISUNG):
                logic.meter_value(meter, key)
                logic.meter_kind(meter, key)


class TodoTest(unittest.TestCase):
    TODO = {"count": 25, "overdue": 1,
            "next": {"uid": "reminder-r1", "kind": "reminder", "title": "Rauchmelder prüfen", "date": "2026-11-01", "severity": "overdue"},
            "items": [{"uid": f"u{i}", "kind": "reading_due", "title": f"Zähler {i}", "date": "2026-11-03", "severity": "due", "href": "#/"}
                      for i in range(25)]}

    def test_next_and_items(self):
        self.assertEqual("Rauchmelder prüfen", logic.todo_next(self.TODO)["title"])
        self.assertIsNone(logic.todo_next({"count": 0, "next": None, "items": []}))
        items = logic.todo_items(self.TODO)
        self.assertEqual(logic.MAX_ITEMS, len(items), "attributes stay small")
        self.assertEqual({"title", "date", "kind", "severity"}, set(items[0]))

    def test_dates(self):
        self.assertEqual(date(2026, 11, 1), logic.parse_date("2026-11-01"))
        self.assertEqual(date(2026, 11, 1), logic.parse_date("2026-11-01T08:00:00+01:00"))
        for bad in (None, "", "morgen", "2026-13-01", 20261101):
            self.assertIsNone(logic.parse_date(bad), bad)

    def test_upcoming_and_soon(self):
        todo = dict(self.TODO, soon=2, next_upcoming={
            "uid": "reminder-r9", "kind": "reminder", "title": "Heizung Wartung", "date": "2026-11-05",
            "severity": "upcoming", "href": "#/reminders"})
        self.assertEqual("Heizung Wartung", logic.todo_upcoming(todo)["title"])
        attrs = logic.todo_attributes(todo)
        self.assertEqual(["overdue", "soon", "next_upcoming", "items"], list(attrs))
        self.assertEqual(1, attrs["overdue"])
        self.assertEqual(2, attrs["soon"])
        self.assertEqual({"title": "Heizung Wartung", "date": "2026-11-05", "kind": "reminder", "severity": "upcoming"},
                         attrs["next_upcoming"], "without uid and href")
        self.assertEqual(logic.MAX_ITEMS, len(attrs["items"]))

    def test_upcoming_before_310(self):
        attrs = logic.todo_attributes(self.TODO)
        self.assertIsNone(attrs["soon"])
        self.assertIsNone(attrs["next_upcoming"])
        self.assertIsNone(logic.todo_upcoming({"next_upcoming": None}))
        self.assertIsNone(logic.todo_upcoming({"next_upcoming": "x"}))


class VersionTest(unittest.TestCase):
    def test_parse(self):
        for raw, want in [("3.10.0", (3, 10, 0)), (" 3.9.0\n", (3, 9, 0)), ("v3.12.1", (3, 12, 1)),
                          ("3.10.0-dev", (3, 10, 0)), ("10.0.0rc1", (10, 0, 0))]:
            self.assertEqual(want, logic.parse_version(raw), raw)
        for bad in (None, "", "3.10", "drei", "3.x.0", 3100):
            self.assertIsNone(logic.parse_version(bad), bad)

    def test_too_old(self):
        self.assertEqual("3.8.2", logic.app_too_old({"app_version": "3.8.2"}))
        self.assertEqual("2.16.0", logic.app_too_old({"app_version": "2.16.0\n"}))
        for ok in ("3.9.0", "3.10.0", "3.12.0", "4.0.0"):
            self.assertIsNone(logic.app_too_old({"app_version": ok}), ok)
        self.assertIsNone(logic.app_too_old({}), "unreadable counts as new enough")
        self.assertIsNone(logic.app_too_old({"app_version": ""}))
        self.assertEqual("3.9.0", logic.min_app_version())


#: The nine utilities of Energietracker 3.14.0 (keys in src/Config/Utilities.php, ``utility`` in /api/summary).
APP_UTILITIES = ("gas", "strom", "wasser", "fernwaerme", "heizoel", "pellets", "pv_einspeisung", "pv_erzeugung", "waerme")


class IconTest(unittest.TestCase):
    """A symbol per utility for consumption and forecast; without it Home Assistant shows a lightning bolt for every kWh."""

    def test_every_utility_has_its_own_symbol(self):
        icons = {}
        for utility in APP_UTILITIES:
            for key in ("year_to_date", "forecast_12m"):
                icon = logic.meter_icon({"utility": utility}, key)
                self.assertRegex(icon or "", r"^mdi:[a-z0-9]+(-[a-z0-9]+)*$", f"{utility} {key}")
                icons.setdefault(utility, set()).add(icon)
        self.assertTrue(all(len(v) == 1 for v in icons.values()), icons)
        symbols = [next(iter(v)) for v in icons.values()]
        self.assertEqual(len(symbols), len(set(symbols)), "two utilities with the same symbol")
        self.assertEqual("mdi:lightning-bolt", logic.meter_icon({"utility": "strom"}, "year_to_date"))
        for utility in ("gas", "heizoel", "pellets", "fernwaerme"):
            self.assertNotEqual("mdi:lightning-bolt", logic.meter_icon({"utility": utility}, "year_to_date"), utility)

    def test_symbol_from_the_utility_not_from_the_name(self):
        meter = {"utility": "strom", "utility_label": "Gas", "name": "Gas"}
        self.assertEqual(logic.meter_icon({"utility": "strom"}, "year_to_date"), logic.meter_icon(meter, "year_to_date"))
        self.assertIsNone(logic.meter_icon({"utility": "wasserstoff", "utility_label": "Gas"}, "year_to_date"),
                          "an unknown utility keeps the symbol of its device class")
        self.assertIsNone(logic.meter_icon({}, "forecast_12m"))

    def test_other_sensors_keep_their_symbols(self):
        """Money, days and stock keep the symbol of their device class; the fill level has the gauge."""
        for key in ("balance", "days_since_reading", "forecast_12m_cost", "tank_stock") + logic.PAYOUT_SENSORS:
            self.assertIsNone(logic.meter_icon({"utility": "gas"}, key), key)
        self.assertEqual("mdi:gauge", logic.meter_icon({"utility": "heizoel"}, "tank_level"))

    def test_group_gets_the_symbol_of_its_utility(self):
        summary = {"meters": [{"key": "strom.m_ht", "utility": "strom", "utility_label": "Strom", "name": "HT",
                               "group_contract": {"group_id": "g1", "name": "HT/NT", "contract": {"balance": 1.0}},
                               "group_forecast_12m": {"value": 10.0, "cost": 3.0}}]}
        group = logic.group_meters(summary)[0]
        self.assertEqual(logic.meter_icon({"utility": "strom"}, "forecast_12m"), logic.meter_icon(group, "forecast_12m"))


# The device info of Home Assistant in three shapes (only the fields the integration uses).
class DeviceInfo2026_3(TypedDict, total=False):
    """2026.3: a TypedDict; a device names its hub only by the identifier pair."""

    identifiers: set[tuple[str, str]]
    name: str | None
    via_device: tuple[str, str]


class DeviceInfo2026_8(TypedDict, total=False):
    """2026.8 to 2026.10: a TypedDict with ``via_device_id``."""

    identifiers: set[tuple[str, str]]
    name: str | None
    via_device: tuple[str, str]
    via_device_id: str


@dataclass(slots=True, kw_only=True)
class DeviceInfo2026_11:
    """2026.11 and later: a dataclass, here without the dict layer (gone in 2027.12) and without ``via_device`` (2027.8).

    ``**device_info``, ``__optional_keys__`` and ``__required_keys__`` fail on it.
    """

    identifiers: set[tuple[str, str]] | None = None
    name: str | None = None
    via_device_id: str | None = None


#: What the dict layer of the device info of 2026.12 reported (in Home Assistant: a warning in the log).
REPORTS: list[str] = []


class _DeprecatedKeys:
    """Like ``_DeprecatedTypedDictKeys`` of Home Assistant 2026.12: reading the key set reports and works."""

    def __init__(self, name: str, keys: frozenset[str]) -> None:
        self._name = name
        self._keys = keys

    def __get__(self, instance: object, owner: type) -> frozenset[str]:
        REPORTS.append(f"{owner.__name__}.{self._name}")
        return self._keys


class _MappingLayer2026_12:
    """Like ``_DeviceInfoMapping`` of 2026.12: dict-style use still works, but reports (gone in 2027.12)."""

    __slots__ = ()
    __iter__ = None

    def _fields(self) -> tuple[str, ...]:
        return tuple(f for f in ("identifiers", "name", "via_device", "via_device_id") if getattr(self, f) is not None)

    def __getitem__(self, key: str) -> object:
        REPORTS.append(f"[{key!r}]")
        return getattr(self, key)

    def __contains__(self, key: object) -> bool:
        REPORTS.append(f"{key!r} in")
        return key in self._fields()

    def keys(self) -> tuple[str, ...]:
        REPORTS.append("keys()")
        return self._fields()

    def items(self) -> tuple[tuple[str, object], ...]:
        REPORTS.append("items()")
        return tuple((f, getattr(self, f)) for f in self._fields())

    def get(self, key: str, default: object = None) -> object:
        REPORTS.append(f"get({key!r})")
        return getattr(self, key, default)


@dataclass(slots=True, kw_only=True)
class DeviceInfo2026_12(_MappingLayer2026_12):
    """2026.12 (seen in the image 2026.12.0, ``helpers/device_registry.py``): a dataclass with the dict layer.

    ``via_device`` is still a field (deprecated, gone in 2027.8); the dict layer and the key sets of the TypedDict
    report every use as deprecated.
    """

    identifiers: set[tuple[str, str]] | None = None
    name: str | None = None
    via_device: tuple[str, str] | None = None
    via_device_id: str | None = None


DeviceInfo2026_12.__required_keys__ = _DeprecatedKeys("__required_keys__", frozenset())
DeviceInfo2026_12.__optional_keys__ = _DeprecatedKeys("__optional_keys__", frozenset({"identifiers", "name", "via_device_id"}))


class _Device:
    id = "hub-id"


class RegistryBefore2026_11:
    """The device registry up to 2026.10: only ``async_get_or_create`` with the fields as keywords."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, object]] = []

    def async_get_or_create(self, *, config_entry_id: str, **fields: object) -> _Device:
        self.calls.append(("async_get_or_create", config_entry_id, fields))
        return _Device()


class Registry2026_11(RegistryBefore2026_11):
    """From 2026.11 also ``async_get_or_create_from_info``, which takes the device info as it is."""

    def async_get_or_create_from_info(self, *, config_entry_id: str, device_info: object) -> _Device:
        self.calls.append(("async_get_or_create_from_info", config_entry_id, device_info))
        return _Device()


class DeviceTest(unittest.TestCase):
    """Devices from Home Assistant 2026.3 on: the integration looks for features, not for a version."""

    HUB = ("energietracker", "inst")

    def test_field_check_on_every_shape(self):
        self.assertFalse(logic.device_info_has(DeviceInfo2026_3, "via_device_id"))
        self.assertTrue(logic.device_info_has(DeviceInfo2026_8, "via_device_id"))
        self.assertTrue(logic.device_info_has(DeviceInfo2026_11, "via_device_id"))
        for shape in (DeviceInfo2026_3, DeviceInfo2026_8, DeviceInfo2026_11):
            self.assertTrue(logic.device_info_has(shape, "name"), shape.__name__)
            self.assertFalse(logic.device_info_has(shape, "no_such_field"), shape.__name__)

    def test_a_meter_names_its_hub(self):
        """By the registry id where the device info knows it, otherwise by the identifier pair."""
        self.assertEqual({"via_device": self.HUB}, logic.hub_link(DeviceInfo2026_3, "hub-id", self.HUB))
        for shape in (DeviceInfo2026_8, DeviceInfo2026_11):
            self.assertEqual({"via_device_id": "hub-id"}, logic.hub_link(shape, "hub-id", self.HUB), shape.__name__)

    def test_the_device_info_of_a_meter_builds_on_every_shape(self):
        """sensor.py builds the device of a meter as ``DeviceInfo(..., **hub_link(...))``."""
        for shape in (DeviceInfo2026_3, DeviceInfo2026_8, DeviceInfo2026_11):
            info = shape(identifiers={("energietracker", "inst_strom.m")}, name="Strom Hauptzähler",
                         **logic.hub_link(shape, "hub-id", self.HUB))
            self.assertIsNotNone(info, shape.__name__)

    def test_register_up_to_2026_10(self):
        """Without ``async_get_or_create_from_info``: the fields of the TypedDict as keywords, as before."""
        for shape in (DeviceInfo2026_3, DeviceInfo2026_8):
            registry = RegistryBefore2026_11()
            info = shape(identifiers={self.HUB}, name="Energietracker")
            hub = logic.register_device(registry, "entry-1", info)
            self.assertEqual("hub-id", hub.id)
            self.assertEqual([("async_get_or_create", "entry-1", {"identifiers": {self.HUB}, "name": "Energietracker"})],
                             registry.calls, shape.__name__)

    def test_register_from_2026_11(self):
        """With ``async_get_or_create_from_info``: the device info as it is, never unpacked."""
        registry = Registry2026_11()
        info = DeviceInfo2026_11(identifiers={self.HUB}, name="Energietracker")
        hub = logic.register_device(registry, "entry-1", info)
        self.assertEqual("hub-id", hub.id)
        self.assertEqual(1, len(registry.calls))
        method, entry, passed = registry.calls[0]
        self.assertEqual(("async_get_or_create_from_info", "entry-1"), (method, entry))
        self.assertIs(info, passed)

    def test_nothing_deprecated_on_2026_12(self):
        """2026.12 still answers the dict layer, but logs a deprecation for the integration: the helpers never use it.

        A check like ``getattr(DeviceInfo, "__optional_keys__", None)`` passes the shape of 2027.12 (the
        attribute is gone) and still logs on 2026.12; this shape catches it.
        """
        REPORTS.clear()
        self.assertTrue(logic.device_info_has(DeviceInfo2026_12, "via_device_id"))
        self.assertTrue(logic.device_info_has(DeviceInfo2026_12, "name"))
        self.assertFalse(logic.device_info_has(DeviceInfo2026_12, "no_such_field"))
        link = logic.hub_link(DeviceInfo2026_12, "hub-id", self.HUB)
        self.assertEqual({"via_device_id": "hub-id"}, link)
        meter = DeviceInfo2026_12(identifiers={("energietracker", "inst_strom.m")}, name="Strom Hauptzähler", **link)
        self.assertEqual("hub-id", meter.via_device_id)
        self.assertIsNone(meter.via_device)
        registry = Registry2026_11()
        info = DeviceInfo2026_12(identifiers={self.HUB}, name="Energietracker")
        self.assertEqual("hub-id", logic.register_device(registry, "entry-1", info).id)
        self.assertEqual([("async_get_or_create_from_info", "entry-1", info)], registry.calls)
        self.assertEqual([], REPORTS, "deprecated dict-style use of the device info")
        # the shape itself reports, so the empty list above means something
        _ = DeviceInfo2026_12.__optional_keys__
        dict(**info)
        self.assertEqual(["DeviceInfo2026_12.__optional_keys__", "keys()", "['identifiers']", "['name']"], REPORTS)


# ── Prices for the energy dashboard (Energietracker 3.15.0) ────────────────

BERLIN_WINTER = timezone(timedelta(hours=1))


def price_block(**values) -> dict:
    """A ``price`` block as /api/summary sends it: every key, ``None`` where not given."""
    keys = ("working_price", "working_price_m3", "gas_factor", "base_price_day", "drinking_water_price", "wastewater_price")
    nxt = values.pop("next", None)
    out = {k: values.get(k) for k in keys} | {"contract_id": "c_1", "assumed": values.get("assumed", False), "next": None}
    if nxt is not None:
        out["next"] = {k: nxt.get(k) for k in keys} | {"date": nxt["date"], "at": nxt["at"]}
    return out


STROM_PRICE = {"key": "strom.m_s", "utility": "strom", "consumption_unit": "kWh",
               "price": price_block(working_price=0.305, base_price_day=0.4,
                                    next={"date": "2027-01-01", "at": "2027-01-01T00:00:00+01:00",
                                          "working_price": 0.32, "base_price_day": 0.4})}
GAS_PRICE = {"key": "gas.m_g", "utility": "gas", "consumption_unit": "kWh",
             "price": price_block(working_price=0.1, working_price_m3=1.0, gas_factor=10.0, base_price_day=0.5,
                                  next={"date": "2026-12-20", "at": "2026-12-20T00:00:00+01:00", "working_price": 0.1,
                                        "working_price_m3": 1.064, "gas_factor": 10.64, "base_price_day": 0.5})}


class PriceTest(unittest.TestCase):
    def test_sensors_only_for_values_energietracker_sends(self):
        self.assertEqual(["working_price", "base_price_day"], logic.price_sensor_keys(STROM_PRICE))
        self.assertEqual(["working_price", "working_price_m3", "base_price_day"], logic.price_sensor_keys(GAS_PRICE))
        feed = {"utility": "pv_einspeisung", "price": price_block(working_price=0.0811)}
        self.assertEqual(["feed_in_tariff"], logic.price_sensor_keys(feed), "the feed-in tariff under its own name")
        register = {"utility": "strom", "price": price_block(working_price=0.27)}
        self.assertEqual(["working_price"], logic.price_sensor_keys(register), "a register carries no standing charge")
        later = {"utility": "strom", "price": price_block(next={"date": "2027-02-01", "at": "2027-02-01T00:00:00+01:00",
                                                                "working_price": 0.26})}
        self.assertEqual(["working_price"], logic.price_sensor_keys(later), "a contract that starts later")
        self.assertEqual([], logic.price_sensor_keys({"utility": "strom", "price": price_block()}), "no contract")
        self.assertEqual([], logic.price_sensor_keys({"utility": "strom"}), "Energietracker before 3.15.0")
        self.assertEqual([], logic.price_sensor_keys({"utility": "heizoel", "price": None}))
        for key in logic.PRICE_SENSORS:
            self.assertIn(key, logic.PRICE_FIELDS)
            self.assertNotIn(key, logic.ALL_METER_SENSORS, "a name of its own")

    def test_the_value_switches_exactly_at_midnight_of_energietracker(self):
        before = datetime(2026, 12, 31, 23, 59, 59, tzinfo=BERLIN_WINTER)
        midnight = datetime(2027, 1, 1, 0, 0, 0, tzinfo=BERLIN_WINTER)
        self.assertEqual(0.305, logic.price_value(STROM_PRICE, "working_price", before))
        self.assertEqual(0.32, logic.price_value(STROM_PRICE, "working_price", midnight))
        # the same instant in UTC (Home Assistant counts in UTC)
        self.assertEqual(0.32, logic.price_value(STROM_PRICE, "working_price", datetime(2026, 12, 31, 23, 0, tzinfo=timezone.utc)))
        self.assertEqual(0.305, logic.price_value(STROM_PRICE, "working_price", datetime(2026, 12, 31, 22, 59, 59, tzinfo=timezone.utc)))
        self.assertEqual(midnight, logic.price_switch_at(STROM_PRICE, "working_price"))

    def test_the_standing_charge_switches_before_home_assistant_books_it(self):
        month = {"utility": "strom", "consumption_unit": "kWh",
                 "price": price_block(base_price_day=0.4, next={"date": "2026-02-01", "at": "2026-02-01T00:00:00+01:00",
                                                                "base_price_day": 0.442857})}
        midnight = datetime(2026, 2, 1, tzinfo=BERLIN_WINTER)
        self.assertEqual(midnight - timedelta(seconds=10), logic.price_switch_at(month, "base_price_day"))
        self.assertEqual(0.442857, logic.price_value(month, "base_price_day", midnight - timedelta(seconds=5)),
                         "the new amount stands when the day starts")
        self.assertEqual(0.4, logic.price_value(month, "base_price_day", midnight - timedelta(seconds=11)))

    def test_without_next_the_value_of_today_stays(self):
        today = {"utility": "strom", "price": price_block(working_price=0.3)}
        self.assertIsNone(logic.price_switch_at(today, "working_price"))
        self.assertEqual(0.3, logic.price_value(today, "working_price", datetime(2030, 1, 1, tzinfo=timezone.utc)))
        broken = {"utility": "strom", "price": price_block(working_price=0.3) | {"next": {"date": "2027-01-01", "at": "2027-01-01"}}}
        self.assertIsNone(logic.price_switch_at(broken, "working_price"), "an instant without offset is not used")
        self.assertEqual(0.3, logic.price_value(broken, "working_price", datetime(2030, 1, 1, tzinfo=timezone.utc)))
        self.assertIsNone(logic.price_value({"utility": "strom", "price": price_block(working_price=True)}, "working_price",
                                            datetime(2030, 1, 1, tzinfo=timezone.utc)), "no number")

    def test_units_the_energy_dashboard_accepts(self):
        self.assertEqual("EUR/kWh", logic.price_unit(STROM_PRICE, "working_price", "EUR"))
        self.assertEqual("EUR/kWh", logic.price_unit(GAS_PRICE, "working_price", "EUR"), "gas per kWh for a meter in kWh")
        self.assertEqual("EUR/m³", logic.price_unit(GAS_PRICE, "working_price_m3", "EUR"), "gas per m³ for a meter in m³")
        self.assertEqual("CHF/m³", logic.price_unit({"consumption_unit": "m³"}, "working_price", "CHF"), "water")
        self.assertEqual("EUR/day", logic.price_unit(STROM_PRICE, "base_price_day", "EUR"), "fixed costs: currency/period")
        self.assertEqual("EUR/kWh", logic.price_unit({"utility": "pv_einspeisung", "consumption_unit": "kWh"}, "feed_in_tariff", "EUR"))

    def test_attributes_name_the_next_change_until_it_comes(self):
        now = datetime(2026, 12, 15, 12, tzinfo=BERLIN_WINTER)
        attrs = logic.price_attributes(GAS_PRICE, "working_price_m3", now)
        self.assertEqual({"next_change": "2026-12-20", "next_value": 1.064, "assumed": False, "gas_factor": 10.0}, attrs)
        after = logic.price_attributes(GAS_PRICE, "working_price_m3", datetime(2026, 12, 20, 1, tzinfo=BERLIN_WINTER))
        self.assertEqual({"next_change": None, "next_value": None, "assumed": None, "gas_factor": 10.64}, after)
        self.assertEqual({"next_change": "2027-01-01", "next_value": 0.4, "assumed": False},
                         logic.price_attributes(STROM_PRICE, "base_price_day", now))
        water = {"utility": "wasser", "price": price_block(working_price=5.3, drinking_water_price=2.5, wastewater_price=2.8)}
        self.assertEqual({"next_change": None, "next_value": None, "assumed": False, "drinking_water_price": 2.5,
                          "wastewater_price": 2.8}, logic.price_attributes(water, "working_price", now))
        for meter, key in ((GAS_PRICE, "working_price_m3"), (water, "working_price"), (STROM_PRICE, "base_price_day")):
            self.assertLessEqual(set(logic.price_attributes(meter, key, now)), set(logic.PRICE_ATTRIBUTES))

    def test_the_group_device_gets_the_standing_charge(self):
        member = {"key": "strom.m_ht", "utility": "strom", "consumption_unit": "kWh", "price": price_block(working_price=0.27),
                  "group_contract": {"group_id": "g_dt", "name": "Doppeltarif", "contract": {"balance": 1.0},
                                     "price": price_block(base_price_day=0.3)}}
        group = logic.group_meters({"meters": [member]})[0]
        self.assertEqual(["base_price_day"], logic.price_sensor_keys(group))
        self.assertEqual(["working_price"], logic.price_sensor_keys(member))
        old = {**member, "group_contract": {k: v for k, v in member["group_contract"].items() if k != "price"}}
        self.assertNotIn("price", logic.group_meters({"meters": [old]})[0], "Energietracker before 3.15.0")

    def test_currency_check(self):
        self.assertTrue(logic.currency_matches("EUR", "EUR"))
        self.assertTrue(logic.currency_matches("eur ", "EUR"))
        self.assertFalse(logic.currency_matches("CHF", "EUR"))
        self.assertFalse(logic.currency_matches(None, "EUR"))
        self.assertFalse(logic.currency_matches("EUR", None))


if __name__ == "__main__":
    unittest.main()
