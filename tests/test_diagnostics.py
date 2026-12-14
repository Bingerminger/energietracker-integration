"""Diagnostics (integration 1.3.0, issue #86): the file shows structure and versions, never the key, the address or the
household's texts, dates and amounts. Standard library only:

    python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import unittest

_INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "energietracker"
_SPEC = importlib.util.spec_from_file_location("energietracker_logic", _INTEGRATION / "logic.py")
logic = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(logic)

TOKEN = "etk_9f3c2a7b1d4e6f8091a2b3c4d5e6f708"
URL = "https://haus7.example.net:8443/energietracker"

# Answers as the app sends them (invented values; every text, date and amount must vanish)
SUMMARY = {
    "summary_version": 1, "instance_id": "et_3f9a1c0b7d2e4a61", "generated_at": "2026-12-14T09:15:02+01:00",
    "app_version": "3.15.0", "currency": "EUR",
    "meters": [{
        "key": "strom.m_strom_main", "utility": "strom", "meter_id": "m_strom_main", "external_id": "stromzaehler_haus",
        "name": "Hauptzähler Keller", "unit": "kWh", "consumption_unit": "kWh", "role": "household", "is_sub_meter": False,
        "last_reading_date": "2026-12-01", "last_counter": 48211.4, "days_since_reading": 13, "reading_due": False,
        "year_to_date": {"value": 2318.7, "estimated": True},
        "contract": {"contract_id": "c_strom_003", "provider": "Musterstadtwerke", "tariff_name": "Strom Basis",
                     "working_price_ct": 29.8, "balance": -41.3, "verdict": "refund", "period_end": "2027-03-31",
                     "projected_end_range_total": [-80.0, 15.0], "projection_missing": None},
        "forecast_12m": {"value": 3120.4, "cost": 1080.55}, "tank": None, "capture": "counter", "utility_label": "Strom",
        "price": {"working_price": 0.298, "base_price_day": 0.4109,
                  "next": {"date": "2027-01-01", "at": "2027-01-01T00:00:00+01:00", "working_price": 0.312}},
    }],
    "agenda": {"due": 2, "overdue": 1, "next": {"kind": "reminder", "date": "2026-12-20", "title": "Wartung Heizung"}},
    "warnings": 0,
}
TODO = {
    "todo_version": 1, "instance_id": "et_3f9a1c0b7d2e4a61", "generated_at": "2026-12-14T09:15:03+01:00",
    "count": 2, "overdue": 1, "soon": 3,
    "items": [{"uid": "cancel_by-c_strom_003", "kind": "cancel_by", "title": "Strom: letzter Tag für die Kündigung (Musterstadtwerke)",
               "date": "2026-12-31", "severity": "urgent", "href": "#/utility/strom/contracts"}],
}

#: Values of the answers that may stay (DIAGNOSTICS_KEEP): units, versions, counts, kinds.
KEPT_IN_SAMPLES = {1, "3.15.0", "EUR", "strom", "kWh", "household", "refund", "counter", "Strom", "reminder", 2, 3, 0,
                   "cancel_by", "urgent"}


def leaves(value, key=None):
    """(key, value) of every text and number in an answer."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from leaves(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from leaves(v, key)
    elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
        yield key, value


def build(**over):
    args = dict(
        entry_data={"url": URL, "token": TOKEN, "verify_ssl": False},
        versions={"home_assistant": "2026.12.1", "integration": "1.3.0", "app": "3.15.0"},
        last_update_success=True, last_exception=None,
        answers={"summary": SUMMARY, "todo": TODO, "calendar": None},
        entities=[logic.entity_view("sensor", "balance", False, "-41.3"),
                  logic.entity_view("sensor", "todo_count", False, "unavailable")],
        issues=["app_too_old", "app_too_old"],
    )
    args.update(over)
    return logic.diagnostics(**args)


class MaskTest(unittest.TestCase):
    def test_kind_instead_of_value(self):
        self.assertEqual(logic.MASK_TEXT, logic.mask("Musterstadtwerke"))
        self.assertEqual(logic.MASK_NUMBER, logic.mask(-41.3))
        self.assertEqual(logic.MASK_NUMBER, logic.mask(7))
        self.assertEqual(logic.MASK_DATE, logic.mask("2027-03-31"))
        self.assertEqual(logic.MASK_DATETIME, logic.mask("2027-01-01T00:00:00+01:00"))
        self.assertEqual("", logic.mask(""))
        # whether a value is there stays visible
        self.assertIsNone(logic.mask(None))
        self.assertIs(True, logic.mask(True))
        self.assertIs(False, logic.mask(False))

    def test_structure_stays(self):
        masked = logic.mask(SUMMARY)
        self.assertEqual(set(SUMMARY), set(masked))
        self.assertEqual(set(SUMMARY["meters"][0]), set(masked["meters"][0]))
        self.assertEqual(len(SUMMARY["meters"]), len(masked["meters"]))
        self.assertEqual([logic.MASK_NUMBER, logic.MASK_NUMBER], masked["meters"][0]["contract"]["projected_end_range_total"])

    def test_allow_list_keeps_versions_counts_units_and_kinds(self):
        masked = logic.mask(SUMMARY)
        self.assertEqual("3.15.0", masked["app_version"])
        self.assertEqual("EUR", masked["currency"])
        self.assertEqual("kWh", masked["meters"][0]["consumption_unit"])
        self.assertEqual("refund", masked["meters"][0]["contract"]["verdict"])
        self.assertEqual(2, masked["agenda"]["due"])
        self.assertEqual("reminder", masked["agenda"]["next"]["kind"])
        # an amount under a kept name of another meaning does not exist: amounts never stay
        for key in logic.DIAGNOSTICS_KEEP:
            self.assertNotIn(key, {"balance", "value", "cost", "working_price", "base_price_day", "last_counter", "title", "name"})

    def test_no_text_date_or_amount_of_the_household_survives(self):
        dump = json.dumps(build(), ensure_ascii=False)
        for answer in (SUMMARY, TODO):
            for key, value in leaves(answer):
                if key in logic.DIAGNOSTICS_KEEP:
                    self.assertIn(value, KEPT_IN_SAMPLES, f"{key}: {value!r} kept, but not in the list of the test")
                    continue
                if isinstance(value, str):
                    self.assertNotIn(value, dump, key)
                else:
                    # numbers: not as a JSON value of their own (a version or count may contain the digits)
                    self.assertIsNone(re.search(rf'":\s*{re.escape(json.dumps(value))}[,}}\]]', dump), f"{key}: {value}")


class EntryTest(unittest.TestCase):
    def test_no_key_and_no_address(self):
        out = build()
        dump = json.dumps(out)
        self.assertNotIn(TOKEN, dump)
        self.assertNotIn(TOKEN[4:12], dump)
        self.assertNotIn("haus7", dump)
        self.assertNotIn("/energietracker", dump)
        self.assertEqual({"url": {"scheme": "https", "host": "domain", "port": 8443, "sub_folder": True},
                          "token": "set", "verify_ssl": False}, out["entry"])

    def test_without_key(self):
        self.assertEqual("empty", logic.entry_view({"url": "http://nas.local:8080", "token": ""})["token"])
        self.assertEqual("empty", logic.entry_view({"url": "http://nas.local:8080", "token": "   "})["token"])
        self.assertEqual("empty", logic.entry_view({"url": "http://nas.local:8080"})["token"])

    def test_kind_of_host(self):
        cases = {
            "http://192.168.178.20:8080": "ip_private", "http://10.0.0.5": "ip_private", "http://127.0.0.1:8080": "ip_private",
            "http://[fd00::12]:8080": "ip_private", "http://8.8.8.8": "ip_public",
            "http://nas.local:8080": "local_name", "http://1a2b3c4d-energietracker": "local_name",
            "http://nas.fritz.box": "local_name", "http://server.home.arpa": "local_name",
            "https://energie.example.org": "domain", "": "none",
        }
        for url, kind in cases.items():
            self.assertEqual(kind, logic.url_view(url)["host"], url)

    def test_odd_addresses_do_not_fail(self):
        self.assertIsNone(logic.url_view("http://nas.local:99999")["port"])
        self.assertEqual("none", logic.url_view(None)["host"])
        self.assertFalse(logic.url_view("http://nas.local:8080/")["sub_folder"])


class StateTest(unittest.TestCase):
    def test_last_error_without_its_message(self):
        class UpdateFailed(Exception):
            translation_key = "cannot_connect"

        out = build(last_update_success=False, last_exception=UpdateFailed("Cannot connect to host haus7.example.net:8443"))
        self.assertEqual({"type": "UpdateFailed", "translation_key": "cannot_connect"}, out["last_error"])
        self.assertNotIn("haus7", json.dumps(out))
        self.assertFalse(out["last_update_success"])
        self.assertIsNone(build()["last_error"])

    def test_entities_say_only_whether_they_have_a_value(self):
        out = build()
        self.assertEqual([
            {"platform": "sensor", "translation_key": "balance", "disabled": False, "state": "<value>"},
            {"platform": "sensor", "translation_key": "todo_count", "disabled": False, "state": "unavailable"},
        ], out["entities"])
        self.assertNotIn("-41.3", json.dumps(out))

    def test_issues_once_and_sorted(self):
        self.assertEqual(["app_too_old"], build()["issues"])
        self.assertEqual(["app_too_old", "currency_mismatch"], build(issues=["currency_mismatch", "app_too_old"])["issues"])

    def test_without_data_after_a_failed_first_fetch(self):
        out = build(answers={"summary": None, "todo": None, "calendar": None})
        self.assertEqual({"summary": None, "todo": None, "calendar": None}, out["answers"])


class DiagnosticsSourceTest(unittest.TestCase):
    """diagnostics.py hands every value to logic.diagnostics; it puts nothing of its own into the file."""

    SOURCE = (_INTEGRATION / "diagnostics.py").read_text(encoding="utf-8")

    def test_no_address_in_repair_issues(self):
        """Home Assistant adds every repair issue of the domain, with its placeholders, to the diagnostics (core
        components/diagnostics, 2026.3): no issue carries the address."""
        for name in ("coordinator.py", "todo.py"):
            source = (_INTEGRATION / name).read_text(encoding="utf-8")
            self.assertNotIn('"url":', source, name)
            self.assertNotIn("CONF_URL", source, name)
        for path in (_INTEGRATION / "translations").glob("*.json"):
            issues = json.loads(path.read_text(encoding="utf-8"))["issues"]
            self.assertNotIn("{url}", json.dumps(issues, ensure_ascii=False), path.name)

    def test_one_way_out(self):
        self.assertIn("async_get_config_entry_diagnostics", self.SOURCE)
        returns = re.findall(r"^\s*return (\w+)\(", self.SOURCE, re.M)
        self.assertEqual(["diagnostics"], returns)
        self.assertEqual(1, self.SOURCE.count("entry.data"))
        self.assertIn("entry_data=dict(entry.data)", self.SOURCE)


if __name__ == "__main__":
    unittest.main()
