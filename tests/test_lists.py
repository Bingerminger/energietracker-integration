"""Calendars and to-do lists (integration 1.3.0, Energietracker 3.15.0, issue #83). Standard library only:

    python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

from datetime import date, datetime
import importlib.util
import json
from pathlib import Path
import re
import unittest

_INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "energietracker"
_SPEC = importlib.util.spec_from_file_location("energietracker_logic", _INTEGRATION / "logic.py")
logic = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(logic)

# GET /api/calendar as the app sends it (invented values)
CALENDAR = {
    "calendar_version": 1, "instance_id": "et_0123456789abcdef", "days": 365,
    "name": "Energietracker: Fristen und Termine",
    "events": [
        {"uid": "term_end-c1@et_0123456789abcdef", "kind": "term_end", "date": "2027-03-31", "end": "2027-04-01",
         "title": "Strom: Vertragsende (Musterstadtwerke)", "done": False, "description": None, "href": "#/"},
        {"uid": "reminder-r1@et_0123456789abcdef", "kind": "reminder", "date": "2026-12-01", "end": "2026-12-02",
         "title": "Rauchmelder prüfen", "done": True, "description": "Zuständig: Alex", "href": "#/todo/dates"},
        {"uid": "broken", "kind": "reminder", "date": "kein Datum", "title": "kaputt"},
    ],
    "payments_name": "Energietracker: Abschläge",
    "payments": [
        {"uid": "advance_payment-c1-2027-01-01@et_0123456789abcdef", "kind": "advance_payment", "date": "2027-01-01",
         "end": "2027-01-02", "title": "Strom: Abschlag 85,00 € (Musterstadtwerke)", "done": False,
         "description": "Tag angenommen: der 1. im Monat aus den Einstellungen (Fälligkeitstag).", "amount": 85.0, "assumed": True},
    ],
}

# GET /api/todo items of Energietracker 3.15.0
TODO = {"todo_version": 1, "items": [
    {"uid": "reminder-r2", "kind": "reminder", "title": "Wartung", "date": "2026-12-10", "severity": "overdue", "href": "#/",
     "occurrence": "reminder-r2@2026-12-10", "can_mark_done": True, "done_means": "done", "done_hint": "Abhaken heißt: erledigt."},
    {"uid": "reading-gas-m1", "kind": "reading_due", "title": "Gas: Zählerstand ablesen", "date": "2026-12-14", "severity": "due",
     "href": "#/", "occurrence": "reading-gas-m1@2026-11-01", "can_mark_done": False, "done_means": None,
     "done_hint": "Erledigt sich in der App, sobald die Daten passen."},
    {"uid": "price_change_reading-c1-2027-01-01", "kind": "price_change_reading", "title": "Gas: Stand am 01.01.2027 ablesen",
     "date": "2027-01-01", "severity": "due", "href": "#/", "occurrence": "price_change_reading-c1-2027-01-01@2027-01-01",
     "can_mark_done": True, "done_means": "not_read", "done_hint": "Abhaken heißt: Du liest am Preiswechsel nicht ab."},
    # Energietracker before 3.15.0: no occurrence, not listed
    {"uid": "reminder-old", "kind": "reminder", "title": "alt", "date": "2026-12-01", "severity": "due", "href": "#/"},
]}


class CalendarTest(unittest.TestCase):
    def test_entries_of_each_calendar(self):
        deadlines = logic.calendar_events(CALENDAR, "deadlines")
        self.assertEqual(["reminder-r1@et_0123456789abcdef", "term_end-c1@et_0123456789abcdef"], [e["uid"] for e in deadlines],
                         "by start, without the entry without a date")
        done = deadlines[0]
        self.assertEqual((date(2026, 12, 1), date(2026, 12, 2)), (done["start"], done["end"]))
        self.assertEqual("✓ Rauchmelder prüfen", done["summary"], "done with the mark of the calendar subscription")
        self.assertEqual("Zuständig: Alex", done["description"])
        payments = logic.calendar_events(CALENDAR, "payments")
        self.assertEqual(["Strom: Abschlag 85,00 € (Musterstadtwerke)"], [e["summary"] for e in payments])
        self.assertEqual({"deadlines": "events", "payments": "payments"}, logic.CALENDARS)

    def test_without_a_calendar(self):
        for value in (None, {}, {"events": None}, []):
            self.assertEqual([], logic.calendar_events(value, "deadlines"), value)

    def test_end_before_start_is_one_day(self):
        e = logic.calendar_events({"events": [{"uid": "x", "date": "2027-01-05", "end": "2027-01-05", "title": "t"}]}, "deadlines")[0]
        self.assertEqual(date(2027, 1, 6), e["end"])

    def test_view_and_state(self):
        events = logic.calendar_events(CALENDAR, "deadlines")
        self.assertEqual([], logic.events_between(events, date(2026, 12, 2), date(2027, 3, 31)), "end exclusive, start before the entry")
        self.assertEqual(1, len(logic.events_between(events, date(2026, 12, 1), date(2026, 12, 2))))
        self.assertEqual(2, len(logic.events_between(events, date(2026, 1, 1), date(2028, 1, 1))))
        # the state: today's entry, then the next one
        self.assertEqual("reminder-r1@et_0123456789abcdef", logic.current_event(events, date(2026, 12, 1))["uid"])
        self.assertEqual("term_end-c1@et_0123456789abcdef", logic.current_event(events, date(2026, 12, 2))["uid"])
        self.assertIsNone(logic.current_event(events, date(2027, 4, 1)))

    def test_days_asked_for(self):
        self.assertEqual((date(2027, 1, 1), date(2027, 2, 1)), logic.asked_days(datetime(2027, 1, 1), datetime(2027, 2, 1)))
        self.assertEqual((date(2027, 1, 1), date(2027, 2, 2)), logic.asked_days(datetime(2027, 1, 1, 6), datetime(2027, 2, 1, 0, 0, 1)))


class TodoListTest(unittest.TestCase):
    def test_two_lists(self):
        todo = logic.todo_list_items(TODO, "todo_list")
        notices = logic.todo_list_items(TODO, "notices")
        self.assertEqual(["reminder-r2@2026-12-10", "price_change_reading-c1-2027-01-01@2027-01-01"], [i["uid"] for i in todo])
        self.assertEqual(["reading-gas-m1@2026-11-01"], [i["uid"] for i in notices])
        first = todo[0]
        self.assertEqual({"uid": "reminder-r2@2026-12-10", "event_uid": "reminder-r2", "summary": "Wartung", "due": date(2026, 12, 10),
                          "description": "Abhaken heißt: erledigt."}, first)
        self.assertEqual("Abhaken heißt: Du liest am Preiswechsel nicht ab.", todo[1]["description"], "what ticking off means")
        self.assertEqual({"todo_list": True, "notices": False}, logic.TODO_LISTS)

    def test_an_older_app_lists_nothing(self):
        old = {"items": [i for i in TODO["items"] if "occurrence" not in i]}
        self.assertEqual([], logic.todo_list_items(old, "todo_list"))
        self.assertEqual([], logic.todo_list_items(None, "notices"))

    def test_find_only_what_can_be_ticked_off(self):
        self.assertEqual("reminder-r2", logic.find_todo_item(TODO, "reminder-r2@2026-12-10")["event_uid"])
        self.assertIsNone(logic.find_todo_item(TODO, "reading-gas-m1@2026-11-01"), "a notice is never ticked off")
        self.assertIsNone(logic.find_todo_item(TODO, "reminder-r2@2025-12-10"), "another occurrence")

    def test_only_ticking_off_passes(self):
        cur = logic.find_todo_item(TODO, "reminder-r2@2026-12-10")
        same = (cur["summary"], cur["due"], cur["description"])
        self.assertIsNone(logic.tick_refusal(cur, *same, True), "the card sends the item as it is, status completed")
        self.assertEqual("todo_gone", logic.tick_refusal(None, *same, True))
        self.assertEqual("todo_read_only", logic.tick_refusal(cur, "anders", cur["due"], cur["description"], False), "rename")
        self.assertEqual("todo_read_only", logic.tick_refusal(cur, cur["summary"], date(2030, 1, 1), cur["description"], False), "new date")
        self.assertEqual("todo_read_only", logic.tick_refusal(cur, cur["summary"], cur["due"], "Notiz", True), "new description")
        self.assertEqual("todo_undo_in_app", logic.tick_refusal(cur, *same, False), "un-ticking")

    def test_reasons_of_the_app(self):
        self.assertEqual("todo_not_tickable", logic.refused_key("errors.activity.notManual"))
        self.assertEqual("todo_gone", logic.refused_key("errors.activity.eventNotFound"))
        self.assertEqual("todo_changed", logic.refused_key("errors.activity.occurrenceChanged"))
        self.assertEqual("todo_refused", logic.refused_key(None))
        self.assertEqual("todo_refused", logic.refused_key("errors.common.valueInvalid"))
        self.assertEqual("3.15.0", logic.features_app_version())


class ListSourceTest(unittest.TestCase):
    """calendar.py and todo.py: translation keys, unique ids, nothing written but the tick-off."""

    EN = json.loads((_INTEGRATION / "translations" / "en.json").read_text(encoding="utf-8"))

    def source(self, name: str) -> str:
        return (_INTEGRATION / name).read_text(encoding="utf-8")

    def test_platforms_and_names(self):
        init = self.source("__init__.py")
        self.assertIn("PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.CALENDAR, Platform.TODO]", init)
        for key in logic.CALENDARS:
            self.assertTrue(self.EN["entity"]["calendar"][key]["name"], key)
        for key in logic.TODO_LISTS:
            self.assertTrue(self.EN["entity"]["todo"][key]["name"], key)
        self.assertIn('self._attr_unique_id = f"{instance}_calendar_{key}"', self.source("calendar.py"))
        self.assertIn('self._attr_unique_id = f"{instance}_{key}"', self.source("todo.py"))
        for name in ("calendar.py", "todo.py"):
            self.assertNotIn("entity_id", self.source(name), name)

    def test_every_error_and_issue_has_a_text(self):
        keys = set(re.findall(r'translation_key="(\w+)"', self.source("todo.py") + self.source("coordinator.py")))
        keys |= set(logic.REFUSED.values()) | {"todo_refused"}
        for key in keys:
            self.assertTrue(key in self.EN["exceptions"] or key in self.EN["issues"], key)
        for issue in ("features_too_old", "read_only_key"):
            self.assertIn("description", self.EN["issues"][issue])

    def test_only_the_list_to_do_can_be_ticked_off(self):
        todo = self.source("todo.py")
        # the card sends description and due date along when ticking (frontend 2026.3 and 2026.12): both field features
        # on "To do", none on "Notices"
        self.assertIn("TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM | "
                      "TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM\n            if TODO_LISTS[key] else TodoListEntityFeature(0)", todo)
        for feature in ("CREATE_TODO_ITEM", "DELETE_TODO_ITEM", "MOVE_TODO_ITEM", "SET_DUE_DATETIME"):
            self.assertNotIn(feature, todo, feature)
        # a change of due date or description is refused, only the status may change (logic.tick_refusal, tested below)
        self.assertIn("tick_refusal(current, item.summary, item.due, item.description, item.status == TodoItemStatus.COMPLETED)", todo)
        self.assertIn("todo_done(current[\"event_uid\"], current[\"uid\"])", todo)

    def test_readme_names_them_in_both_halves(self):
        """The README names calendars and lists in the words of the translations, the English half in English."""
        readme = (_INTEGRATION.parents[1] / "README.md").read_text(encoding="utf-8")
        en_half, de_half = readme.split("\n## Deutsch\n", 1)
        de = json.loads((_INTEGRATION / "translations" / "de.json").read_text(encoding="utf-8"))
        for half, lang in ((en_half, self.EN), (de_half, de)):
            for platform, keys in (("calendar", logic.CALENDARS), ("todo", logic.TODO_LISTS)):
                for key in keys:
                    self.assertIn(f"**{lang['entity'][platform][key]['name']}**", half, f"{platform}.{key}")
            self.assertIn("`<text>`", half)
            self.assertIn("POST /api/todo/done", half)

    def test_reconfigure_has_its_texts(self):
        step = self.EN["config"]["step"]["reconfigure"]
        self.assertEqual({"token", "verify_ssl"}, set(step["data"]))
        for reason in ("reconfigure_successful", "wrong_installation"):
            self.assertIn(reason, self.EN["config"]["abort"])
        self.assertIn('self._abort_if_unique_id_mismatch(reason="wrong_installation")', self.source("config_flow.py"))


if __name__ == "__main__":
    unittest.main()
