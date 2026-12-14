"""How the integration reads the answers of the app (logic.answer_kind, logic.error_code). Standard library only:

    python3 -I -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import unittest

_INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components" / "energietracker"
_SPEC = importlib.util.spec_from_file_location("energietracker_logic", _INTEGRATION / "logic.py")
logic = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(logic)


class ErrorCodeTest(unittest.TestCase):
    def test_code_of_the_envelope(self):
        self.assertEqual("errors.auth.readOnlyKey",
                         logic.error_code({"success": False, "error": "Nur lesen", "code": "errors.auth.readOnlyKey"}))
        for payload in (None, [], "x", {"success": False}, {"code": ""}, {"code": 403}):
            self.assertIsNone(logic.error_code(payload), payload)


class AnswerKindTest(unittest.TestCase):
    def test_reading(self):
        self.assertEqual("ok", logic.answer_kind("GET", 200, None))
        self.assertEqual("invalid_auth", logic.answer_kind("GET", 401, "errors.auth.required"))
        self.assertEqual("invalid_auth", logic.answer_kind("GET", 403, None))
        self.assertEqual("invalid_response", logic.answer_kind("GET", 404, None))
        self.assertEqual("invalid_response", logic.answer_kind("GET", 201, None))
        self.assertEqual("invalid_response", logic.answer_kind("GET", 500, None))
        # an endpoint of a later version: 404 means "not there yet", not a broken app
        self.assertEqual("not_supported", logic.answer_kind("GET", 404, None, optional=True))

    def test_writing(self):
        self.assertEqual("ok", logic.answer_kind("POST", 201, None))
        self.assertEqual("ok", logic.answer_kind("POST", 200, None))
        # a key that may only read: no re-login (that would ask for the key it already has), reading goes on
        self.assertEqual("read_only_key", logic.answer_kind("POST", 403, "errors.auth.readOnlyKey"))
        self.assertEqual("invalid_auth", logic.answer_kind("POST", 403, "errors.auth.adminOnly"))
        self.assertEqual("invalid_auth", logic.answer_kind("POST", 401, None))
        for status in (404, 409, 422):
            self.assertEqual("refused", logic.answer_kind("POST", status, "errors.activity.notManual"), status)
        self.assertEqual("invalid_response", logic.answer_kind("POST", 500, None))

    def test_decision_on_the_code_not_on_the_text(self):
        # the same text in another language changes nothing; only the key counts
        self.assertEqual("invalid_auth", logic.answer_kind("POST", 403, None))


class ClientSourceTest(unittest.TestCase):
    """api.py decides about a status only through logic.answer_kind (tested above)."""

    SOURCE = (_INTEGRATION / "api.py").read_text(encoding="utf-8")

    def test_one_place_for_the_status(self):
        self.assertIn("answer_kind(method, status, code, optional)", self.SOURCE)
        self.assertEqual([], re.findall(r"status (?:==|!=|in|not in) ", self.SOURCE))
        self.assertIn("allow_redirects=False", self.SOURCE)


if __name__ == "__main__":
    unittest.main()
