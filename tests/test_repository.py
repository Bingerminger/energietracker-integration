"""What HACS and Home Assistant expect from the repository, checked without Home Assistant.

Standard library only:

    python3 -I -m unittest discover -s tests

* every translation has the keys and placeholders of ``en.json``,
* every translation key the code uses exists,
* manifest.json and hacs.json carry what HACS needs,
* the brand images have the size and the alpha channel Home Assistant wants.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import string
import struct
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "energietracker"
TRANSLATIONS = INTEGRATION / "translations"
LANGUAGES = ("de", "en", "es", "fr", "it", "nl", "pt")

#: Where Energietracker 3.12 shows the address of its app in Home Assistant and
#: the API keys, in the words of its own catalogues (``nav.connections``,
#: ``connections.keys.title``, ``settings.security.keysTitle``).
MENU_3_12 = {
    "de": ("Verbindungen → Home Assistant", "Verbindungen → Schlüssel → API-Schlüssel für Skripte"),
    "en": ("Connections → Home Assistant", "Connections → Keys → API keys for scripts"),
    "es": ("Conexiones → Home Assistant", "Conexiones → Claves → Claves de API para scripts"),
    "fr": ("Connexions → Home Assistant", "Connexions → Clés → Clés d’API pour les scripts"),
    "it": ("Connessioni → Home Assistant", "Connessioni → Chiavi → Chiavi API per script"),
    "nl": ("Verbindingen → Home Assistant", "Verbindingen → Sleutels → API-sleutels voor scripts"),
    "pt": ("Ligações → Home Assistant", "Ligações → Chaves → Chaves de API para scripts"),
}

#: Categories of the Marketplace the integration may use, as listed on
#: https://contributors.home-assistant.io/core/integrations/categories/ and in
#: INTEGRATION_CATEGORIES of the HACS action (both seen 2026-11-23). Add a
#: category here, with its source, before it goes into manifest.json.
KNOWN_CATEGORIES = {
    "energy", "energy.backup_power", "energy.energy_prices", "energy.ev_charging", "energy.meters_monitoring",
    "energy.solar_batteries", "water", "water.meters_leak_detection", "finance",
}

_SPEC = importlib.util.spec_from_file_location("energietracker_logic", INTEGRATION / "logic.py")
logic = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(logic)


def load(name: str) -> dict:
    return json.loads((TRANSLATIONS / f"{name}.json").read_text(encoding="utf-8"))


def flatten(obj: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for key, value in obj.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, path))
        else:
            out[path] = value
    return out


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def source(name: str) -> str:
    return (INTEGRATION / name).read_text(encoding="utf-8")


class TranslationTest(unittest.TestCase):
    EN = flatten(load("en"))

    def test_all_languages_present(self):
        self.assertEqual(set(LANGUAGES), {p.stem for p in TRANSLATIONS.glob("*.json")})

    def test_same_keys_and_placeholders_as_english(self):
        for lang in LANGUAGES:
            other = flatten(load(lang))
            self.assertEqual(set(self.EN), set(other), lang)
            for key, text in self.EN.items():
                self.assertTrue(other[key].strip(), f"{lang}: {key} empty")
                self.assertEqual(placeholders(text), placeholders(other[key]), f"{lang}: {key}")
                # hassfest: "the string should not contain URLs, please use description placeholders"
                self.assertNotRegex(other[key], r"https?://[\w\[]", f"{lang}: {key}")

    def test_keys_used_in_the_code_exist(self):
        # MeterSensor and PriceSensor take their key from the logic, so every key of ALL_METER_SENSORS and PRICE_SENSORS counts
        sensor_keys = (set(re.findall(r'_attr_translation_key = "(\w+)"', source("sensor.py"))) | set(logic.ALL_METER_SENSORS)
                       | set(logic.PRICE_SENSORS))
        for key in sensor_keys:
            self.assertIn(f"entity.sensor.{key}.name", self.EN, key)
        for key in set(re.findall(r'errors\[[^\]]+\] = "(\w+)"', source("config_flow.py"))):
            self.assertIn(f"config.error.{key}", self.EN, key)
        coordinator = source("coordinator.py")
        for key in set(re.findall(r'translation_key="(\w+)"', coordinator)):
            self.assertTrue(f"exceptions.{key}.message" in self.EN or f"issues.{key}.title" in self.EN, key)
        self.assertIn("issues.app_too_old.description", self.EN)
        for reason in ("already_configured", "reauth_successful"):
            self.assertIn(f"config.abort.{reason}", self.EN)

    def test_setup_names_the_menu_of_energietracker_3_12(self):
        """Since Energietracker 3.12 the address of the app and the API keys sit under "Connections"."""
        for lang, paths in MENU_3_12.items():
            text = load(lang)["config"]["step"]["user"]["description"]
            for path in paths:
                self.assertIn(path, text, lang)
            # up to 3.11 both sat under the settings; that path stays only as a hint for older versions
            self.assertIn("3.11", text, lang)

    def test_attribute_names_match_the_logic(self):
        sensors = load("en")["entity"]["sensor"]
        self.assertEqual(set(logic.BALANCE_ATTRIBUTES), set(sensors["balance"]["state_attributes"]))
        self.assertEqual(set(logic.todo_attributes({})), set(sensors["todo_count"]["state_attributes"]))
        self.assertEqual(set(logic.TANK_ATTRIBUTES), set(sensors["tank_stock"]["state_attributes"]))
        self.assertEqual(set(logic.TANK_ATTRIBUTES), set(logic.tank_attributes({})))
        # Energietracker 3.15.0: the attributes of each price sensor, as logic.price_attributes gives them
        from datetime import datetime, timezone
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        for utility in ("strom", "gas", "wasser", "pv_einspeisung"):
            meter = {"utility": utility, "consumption_unit": "kWh", "price": {}}
            for key in logic.PRICE_SENSORS:
                if key == "working_price_m3" and utility != "gas" or key == "feed_in_tariff" and utility != "pv_einspeisung":
                    continue
                self.assertLessEqual(set(logic.price_attributes(meter, key, now)), set(sensors[key]["state_attributes"]),
                                     f"{utility} {key}")
        for key in logic.PRICE_SENSORS:
            self.assertLessEqual(set(sensors[key]["state_attributes"]), set(logic.PRICE_ATTRIBUTES), key)

    def test_no_sensor_name_twice_on_a_device(self):
        """Names of the sensors of one meter or group differ in every language, the prices included."""
        for lang in LANGUAGES:
            sensors = load(lang)["entity"]["sensor"]
            names = [sensors[key]["name"] for key in logic.ALL_METER_SENSORS + logic.PRICE_SENSORS]
            self.assertEqual(len(names), len(set(names)), lang)


class SensorMappingTest(unittest.TestCase):
    """Every device class and unit the logic returns has its Home Assistant constant in sensor.py."""

    def mapping(self, name: str) -> set[str]:
        block = re.search(rf"^{name} = \{{(.*?)^\}}|^{name} = \{{(.*?)\}}$", source("sensor.py"), re.S | re.M)
        self.assertIsNotNone(block, name)
        return set(re.findall(r'"([^"]+)":', block.group(1) or block.group(2)))

    def test_device_classes_and_units(self):
        meters = [
            {"utility": "strom", "consumption_unit": "kWh", "tank": None},
            {"utility": "wasser", "consumption_unit": "m³", "tank": None},
            {"utility": "heizoel", "consumption_unit": "kWh", "tank": {"unit": "L"}},
            {"utility": "pellets", "consumption_unit": "kWh", "tank": {"unit": "kg"}},
        ]
        classes, units = set(), set()
        for meter in meters:
            for key in logic.ALL_METER_SENSORS:
                device_class, unit = logic.meter_kind(meter, key)
                if device_class:
                    classes.add(device_class)
                if unit:
                    units.add(unit)
        self.assertEqual({"energy", "water", "monetary", "duration", "volume_storage", "weight"}, classes)
        self.assertTrue(classes <= self.mapping("DEVICE_CLASSES"), classes - self.mapping("DEVICE_CLASSES"))
        self.assertTrue(units <= self.mapping("UNITS"), units - self.mapping("UNITS"))


class DeviceSourceTest(unittest.TestCase):
    """sensor.py registers devices only through the helpers of logic.py (tested in test_logic.DeviceTest).

    Using a device info like a dict (``**device_info``, ``__optional_keys__``, ``__required_keys__``) is deprecated
    in Home Assistant 2026.12 and stops working in 2027.12.
    """

    def test_no_dict_style_use_of_device_infos(self):
        for name in ("sensor.py", "logic.py", "__init__.py", "coordinator.py", "config_flow.py"):
            text = source(name)
            for old in ("__optional_keys__", "__required_keys__", "**installation_device", "**self._installation"):
                self.assertNotIn(old, text, f"{name}: {old}")
        sensor = source("sensor.py")
        self.assertNotIn(".async_get_or_create(", sensor, "register the hub with logic.register_device")
        self.assertIn("hub = register_device(dr.async_get(hass), entry.entry_id, installation_device(", sensor)
        self.assertIn("via = hub_link(DeviceInfo, hub.id, (DOMAIN, instance))", sensor)


class ExistingInstallationTest(unittest.TestCase):
    """Installations of 1.1.0 keep their entity ids when the device name changes (1.2.0: no utility twice).

    Home Assistant keeps the entity id it once gave in its entity registry and finds the entity again by its unique
    id; the device by its identifiers. Neither may depend on the name, and the integration never sets an entity id.
    The farm checks the same with an installation of 1.1.0 updated to this version.
    """

    def test_unique_id_and_identifiers_without_the_name(self):
        sensor = source("sensor.py")
        self.assertIn('self._attr_unique_id = f"{instance}_{self._meter_key}_{key}"', sensor)
        self.assertIn('identifiers={(DOMAIN, f"{instance}_{self._meter_key}")}', sensor)
        self.assertIn('self._meter_key = str(meter["key"])', sensor)
        for name in ("sensor.py", "__init__.py", "coordinator.py"):
            self.assertNotIn("entity_id", source(name), name)
        for key in ("todo_count", "todo_next", "todo_next_date", "todo_upcoming", "todo_upcoming_date"):
            self.assertIn(f'self._attr_unique_id = f"{{instance}}_{key}"', sensor, key)


class IconSourceTest(unittest.TestCase):
    """sensor.py takes the symbol of a meter sensor from logic.meter_icon (tested in test_logic.IconTest)."""

    def test_meter_sensor_uses_the_logic(self):
        sensor = source("sensor.py")
        self.assertIn("meter_icon(meter, key)", sensor)
        self.assertNotIn("ICONS = {", sensor, "the symbols live in logic.py")


def slug(text: str) -> str:
    """``Consumption this year`` → ``consumption_this_year``, as the entity id takes a sensor name."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


class DashboardTest(unittest.TestCase):
    """examples/dashboard.yaml: built-in cards only, placeholders in CAPITALS, one section per utility.

    Checked without a YAML parser (standard library only); the farm loads the file into Home Assistant.
    """

    PATH = ROOT / "examples" / "dashboard.yaml"
    #: The words of the menus as Home Assistant 2026.12 shows them (seen in the farm), in the language of the file.
    HEAD_WORDS = ("placeholder", "CAPITALS", "Devices & services", "Entity ID", "New dashboard from scratch",
                  "Edit dashboard", "Open dashboard menu", "Raw configuration editor", "Delete the sections")
    LANGUAGE = "en"
    #: Placeholder prefix of a section → key of the utility in Energietracker.
    SECTIONS = {
        "ELECTRICITY": "strom", "GAS": "gas", "WATER": "wasser", "DISTRICT_HEATING": "fernwaerme",
        "HEATING_OIL": "heizoel", "PELLETS": "pellets", "PV_FEED_IN": "pv_einspeisung",
        "PV_GENERATION": "pv_erzeugung", "HEAT": "waerme",
    }
    #: Card types that come with Home Assistant (2026.3 and later).
    BUILT_IN = {"sections", "grid", "heading", "tile", "gauge", "history-graph", "statistics-graph", "markdown"}

    def text(self) -> str:
        self.assertTrue(self.PATH.is_file(), f"examples/{self.PATH.name} missing")
        return self.PATH.read_text(encoding="utf-8")

    def body(self) -> str:
        return "\n".join(line for line in self.text().splitlines() if not line.lstrip().startswith("#"))

    def sections(self) -> dict[str, str]:
        """Text of each utility section, by its placeholder prefix."""
        out = {}
        for block in self.body().split("\n      - type: grid\n")[1:]:
            prefixes = {p for p in self.SECTIONS if re.search(rf"sensor\.{p}_[A-Z]", block)}
            prefixes = {p for p in prefixes if not any(q != p and q.startswith(p + "_") and q in prefixes for q in prefixes)}
            if prefixes:
                self.assertEqual(1, len(prefixes), prefixes)
                out[prefixes.pop()] = block
        return out

    def test_built_in_cards_only(self):
        types = set(re.findall(r"^\s*(?:- )?type: (\S+)$", self.body(), re.M))
        self.assertTrue(types, "no cards")
        self.assertLessEqual(types, self.BUILT_IN, types - self.BUILT_IN)
        self.assertNotIn("custom:", self.text())

    def test_placeholders_only_and_explained(self):
        entities = set(re.findall(r"sensor\.[A-Za-z0-9_]+", self.body()))
        self.assertTrue(entities)
        for entity in entities:
            self.assertRegex(entity, r"^sensor\.[A-Z][A-Z0-9_]*$", "a real entity id in a card instead of a placeholder")
        head = self.head()
        for words in self.HEAD_WORDS:
            self.assertIn(words, head)
        if self.LANGUAGE == "en":
            self.assertIsNone(re.search(r"[äöüß]", head), "the instructions are in English")
        self.assertIsNone(re.search(r"[☀-➿\U0001f300-\U0001faff]", head), "words instead of symbols")

    def head(self) -> str:
        """The instructions in the comment block above ``title:``, as one line."""
        return " ".join(line.lstrip("# ") for line in self.text().split("\ntitle:", 1)[0].splitlines())

    def test_placeholders_name_real_sensors(self):
        """Each placeholder ends in the English name of a sensor of the integration (en.json)."""
        names = {slug(v["name"]).upper(): k for k, v in load("en")["entity"]["sensor"].items()}
        for entity in set(re.findall(r"sensor\.([A-Z][A-Z0-9_]*)", self.text())):
            prefix = next((p for p in sorted(list(self.SECTIONS) + ["ENERGIETRACKER"], key=len, reverse=True)
                           if entity.startswith(p + "_")), None)
            self.assertIsNotNone(prefix, entity)
            self.assertIn(entity[len(prefix) + 1:], names, entity)

    def test_one_section_per_utility_with_its_sensors(self):
        sections = self.sections()
        self.assertEqual(set(self.SECTIONS), set(sections))
        for prefix, block in sections.items():
            utility = self.SECTIONS[prefix]
            icon = re.search(r"type: heading\n\s+heading: .+\n\s+icon: (\S+)", block)
            self.assertIsNotNone(icon, prefix)
            self.assertEqual(logic.UTILITY_ICONS[utility], icon.group(1), f"{prefix}: symbol as on the sensors")
            # A typical meter: with a contract where the utility has contracts (not PV generation, heat, and here
            # not for deliveries), a tank for heating oil and pellets; its sensors as the integration makes them
            deliveries = utility in ("heizoel", "pellets")
            meter = {"utility": utility, "contract": None if deliveries or utility in ("pv_erzeugung", "waerme") else {},
                     "tank": {} if deliveries else None}
            sensors = load("en")["entity"]["sensor"]
            want = {slug(sensors[key]["name"]) for key in logic.meter_sensor_keys(meter)}
            have = {e[len(prefix) + 1:].lower() for e in re.findall(rf"sensor\.({prefix}_[A-Z0-9_]+)", block)}
            self.assertLessEqual(want, have, f"{prefix}: {want - have}")
            self.assertTrue({"consumption_this_year", "days_since_reading"} <= have, prefix)

    def test_tile_names_fit_side_by_side(self):
        """Tiles side by side show about 14 characters (Home Assistant 2026.12, four columns, 1440 px wide, seen in
        the demo house); longer names ended in "…" ("Seit Jahresbeg…", "Nächste 12 M…"). Full-width tiles and gauges
        have room for more. Since 1.3.0 for the English file too ("Next appointment on", "Generated this year")."""
        for block in self.body().split("\n          - type: ")[1:]:
            if not block.startswith("tile") or "columns: full" in block:
                continue
            name = re.search(r"\n\s+name: (.+)", block)
            self.assertIsNotNone(name, block)
            self.assertLessEqual(len(name.group(1)), 14, name.group(1))

    def test_to_do_on_top_with_markdown(self):
        body = self.body()
        first = body.split("\n      - type: grid\n")[1]
        self.assertIn("sensor.ENERGIETRACKER_TO_DO", first)
        self.assertIn("type: markdown", first)
        self.assertIn("state_attr('sensor.ENERGIETRACKER_TO_DO', 'items')", body,
                      "items through state_attr: .attributes.items is the method of the dict")
        self.assertIn("state_attr('sensor.ENERGIETRACKER_TO_DO', 'next_upcoming')", body)
        self.assertNotIn(".attributes.items", body)


#: Keys of a card whose value is text for people (translated); every other value stays as in the English file.
TEXT_KEYS = {"heading", "name", "title"}


def skeleton(body: str) -> list[tuple]:
    """The structure of a dashboard without its texts: every key at its indent with its value, texts blanked.

    Lines of a Markdown card keep their Jinja (``{% … %}``, ``{{ … }}``) and lose only plain sentences.
    """
    out = []
    for line in body.splitlines():
        if not line.strip():
            continue
        match = re.match(r"^(\s*)(- )?([\w-]+):(.*)$", line)
        if match:
            indent, dash, key, value = match.groups()
            out.append((len(indent), bool(dash), key, "<text>" if key in TEXT_KEYS else value.strip()))
        elif "{%" in line or "{{" in line:
            out.append(("jinja", line.strip()))
        else:
            out.append(("text", len(line) - len(line.lstrip())))
    return out


class GermanDashboardTest(DashboardTest):
    """examples/dashboard.de.yaml: the same dashboard with German texts and instructions.

    Runs every check of DashboardTest on the German file, then compares it with the English one: the same
    placeholders in the same order and the same cards, so the demo house and the farm fill both the same way.
    """

    PATH = ROOT / "examples" / "dashboard.de.yaml"
    #: The words of the menus as Home Assistant 2026.12 shows them in German (its translations
    #: ui.panel.config.lovelace.dashboards.dialog_new.create_empty, ui.panel.lovelace.menu.configure_ui,
    #: ui.panel.lovelace.editor.menu.open and .raw_editor, ui.panel.config.dashboard.devices.main,
    #: ui.dialogs.entity_registry.editor.entity_id, ui.card.common.entity_not_found).
    HEAD_WORDS = ("Platzhalter", "GROSSBUCHSTABEN", "Geräte & Dienste", "Entitäts-ID", "Dashboard hinzufügen",
                  "Neues Dashboard von Grund auf", "Dashboard bearbeiten", "Dashboard-Menü öffnen",
                  "Raw-Konfigurationseditor", "Lösche die Abschnitte", "Entität nicht gefunden")
    LANGUAGE = "de"
    #: Headings of the sections: the names of the utilities in Energietracker (public/locales/de.json, utilityNames).
    HEADINGS = {
        "ELECTRICITY": "Strom", "GAS": "Gas", "WATER": "Wasser", "DISTRICT_HEATING": "Fernwärme",
        "HEATING_OIL": "Heizöl", "PELLETS": "Holzpellets", "PV_FEED_IN": "PV-Einspeisung",
        "PV_GENERATION": "PV-Erzeugung", "HEAT": "Heizwärme",
    }

    def english(self) -> str:
        return "\n".join(line for line in DashboardTest.PATH.read_text(encoding="utf-8").splitlines()
                         if not line.lstrip().startswith("#"))

    def test_same_placeholders_in_the_same_order(self):
        pattern = r"sensor\.[A-Z][A-Z0-9_]*"
        self.assertEqual(re.findall(pattern, self.english()), re.findall(pattern, self.body()))

    def test_same_cards_as_the_english_file(self):
        english, german = skeleton(self.english()), skeleton(self.body())
        self.assertEqual(len(english), len(german), "number of lines")
        for number, (en, de) in enumerate(zip(english, german), 1):
            self.assertEqual(en, de, f"line {number} of the body")

    def test_texts_in_german(self):
        """Every heading, name and title is translated, in the words of the integration and of Energietracker."""
        english_texts = re.findall(r"^\s*(?:- )?(?:heading|name): (.+)$", self.english(), re.M)
        german_texts = re.findall(r"^\s*(?:- )?(?:heading|name): (.+)$", self.body(), re.M)
        same = {en for en, de in zip(english_texts, german_texts) if en == de and en not in ("Gas",)}
        self.assertFalse(same, f"not translated: {same}")
        sensors = load("de")["entity"]["sensor"]
        for key in ("balance", "days_since_reading", "tank_level", "tank_stock", "payouts_open"):
            self.assertIn(f"name: {sensors[key]['name']}\n", self.body(), key)
        self.assertIn(f"heading: {sensors['todo_count']['name']}\n", self.body())
        self.assertIn(f"heading: {sensors['todo_upcoming']['name']}\n", self.body())
        self.assertIn(f"name: {sensors['todo_next']['name']}\n", self.body())
        for prefix, heading in self.HEADINGS.items():
            self.assertIn(f"heading: {heading}\n", self.sections()[prefix], prefix)
        for english in ("Nothing to do", "No appointment", "Balance", "This year", "Next 12 months"):
            self.assertNotIn(english, self.body())

    def test_instructions_point_to_the_english_file(self):
        self.assertIn("examples/dashboard.yaml", self.head())


class ReadmeTest(unittest.TestCase):
    README = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_menu_paths_of_energietracker_3_12(self):
        """The README leads through the menu of Energietracker 3.12, in English and German."""
        for path in ("Connections → Home Assistant", "Connections → Keys → API keys for scripts",
                     "Connections → Notifications", "Verbindungen → Home Assistant",
                     "Verbindungen → Schlüssel → API-Schlüssel für Skripte", "Verbindungen → Benachrichtigungen"):
            self.assertIn(path, self.README)
        for old in ("Settings → Access → API keys", "Einstellungen → Zugriff → API-Schlüssel",
                    "Settings → Integrations → Notifications", "Einstellungen → Integrationen → Benachrichtigungen"):
            self.assertNotIn(old, self.README)

    def halves(self) -> tuple[str, str]:
        english, german = self.README.split("\n## Deutsch\n", 1)
        return english, german

    def test_both_dashboards_in_both_halves(self):
        """"Dashboard in one minute" links both templates; the German half leads with the German one."""
        english, german = self.halves()
        for half, heading in ((english, "## Dashboard in one minute"), (german, "### Dashboard in einer Minute")):
            section = half.split(f"\n{heading}\n", 1)[1].split("\n#", 1)[0]
            for name in ("dashboard.yaml", "dashboard.de.yaml"):
                self.assertIn(f"[`examples/{name}`](examples/{name})", section, f"{heading}: {name}")
        section = german.split("\n### Dashboard in einer Minute\n", 1)[1]
        self.assertLess(section.index("examples/dashboard.de.yaml"), section.index("examples/dashboard.yaml"))
        # the German steps in the words of the German menus, like the head of the German file
        steps = " ".join(section.split("\n### ", 1)[0].split())
        for words in GermanDashboardTest.HEAD_WORDS[2:9]:
            self.assertIn(words, steps, words)

    def test_one_button_to_the_marketplace(self):
        """One button for both halves, with the address that opens in 2026.3 (HACS) and in 2026.11 (Marketplace).

        ``hacs_repository`` leads to HACS up to Home Assistant 2026.10 and to the Marketplace from 2026.11 on;
        2026.3 does not know ``marketplace_repository``.
        """
        self.assertEqual(1, self.README.count("my.home-assistant.io/badges/"))
        links = re.findall(r"https://my\.home-assistant\.io/redirect/(\w+)/\?([^)\s]*)", self.README)
        self.assertEqual([("hacs_repository", "owner=Bingerminger&repository=energietracker-integration&category=integration")],
                         links)
        english, german = self.halves()
        self.assertIn("The button above opens", english)
        self.assertIn("Der Knopf oben öffnet", german)
        for half, words in ((english, ("Home Assistant 2026.3 to 2026.10", "the second")),
                            (german, ("Home Assistant 2026.3 bis 2026.10", "der zweite"))):
            self.assertIn(words[0], half)
            self.assertNotIn(words[1], half)
            self.assertIn("HACS", half)

    def test_catalogue_text_leads_the_english_half(self):
        """The core of the description in the Marketplace opens the README."""
        english, _ = self.halves()
        self.assertIn("**The billing companion for your Home Assistant energy data:** balance, forecast and deadlines "
                      "from your self-hosted Energietracker as sensors. Energietracker also reads your bills in its "
                      "inbox and answers your AI assistant via MCP. No cloud, no YAML.", " ".join(english.split()))

    def test_stars_in_both_halves(self):
        """One sentence on stars in each half, with links to both repositories, without an emoji."""
        english, german = self.halves()
        for half, heading, sentence in (
            (english, "## Stars on GitHub",
             "**A star on GitHub helps others find Energietracker:** for [this integration]"
             "(https://github.com/Bingerminger/energietracker-integration), whose stars the Marketplace (formerly HACS) "
             "shows, and for [Energietracker](https://github.com/Bingerminger/energietracker) itself."),
            (german, "### Sterne auf GitHub",
             "**Ein Stern auf GitHub hilft anderen, den Energietracker zu finden:** für [diese Integration]"
             "(https://github.com/Bingerminger/energietracker-integration), deren Sterne der Marketplace (ehemals HACS) "
             "zeigt, und für den [Energietracker](https://github.com/Bingerminger/energietracker) selbst."),
        ):
            self.assertEqual(1, half.count(f"\n{heading}\n"), heading)
            section = half.split(f"\n{heading}\n", 1)[1].split("\n#", 1)[0]
            self.assertIn(sentence, " ".join(section.split()), heading)
            self.assertIsNone(re.search(r"[☀-➿\U0001f300-\U0001faff]", section), heading)
        self.assertNotIn("<!-- S:", self.README)

    def test_versions_start_with_the_version_of_the_manifest(self):
        """The newest entry under "Versions" and "Versionen" is the version in manifest.json."""
        version = json.loads((INTEGRATION / "manifest.json").read_text(encoding="utf-8"))["version"]
        english, german = self.halves()
        for half, heading in ((english, "## Versions"), (german, "### Versionen")):
            section = half.split(f"\n{heading}\n", 1)[1].split("\n#", 1)[0]
            entries = re.findall(r"^- \*\*(\d+\.\d+\.\d+):\*\*", section, re.M)
            self.assertTrue(entries, heading)
            self.assertEqual(version, entries[0], heading)

    def test_every_meter_sensor_in_both_halves(self):
        """The tables "Sensors" and "Sensoren" name every sensor of a meter or group, in the words of the translations."""
        english, german = self.README.split("\n## Deutsch\n", 1)
        for half, lang in ((english, "en"), (german, "de")):
            sensors = load(lang)["entity"]["sensor"]
            for key in logic.ALL_METER_SENSORS + logic.PRICE_SENSORS:
                self.assertIn(f"| {sensors[key]['name']} |", half, f"{lang}: {key}")
            for attribute in logic.TANK_ATTRIBUTES:
                self.assertIn(f"`{attribute}`", half, f"{lang}: {attribute}")


class ManifestTest(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((INTEGRATION / "manifest.json").read_text(encoding="utf-8"))
        for key in ("domain", "documentation", "issue_tracker", "codeowners", "name", "version"):
            self.assertIn(key, manifest)
        self.assertEqual("energietracker", manifest["domain"])
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(["domain", "name"], list(manifest)[:2], "hassfest: domain, name, then sorted")
        self.assertEqual(sorted(list(manifest)[2:]), list(manifest)[2:])
        self.assertTrue(manifest["config_flow"])
        self.assertEqual([], manifest["requirements"], "no packages to install")

    def test_categories(self):
        """The place in the Marketplace, as hassfest and the HACS action check it.

        hassfest: a list of one to three unique keys like ``energy`` or ``energy.ev_charging``, a parent next
        to its own subcategory is an error. The HACS action warns without the key and fails on an unknown one.
        """
        categories = json.loads((INTEGRATION / "manifest.json").read_text(encoding="utf-8"))["categories"]
        self.assertIsInstance(categories, list)
        self.assertTrue(1 <= len(categories) <= 3, categories)
        self.assertEqual(len(categories), len(set(categories)))
        for category in categories:
            self.assertRegex(category, r"^[a-z0-9_]+(\.[a-z0-9_]+)?$")
            self.assertIn(category, KNOWN_CATEGORIES)
            parent, _, sub = category.partition(".")
            if sub:
                self.assertNotIn(parent, categories, f"{parent} is implied by {category}")
        self.assertEqual("energy.meters_monitoring", categories[0], "the primary category first")

    def test_hacs_json(self):
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual("Energietracker", hacs["name"])
        self.assertNotIn("country", hacs, "works with every country profile")
        self.assertGreaterEqual(tuple(int(n) for n in hacs["homeassistant"].split(".")), (2026, 3, 0),
                                "brand images from the integration folder need 2026.3")
        self.assertLessEqual(set(hacs), {"name", "content_in_root", "country", "filename", "hacs", "hide_default_branch",
                                         "homeassistant", "persistent_directory", "render_readme", "zip_release"},
                             "keys of the schema of the HACS action")


def run_steps(workflow: str) -> dict[str, str]:
    """The ``run`` block of every named step of a workflow (two-space YAML as written here), by step name."""
    steps: dict[str, str] = {}
    for match in re.finditer(r"^      - name: (.+)\n((?:        .*\n|\n)*)", workflow, re.M):
        block = re.search(r"^        run: \|\n((?:          .*\n|\n)*)", match.group(2), re.M)
        if block:
            steps[match.group(1).strip()] = "\n".join(line[10:] for line in block.group(1).splitlines())
    return steps


class ReleaseZipTest(unittest.TestCase):
    """HACS and the Marketplace install a release from its ZIP asset, which also counts the downloads.

    hacs.json names the asset (``zip_release``, ``filename``); .github/workflows/release.yml builds it from
    custom_components/energietracker when a release is published and attaches it. The ZIP holds the files of the
    folder at its root, without ``__pycache__``: the Marketplace unpacks it into custom_components/energietracker
    (``download_zip_files`` in components/marketplace, Home Assistant 2026.12; hacs.xyz/docs/publish/start).
    """

    HACS = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    WORKFLOW_PATH = ROOT / ".github" / "workflows" / "release.yml"

    def workflow(self) -> str:
        self.assertTrue(self.WORKFLOW_PATH.is_file(), "release.yml missing")
        return self.WORKFLOW_PATH.read_text(encoding="utf-8")

    def test_hacs_json_names_the_asset(self):
        self.assertIs(True, self.HACS.get("zip_release"))
        self.assertEqual("energietracker.zip", self.HACS.get("filename"))
        self.assertNotIn("content_in_root", self.HACS, "the ZIP is unpacked into custom_components/energietracker")

    def test_workflow_builds_and_attaches_that_asset(self):
        text = self.workflow()
        self.assertRegex(text, r"(?m)^on:\n  release:\n    types: \[published\]\n")
        self.assertRegex(text, r"(?m)^permissions: \{\}$", "no rights by default")
        self.assertEqual(1, text.count("contents: write"), "write access only for the job that attaches the ZIP")
        for uses in re.findall(r"uses: (\S+)", text):
            self.assertRegex(uses, r"@[0-9a-f]{40}$", f"pin {uses} to a commit, as validate.yml does")
        steps = run_steps(text)
        build, attach = steps.get("Build energietracker.zip", ""), steps.get("Attach to the release", "")
        self.assertIn(self.HACS["filename"], build)
        self.assertIn(self.HACS["filename"], attach)
        self.assertIn("gh release upload", attach)
        for name, script in steps.items():
            self.assertNotIn("${{", script, f"{name}: values from the event go through env, never into the script")
            # Actions runs bash with pipefail: grep -q ends a pipe early and the writer dies of SIGPIPE (exit 141)
            self.assertNotRegex(script, r"\|\s*grep\s+-\w*q", f"{name}: grep -q at the end of a pipe")

    def test_build_step_makes_the_zip_hacs_expects(self):
        """Runs the build step of the workflow on a copy of the folder with a stray __pycache__."""
        if not (shutil.which("zip") and shutil.which("unzip") and shutil.which("bash")):
            self.skipTest("zip, unzip or bash missing")
        script = run_steps(self.workflow()).get("Build energietracker.zip")
        self.assertTrue(script, "build step missing")
        version = json.loads((INTEGRATION / "manifest.json").read_text(encoding="utf-8"))["version"]
        expected = sorted(str(p.relative_to(INTEGRATION)) for p in INTEGRATION.rglob("*")
                          if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copytree(INTEGRATION, work / "custom_components" / "energietracker",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            (work / "custom_components" / "energietracker" / "__pycache__").mkdir()
            (work / "custom_components" / "energietracker" / "__pycache__" / "logic.cpython-314.pyc").write_bytes(b"x")
            env = {"PATH": os.environ.get("PATH", ""), "TAG": f"v{version}"}
            subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=work, env=env, check=True,
                           capture_output=True)
            with zipfile.ZipFile(work / self.HACS["filename"]) as archive:
                names = sorted(n for n in archive.namelist() if not n.endswith("/"))
            self.assertEqual(expected, names)
            self.assertIn("manifest.json", names, "manifest.json at the root of the ZIP")
            # a tag that does not match manifest.json stops the build
            wrong = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], cwd=work,
                                   env={**env, "TAG": "v0.0.1"}, capture_output=True)
            self.assertNotEqual(0, wrong.returncode)


def png_header(path: Path) -> tuple[int, int, int]:
    """(width, height, colour type) of a PNG; colour type 6 = RGBA."""
    data = path.read_bytes()[:33]
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise AssertionError(f"{path.name} is not a PNG")
    width, height, _depth, colour = struct.unpack(">IIBB", data[16:26])
    return width, height, colour


class BrandTest(unittest.TestCase):
    BRAND = INTEGRATION / "brand"

    def test_icons(self):
        for prefix in ("", "dark_"):
            self.assertEqual((256, 256, 6), png_header(self.BRAND / f"{prefix}icon.png"), prefix)
            self.assertEqual((512, 512, 6), png_header(self.BRAND / f"{prefix}icon@2x.png"), prefix)

    def test_logos(self):
        for prefix in ("", "dark_"):
            w, h, colour = png_header(self.BRAND / f"{prefix}logo.png")
            self.assertEqual(6, colour)
            self.assertTrue(128 <= min(w, h) <= 256 and w > h, (w, h))
            w2, h2, colour = png_header(self.BRAND / f"{prefix}logo@2x.png")
            self.assertEqual(6, colour)
            self.assertTrue(256 <= min(w2, h2) <= 512 and w2 > h2, (w2, h2))

    def test_dark_variants_really_differ(self):
        for name in ("icon.png", "icon@2x.png", "logo.png", "logo@2x.png"):
            self.assertNotEqual((self.BRAND / name).read_bytes(), (self.BRAND / f"dark_{name}").read_bytes(), name)


if __name__ == "__main__":
    unittest.main()
