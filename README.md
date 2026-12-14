# Energietracker for Home Assistant

<!-- One button for both: the address hacs_repository opens HACS up to Home Assistant 2026.10 and the
     Marketplace from 2026.11 on; marketplace_repository is unknown before 2026.11. -->
[![Open your Home Assistant instance and open this repository in the Marketplace (formerly HACS).](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Bingerminger&repository=energietracker-integration&category=integration)

**English** · [Deutsch](#deutsch)

**The billing companion for your Home Assistant energy data:** balance,
forecast and deadlines from your self-hosted Energietracker as sensors.
Energietracker also reads your bills in its inbox and answers your AI
assistant via MCP. No cloud, no YAML.

![The ready-made dashboard in Home Assistant: To do, the next appointment and one section per kind of energy with balance, consumption, forecast and days since reading. Sample household, all figures invented.](https://raw.githubusercontent.com/Bingerminger/energietracker-integration/main/docs/images/dashboard.png)

- **Will I get money back?** **Balance** per contract, up to today, with the
  expected balance at settlement and the measured balance as attributes.
- **What will the next year bring?** **Consumption this year** and
  **Forecast 12 months**; a peak/off-peak group also gets its forecast costs.
- **What is due?** **To do** with the number of due items, the **next item**
  and the **next appointment**, each with its date.
- **When do I read the meter again?** **Days since reading** per meter.
- **Oil, pellets and solar:** **stock** and **fill level** of the tank, the
  **payouts** of the feed-in.
- **What does it cost?** The **unit price** of each meter, for gas also **per
  m³**, the **feed-in tariff** and the **standing charge per day** from your
  contracts, ready for the costs in the energy dashboard of Home Assistant
  (Energietracker 3.15.0).

**One device per meter, without a line of YAML.** Needs Energietracker 3.9.0
or later and Home Assistant 2026.3 or later.

[Energietracker](https://github.com/Bingerminger/energietracker) is the
self-hosted energy cockpit for your home; this custom integration reads it.
**Try Energietracker first** in the [demo](https://bingerminger.github.io/energietracker/demo/),
which runs entirely in your browser with invented sample households, then
install it as an [app in Home Assistant OS](https://github.com/Bingerminger/energietracker-ha)
or with Docker.

## Installation

**Search for “Energietracker” in the Marketplace (formerly HACS).** The
integration is in the default list of the Marketplace. The button above opens
it directly: in the Marketplace, and in HACS up to Home Assistant 2026.10.

1. Marketplace → search for **Energietracker** → **Download**, then restart
   Home Assistant.
2. **Settings → Devices & services → Add integration → Energietracker**.

**Home Assistant 2026.3 to 2026.10:** use HACS instead and search the
same way (HACS → search for **Energietracker** → **Download**).

**By hand:** download `energietracker.zip` from the
[latest release](https://github.com/Bingerminger/energietracker-integration/releases/latest),
unpack it into the folder `custom_components/energietracker` of your Home
Assistant configuration and restart Home Assistant.

## Dashboard in one minute

**A ready-made dashboard:** [`examples/dashboard.yaml`](examples/dashboard.yaml)
shows **To do** and the **next appointment** at the top, below **one section
per kind of energy** with balance, consumption this year, forecast and days
since reading, for heating oil and pellets the fill level and the stock. Only
cards built into Home Assistant (tile, gauge, history graph, Markdown), nothing
to install. **In German:** [`examples/dashboard.de.yaml`](examples/dashboard.de.yaml),
the same dashboard with German headings and instructions and the same
placeholders.

1. **Replace the placeholders:** every entity id in capitals, such as
   `sensor.ELECTRICITY_BALANCE`, stands for one of your sensors. You find yours
   under **Settings → Devices & services → Energietracker →** the device of
   your meter **→** the sensor **→ Settings → Entity ID**.
2. **Delete the sections** of kinds of energy you do not track; for a second
   meter of the same kind, copy its section.
3. **Settings → Dashboards → Add dashboard → New dashboard from scratch.**
   Open it, then **Edit dashboard → Open dashboard menu → Raw configuration
   editor**, replace everything with the file and save.

The history graphs fill up from the day you add the integration.

## Stars on GitHub

**A star on GitHub helps others find Energietracker:** for [this integration](https://github.com/Bingerminger/energietracker-integration), whose stars the Marketplace (formerly HACS) shows, and for [Energietracker](https://github.com/Bingerminger/energietracker) itself.

## Requirements

- Energietracker **3.9.0** or later. The attributes for the expected and the
  measured balance, “due soon” and the next appointment need **3.10.0**; with
  3.9 they stay empty. Stock and fill level of a tank, the forecast of a group
  contract and the payouts of the feed-in need **3.13.0**: the sensors appear
  once Energietracker has the update and the integration is reloaded
  (**Settings → Devices & services → Energietracker → ⋮ → Reload**). The
  prices for the energy dashboard need **3.15.0**, the same way. Calendars and
  to-do lists need **3.15.0** too; with an older Energietracker they stay
  unavailable and a repair notice says so, the sensors keep working.
- Home Assistant **2026.3** or later. The standing charge per day counts in
  the energy dashboard from the Home Assistant version with fixed costs on.

## Setup

| Field | What to enter |
|---|---|
| Address | where you open Energietracker, for example `http://nas.local:8080` or `http://nas.local/energietracker`. For the Energietracker app in Home Assistant, Energietracker shows the address under **Connections → Home Assistant** (up to 3.11: Settings → Integrations). |
| Key | only when sign-in is switched on in Energietracker: **Connections → Keys → API keys for scripts**, scope **Read**, or **Read and tick off** to tick off items of “To do” in Home Assistant (Energietracker 3.15.0) (`etk_…`; up to 3.11 under Settings → Access). A pasted `Bearer ` is removed. To swap it later: **Settings → Devices & services → Energietracker → ⋮ → Reconfigure**. |
| Verify the certificate | switch it off only for `https://` with a certificate of your own. |

The integration asks every 15 minutes. One entry per Energietracker
installation; it is recognised by its `instance_id`, so a second entry for the
same installation is refused.

## Sensors

Device **Energietracker** (one per installation):

| Sensor | Value | Attributes |
|---|---|---|
| To do | number of due items | `overdue` (overdue or urgent), `soon` (appointments due within the lead time of “due soon” in Energietracker), `next_upcoming` (the next appointment), `items` (up to 20, each `title`, `date`, `kind`, `severity`) |
| Next item | title of the next due item (overdue first, then urgent, then by date) | `date`, `kind`, `severity` |
| Next item due | its date | |
| Next appointment | title of the next appointment that is not due yet, however far away | `date`, `kind`, `severity` |
| Next appointment on | its date | |

One device per meter, named after the kind of energy and the meter
(“Electricity main meter”). If a word of the meter’s name already starts with
the kind of energy, the device takes the meter’s name alone (“Gas meter”, not
“Gas Gas meter”). Consumption and forecast show the icon of the kind of energy:

| Sensor | Meters | Value |
|---|---|---|
| Balance | with a current contract | balance up to today, in the currency of the installation |
| Consumption this year | all | since 1 January, in kWh or m³ |
| Forecast 12 months | all except heating oil and pellets | in kWh or m³ |
| Days since reading | all | days |
| Stock | heating oil and pellets (3.13.0) | what is in the tank today, in the unit of the tank (L or kg); attributes `capacity` (in the same unit) and `estimated_from` (the last day with a known stock: initial stock, a delivery “filled up” or a tank reading; from then on the stock is estimated) |
| Fill level | heating oil and pellets (3.13.0) | stock as a share of the capacity, in % |
| Already paid out | feed-in with a current contract (3.13.0) | what the grid operator has paid out for the billing year, as recorded at the balance card |
| Still outstanding | feed-in with a current contract (3.13.0) | balance up to today minus what has been paid out |
| Outstanding at settlement | feed-in with a current contract (3.13.0) | expected balance at settlement minus what has been paid out |

A group of meters with a group contract (for example a heat pump with two
tariff meters) gets a device of its own with **Balance**; its members have
none. A sum over all balance sensors counts every contract once. With
Energietracker 3.13.0 the group also gets:

| Sensor | Value |
|---|---|
| Forecast 12 months | the next 12 months of the group (peak plus off-peak), in kWh |
| Forecast costs 12 months | their costs under the group contract, each register at its own price, with the standing charge, in the currency of the installation |

The members keep their own **Forecast 12 months**; a sum over the members
and the group would count the group twice.

### Prices for the energy dashboard

With Energietracker 3.15.0 each meter with a contract gets its prices, in the
currency of the installation and per unit of consumption, so Home Assistant
can calculate the costs in its energy dashboard:

| Sensor | Meters | Value |
|---|---|---|
| Unit price | with a contract (not the feed-in) | price per kWh (gas, electricity, district heating) or per m³ (water: drinking water plus wastewater), the price of the register on a member of a group contract |
| Feed-in tariff | feed-in with a contract | what the grid operator pays per kWh |
| Unit price per m³ | gas | unit price times the gas factor of the day, for a gas meter that counts m³ |
| Standing charge per day | with a standing charge | the standing charge of the month divided by its days (with capacity and metering price, minus the grid fee reduction of § 14a module 1); for a group contract once, on the group’s device |

The prices switch exactly at midnight (the standing charge a few seconds
before), also at a price change in the middle of a month. Attributes:
`next_change` and `next_value` (the next change until it comes), `assumed`
(the contract runs on after its end), for gas `gas_factor`, for water
`drinking_water_price` and `wastewater_price`.

In **Settings → Dashboards → Energy**, at the source (electricity from the
grid, gas, water), choose **Use an entity with current price** and the price
sensor of the meter. Gas: the sensor whose unit matches your gas meter (kWh or
m³). Feed-in: the feed-in tariff at the return to the grid. The standing
charge goes into the fixed costs, from the Home Assistant version with that
function on. **Limits:** Home Assistant prices from the moment you set it up
and never changes past costs; a price you enter late in Energietracker counts
in Home Assistant only from then on. Prices that change within a day
(time-variable grid fee, § 14a module 3) are not included. Energietracker and
Home Assistant need the same time zone and the same currency; with another
currency the prices stay unavailable and a repair notice says so.

### Payouts of the feed-in

For the feed-in, **Balance** stays the claim for the billing year (positive =
the grid operator owes you). The three payout sensors split it up: **Already
paid out** is the sum of the payouts recorded in Energietracker for the
billing year (0 until the first one), **Still outstanding** and
**Outstanding at settlement** are what is left of the claim today and at
settlement.

### Balance

The sign is Energietracker’s: positive = back-payment (for feed-in: payout),
negative = refund. The **state** is the balance up to today, estimated for
the days since the last reading, like “Estimated up to today” on the balance
card. The attributes add what the card shows:

| Attribute | Meaning |
|---|---|
| `projected_end_balance_total` | “Expected at settlement”: the expected balance of the next bill; when one bill settles several contracts (a tariff change with the same supplier), their sum |
| `projected_end_range_total` | `[low, high]` when the estimate is uncertain; the card then shows only this range, and the value above is a single point of it |
| `projected_end_balance` | the expected balance of the current contract alone |
| `measured_balance` | the balance up to the last reading, without estimate (“Balance on …”) |
| `measured_until` | the day of that reading |

In a template: `{{ state_attr('sensor.electricity_main_meter_balance', 'projected_end_balance_total') }}`
(check the entity id under Settings → Devices & services → Entities).

### Good to know

- The meter sensors are evaluations, not meter readings, so they have no
  state class. For the energy dashboard use the meters of Home Assistant
  itself, with the price sensors of the integration.
- A new meter in Energietracker appears after reloading the integration. A
  meter deleted in Energietracker can then be deleted on its device page.
- Every new kind of item in Energietracker’s “To do” list counts without an
  update of this integration.
- Heating oil and pellets: “Days since reading” stays unknown while only
  deliveries are recorded. **Stock** and **Fill level** come from
  Energietracker’s tank book: after the last delivery “filled up” or tank
  reading, the stock is estimated from the consumption so far and the heating
  degree days.
- Home Assistant 2026.3 shows a negative balance in tiles without its minus
  sign. The state of the sensor keeps the sign (negative = refund), and Home
  Assistant 2026.12 shows it.

## Calendars and to-do lists

With Energietracker 3.15.0 the device **Energietracker** also gets:

| Entity | What it shows |
|---|---|
| Calendar **Deadlines and dates** | appointments, cancellation deadlines, contract ends, price guarantees and other deadlines with a date of their own, 365 days ahead, plus what is overdue; the same entries as Energietracker’s calendar subscription, without the hints that always stand on “today”. Done entries stay, with “✓” in front. |
| Calendar **Advance payments** | every advance payment of your contracts (gas, electricity, water, district heating) with its amount. If Energietracker counts advance payments pro rata by day (its default), it knows no day of the debit: the payment then stands on the due day of its settings (default the 1st) and says “Day assumed”. |
| To-do list **To do** | the due items you can also tick off in Energietracker. **Ticking one off here ticks it off in Energietracker**, with an entry in its history. The description says what ticking off means: mostly “done”, for some items a decision (for example “no reading is taken at the price change”). A cancellation deadline is ticked off as done only; whether you cancelled, you enter in Energietracker. Undo works there under **To do → History**. Items cannot be added, renamed or removed here. |
| To-do list **Notices** | due items that clear themselves from the data, such as a due reading. No checkbox. |

With sign-in switched on, ticking off needs a key with scope **Read and tick
off**. It reads like **Read** and may change nothing else. With a **Read** key
the item stays open, and a repair notice explains how to swap the key.

## Diagnostics

**Settings → Devices & services → Energietracker → ⋮ → Download diagnostics**
gives a file for looking into a problem: the versions of Home Assistant, the
integration and Energietracker, the last fetch and error, the entities and the
structure of Energietracker’s answers. **Without the key and without your
data:** the key only appears as `set`, the address only as its kind (local
name, private or public address, domain), every text, identifier, day and
amount only as `<text>`, `<number>`, `<date>`. Counts, units, currency, kinds
and version numbers stay visible. So you can attach the file to an issue.

## When something is wrong

| What you see | Why, and what to do |
|---|---|
| “Re-authentication required” (also under **Settings → Repairs**) | sign-in was switched on in Energietracker, or the key was revoked. Enter a key with scope **Read**, or **Read and tick off** for the to-do list. |
| Repair notice “Energietracker is too old” | the installation runs a version before 3.9.0. Update Energietracker; the integration retries by itself and the notice goes away. |
| Repair notice “Energietracker is too old for calendars and to-do lists” | the installation runs a version before 3.15.0. The sensors keep working; calendars and to-do lists come with the update. |
| Repair notice “The key for Energietracker may only read” | an item was ticked off with a **Read** key. Create a key with scope **Read and tick off** in Energietracker and enter it under **Settings → Devices & services → Energietracker → ⋮ → Reconfigure**. |
| Ticking off: “This item has changed in Energietracker in the meantime” | the item got a new date or was done in Energietracker. The list is refreshed. |
| Sensors “unavailable” | Energietracker cannot be reached. The integration asks again at the next update. |
| Repair notice “Energietracker counts in another currency” | Home Assistant does not check the currency of a price, so the price sensors stay unavailable. Set the same currency in Energietracker or in Home Assistant (Settings → System → General). |
| Setup: “The answer does not come from Energietracker” | the address leads to another service, or the path is missing (`/energietracker`). |

## Notifications

Due appointments, deadlines, warnings and new documents are reported by
Energietracker itself (**Connections → Notifications**; up to 3.11 under
Settings → Integrations); that needs no integration. See the
[handbook, step 6](https://github.com/Bingerminger/energietracker/blob/main/docs/en/anleitungen/home-assistant.md#step-6--notifications-to-home-assistant-v390).

## Removal

**Settings → Devices & services → Energietracker → ⋮ → Delete**, then remove
the integration in the Marketplace (up to Home Assistant 2026.10: in HACS), or
delete the folder `custom_components/energietracker`, and restart Home
Assistant.

## Questions and bugs

**Bugs and questions about the integration go to the
[issues](https://github.com/Bingerminger/energietracker-integration/issues) here;**
ideas for Energietracker itself to the
[Discussions](https://github.com/Bingerminger/energietracker/discussions) of the
main project.

## Privacy

The integration only talks to the address you enter. Nothing leaves your home
network unless that address lies outside it. The key stays in Home Assistant.
The integration writes one thing to Energietracker: an item of “To do” you tick
off.

## Versions

The integration counts its own versions (SemVer, from 1.0.0). It uses only
the stable interfaces `GET /api/summary`, `GET /api/todo`, `GET /api/calendar`
and `POST /api/todo/done` of Energietracker, which only grow: a new
Energietracker release needs no new integration release.

- **1.3.0:** prices for the energy dashboard (Energietracker 3.15.0): unit
  price per meter and register, for gas also per m³, feed-in tariff and
  standing charge per day, switching exactly at midnight; a repair notice when
  Energietracker counts in another currency than Home Assistant; calendars
  “Deadlines and dates” and “Advance payments”, to-do lists “To do” (tick off
  here, done in Energietracker) and “Notices” (Energietracker 3.15.0);
  “Download diagnostics” without the key and without your data; repair notices
  when Energietracker is too old for calendars and lists and when the key may
  only read; the key can be changed with “Reconfigure”; shorter tile names in
  the English dashboard. Existing sensors stay the same.
- **1.2.0:** consumption and forecast show the icon of the kind of energy
  instead of a lightning bolt everywhere; a device whose meter name already
  contains the kind of energy no longer names it twice (“Gas meter”, not “Gas
  Gas meter”), so such devices get a new name with the update; a ready-made
  dashboard in `examples/dashboard.yaml`; every release carries the
  integration as `energietracker.zip`; a category in the Marketplace
  (**Energy → Meters & monitoring**); the devices are registered the way Home
  Assistant 2026.11 introduced, before the old way is deprecated in 2026.12;
  one button in this README for the Marketplace and HACS. Sensors and values
  stay the same, and existing installations keep their entity ids.
- Earlier versions: [releases](https://github.com/Bingerminger/energietracker-integration/releases).

## Development

The logic without Home Assistant (`logic.py`) and the repository checks
(translations, manifest, brand images) need only the standard library:

```bash
python3 -I -m unittest discover -s tests
```

## License

GNU Affero General Public License v3.0 or later, like Energietracker itself
([LICENSE](LICENSE)).

---

## Deutsch

**Der Begleiter zur Abrechnung für deine Energiedaten in Home Assistant:**
Saldo, Prognose und Fristen aus deinem selbst gehosteten Energietracker als
Sensoren. Der Energietracker liest außerdem deine Rechnungen im Posteingang
und antwortet deinem KI-Assistenten über MCP. Keine Cloud, kein YAML.

- **Bekomme ich Geld zurück?** **Saldo** je Vertrag, bis heute, mit dem
  erwarteten Saldo bei Abrechnung und dem gemessenen Saldo als Attributen.
- **Was bringt das nächste Jahr?** **Verbrauch seit Jahresbeginn** und
  **Prognose 12 Monate**; eine Gruppe mit HT und NT bekommt dazu ihre
  Prognose der Kosten.
- **Was ist fällig?** **Zu tun** mit der Zahl der fälligen Punkte, dem
  **nächsten Punkt** und dem **nächsten Termin**, je mit Datum.
- **Wann lese ich wieder ab?** **Tage seit Ablesung** je Zähler.
- **Öl, Pellets und Sonne:** **Bestand** und **Füllstand** des Tanks, die
  **Auszahlungen** der Einspeisung.
- **Was kostet es?** Der **Arbeitspreis** jedes Zählers, bei Gas auch **je
  m³**, die **Einspeisevergütung** und der **Grundpreis je Tag** aus deinen
  Verträgen, fertig für die Kosten im Energie-Dashboard von Home Assistant
  (Energietracker 3.15.0).

**Ein Gerät je Zähler, ohne eine Zeile YAML.** Braucht den Energietracker
3.9.0 oder neuer und Home Assistant 2026.3 oder neuer.

Der [Energietracker](https://github.com/Bingerminger/energietracker) ist das
selbst gehostete Energie-Cockpit für dein Zuhause; diese Integration liest ihn
aus. **Den Energietracker erst ansehen** in der [Demo](https://bingerminger.github.io/energietracker/demo/),
die ganz im Browser läuft, mit erfundenen Beispielhaushalten; dann als
[App in Home Assistant OS](https://github.com/Bingerminger/energietracker-ha)
oder mit Docker installieren.

### Installation

**Im Marketplace (ehemals HACS) nach „Energietracker“ suchen.** Die
Integration steht in der Standardliste des Marketplace. Der Knopf oben öffnet
sie direkt: im Marketplace, bis Home Assistant 2026.10 in HACS.

1. Marketplace → nach **Energietracker** suchen → **Herunterladen**, dann Home
   Assistant neu starten.
2. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Energietracker**.

**Home Assistant 2026.3 bis 2026.10:** Dort heißt der Weg HACS, ebenfalls über
die Suche (HACS → nach **Energietracker** suchen → **Herunterladen**).

**Von Hand:** `energietracker.zip` aus dem
[neuesten Release](https://github.com/Bingerminger/energietracker-integration/releases/latest)
laden, in den Ordner `custom_components/energietracker` deiner
Home-Assistant-Konfiguration entpacken und Home Assistant neu starten.

### Dashboard in einer Minute

**Ein fertiges Dashboard auf Deutsch:** [`examples/dashboard.de.yaml`](examples/dashboard.de.yaml)
zeigt oben **Zu tun** und den **nächsten Termin**, darunter **je Verbrauchsart
einen Abschnitt** mit Saldo, Verbrauch seit Jahresbeginn, Prognose und Tagen
seit Ablesung, bei Heizöl und Pellets mit Füllstand und Bestand. Nur Karten,
die Home Assistant mitbringt (Kachel, Anzeige, Verlaufsdiagramm, Markdown),
nichts zu installieren. Die Anleitung steht im Kopf der Datei. Dasselbe
Dashboard auf Englisch: [`examples/dashboard.yaml`](examples/dashboard.yaml),
mit denselben Platzhaltern.

1. **Platzhalter ersetzen:** Jede Entitäts-ID in Großbuchstaben, etwa
   `sensor.ELECTRICITY_BALANCE`, steht für einen deiner Sensoren. Deine findest
   du unter **Einstellungen → Geräte & Dienste → Energietracker →** Gerät des
   Zählers **→** Sensor **→ Einstellungen → Entitäts-ID**.
2. **Abschnitte löschen,** deren Verbrauchsart du nicht erfasst; für einen
   zweiten Zähler derselben Art den Abschnitt kopieren.
3. **Einstellungen → Dashboards → Dashboard hinzufügen → Neues Dashboard von
   Grund auf.** Öffnen, dann **Dashboard bearbeiten → Dashboard-Menü öffnen →
   Raw-Konfigurationseditor**, alles durch die Datei ersetzen und speichern.

Die Verlaufsdiagramme füllen sich ab dem Tag, an dem du die Integration
einrichtest.

### Sterne auf GitHub

**Ein Stern auf GitHub hilft anderen, den Energietracker zu finden:** für [diese Integration](https://github.com/Bingerminger/energietracker-integration), deren Sterne der Marketplace (ehemals HACS) zeigt, und für den [Energietracker](https://github.com/Bingerminger/energietracker) selbst.

### Voraussetzungen

- Energietracker **3.9.0** oder neuer. Die Attribute für den erwarteten und
  den gemessenen Saldo, „bald fällig“ und den nächsten Termin brauchen
  **3.10.0**; mit 3.9 bleiben sie leer. Bestand und Füllstand eines Tanks, die
  Prognose eines Gruppenvertrags und die Auszahlungen der Einspeisung brauchen
  **3.13.0**: Die Sensoren erscheinen, sobald der Energietracker das Update hat
  und die Integration neu geladen ist (**Einstellungen → Geräte & Dienste →
  Energietracker → ⋮ → Neu laden**). Die Preise für das Energie-Dashboard
  brauchen **3.15.0**, ebenso. Kalender und Aufgabenlisten brauchen ebenfalls
  **3.15.0**; mit einem älteren Energietracker bleiben sie nicht verfügbar, ein
  Reparaturhinweis sagt es, die Sensoren laufen weiter.
- Home Assistant **2026.3** oder neuer. Der Grundpreis je Tag zählt im
  Energie-Dashboard ab der Home-Assistant-Version mit Grundpreis-Funktion.

### Einrichtung

| Feld | Was du einträgst |
|---|---|
| Adresse | wo du den Energietracker öffnest, etwa `http://nas.local:8080` oder `http://nas.local/energietracker`. Bei der App in Home Assistant zeigt der Energietracker die Adresse unter **Verbindungen → Home Assistant** (bis 3.11: Einstellungen → Integrationen). |
| Schlüssel | nur, wenn im Energietracker die Anmeldung eingeschaltet ist: **Verbindungen → Schlüssel → API-Schlüssel für Skripte**, Bereich **Lesen**, oder **Lesen und abhaken**, um Punkte aus „Zu tun“ in Home Assistant abzuhaken (Energietracker 3.15.0) (`etk_…`; bis 3.11 unter Einstellungen → Zugriff). Ein mitkopiertes `Bearer ` fällt weg. Später tauschen: **Einstellungen → Geräte & Dienste → Energietracker → ⋮ → Neu konfigurieren**. |
| Zertifikat prüfen | nur bei `https://` mit eigenem Zertifikat ausschalten. |

Die Integration fragt alle 15 Minuten. Ein Eintrag je Installation des
Energietrackers; erkannt wird sie an ihrer `instance_id`, ein zweiter Eintrag
für dieselbe Installation wird abgelehnt.

### Sensoren

Gerät **Energietracker** (eines je Installation):

| Sensor | Wert | Attribute |
|---|---|---|
| Zu tun | Zahl der fälligen Punkte | `overdue` (überfällig oder dringend), `soon` (Termine, die im Vorlauf von „bald fällig“ im Energietracker fällig werden), `next_upcoming` (der nächste Termin), `items` (bis zu 20, je `title`, `date`, `kind`, `severity`) |
| Nächster Punkt | Titel des nächsten fälligen Punkts (überfällig zuerst, dann dringend, dann nach Datum) | `date`, `kind`, `severity` |
| Nächster Punkt fällig | sein Datum | |
| Nächster Termin | Titel des nächsten Termins, der noch nicht fällig ist, auch wenn er weit weg liegt | `date`, `kind`, `severity` |
| Nächster Termin am | sein Datum | |

Ein Gerät je Zähler, benannt nach Verbrauchsart und Zähler („Strom
Hauptzähler“). Beginnt ein Wort im Namen des Zählers schon mit der
Verbrauchsart, trägt das Gerät nur den Namen des Zählers („Hauptzähler Gas“,
nicht „Gas Hauptzähler Gas“). Verbrauch und Prognose zeigen das Symbol der
Verbrauchsart:

| Sensor | Zähler | Wert |
|---|---|---|
| Saldo | mit laufendem Vertrag | Saldo bis heute, in der Währung der Installation |
| Verbrauch seit Jahresbeginn | alle | seit dem 1. Januar, in kWh oder m³ |
| Prognose 12 Monate | alle außer Heizöl und Pellets | in kWh oder m³ |
| Tage seit Ablesung | alle | Tage |
| Bestand | Heizöl und Pellets (3.13.0) | was heute im Tank ist, in der Einheit des Tanks (L oder kg); Attribute `capacity` (in derselben Einheit) und `estimated_from` (der letzte Tag mit bekanntem Bestand: Anfangsbestand, Lieferung „bis voll“ oder Peilstand; ab da ist der Bestand geschätzt) |
| Füllstand | Heizöl und Pellets (3.13.0) | Bestand als Anteil der Kapazität, in % |
| Bereits ausgezahlt | Einspeisung mit laufendem Vertrag (3.13.0) | was der Netzbetreiber für das Abrechnungsjahr ausgezahlt hat, wie an der Saldo-Karte erfasst |
| Noch offen | Einspeisung mit laufendem Vertrag (3.13.0) | Saldo bis heute abzüglich der Auszahlungen |
| Offen bei Abrechnung | Einspeisung mit laufendem Vertrag (3.13.0) | erwarteter Saldo bei Abrechnung abzüglich der Auszahlungen |

Eine Zählergruppe mit Gruppenvertrag (etwa eine Wärmepumpe mit zwei
Tarifzählern) bekommt ein eigenes Gerät mit **Saldo**; ihre Mitglieder haben
keinen. Wer über alle Saldo-Sensoren summiert, zählt jeden Vertrag einmal. Mit
dem Energietracker 3.13.0 bekommt die Gruppe dazu:

| Sensor | Wert |
|---|---|
| Prognose 12 Monate | die nächsten 12 Monate der Gruppe (HT plus NT), in kWh |
| Prognose Kosten 12 Monate | ihre Kosten nach dem Gruppenvertrag, jedes Zählwerk zu seinem Preis, mit Grundpreis, in der Währung der Installation |

Die Mitglieder behalten ihre eigene **Prognose 12 Monate**; wer über
Mitglieder und Gruppe summiert, zählt die Gruppe doppelt.

#### Preise für das Energie-Dashboard

Mit dem Energietracker 3.15.0 bekommt jeder Zähler mit Vertrag seine Preise,
in der Währung der Installation und je Einheit des Verbrauchs, damit Home
Assistant die Kosten im Energie-Dashboard rechnen kann:

| Sensor | Zähler | Wert |
|---|---|---|
| Arbeitspreis | mit Vertrag (nicht die Einspeisung) | Preis je kWh (Gas, Strom, Fernwärme) bzw. je m³ (Wasser: Trinkwasser plus Abwasser), an einem Mitglied eines Gruppenvertrags der Preis des Zählwerks |
| Einspeisevergütung | Einspeisung mit Vertrag | was der Netzbetreiber je kWh zahlt |
| Arbeitspreis je m³ | Gas | Arbeitspreis mal Gasfaktor des Tags, für einen Gaszähler, der m³ zählt |
| Grundpreis je Tag | mit Grundpreis | der Grundpreis des Monats geteilt durch seine Tage (mit Leistungs- und Messpreis, abzüglich der Netzentgelt-Reduzierung nach § 14a Modul 1); bei einem Gruppenvertrag einmal, am Gerät der Gruppe |

Die Preise wechseln genau um Mitternacht (der Grundpreis einige Sekunden
davor), auch bei einem Preiswechsel mitten im Monat. Attribute: `next_change`
und `next_value` (der nächste Wechsel, bis er kommt), `assumed` (der Vertrag
läuft nach seinem Ende weiter), bei Gas `gas_factor`, bei Wasser
`drinking_water_price` und `wastewater_price`.

Unter **Einstellungen → Dashboards → Energie** an der Quelle (Strom aus dem
Netz, Gas, Wasser) **Entität mit aktuellem Preis verwenden** wählen und den
Preis-Sensor des Zählers. Gas: der Sensor, dessen Einheit zu deinem Gaszähler
passt (kWh oder m³). Einspeisung: die Einspeisevergütung bei der Rückgabe ins
Netz. Der Grundpreis kommt in die festen Kosten, ab der Home-Assistant-Version
mit Grundpreis-Funktion. **Grenzen:** Home Assistant rechnet ab der Einrichtung
und ändert frühere Kosten nie; ein spät im Energietracker eingetragener Preis
zählt in Home Assistant erst ab dann. Preise, die sich innerhalb eines Tags
ändern (zeitvariables Netzentgelt, § 14a Modul 3), sind nicht dabei.
Energietracker und Home Assistant brauchen dieselbe Zeitzone und dieselbe
Währung; bei einer anderen Währung bleiben die Preise nicht verfügbar, und ein
Reparaturhinweis sagt es.

#### Auszahlungen der Einspeisung

Bei der Einspeisung bleibt **Saldo** der Anspruch im Abrechnungsjahr (positiv =
der Netzbetreiber schuldet dir Geld). Die drei Sensoren der Auszahlungen
teilen ihn auf: **Bereits ausgezahlt** ist die Summe der im Energietracker
erfassten Auszahlungen für das Abrechnungsjahr (0 bis zur ersten), **Noch
offen** und **Offen bei Abrechnung** sind, was vom Anspruch heute und zur
Abrechnung übrig ist.

#### Saldo

Das Vorzeichen ist das des Energietrackers: positiv = Nachzahlung (bei der
Einspeisung: Auszahlung), negativ = Guthaben. Der **Zustand** ist der Saldo
bis heute, die Tage seit der letzten Ablesung geschätzt, wie „Bis heute
geschätzt“ auf der Saldo-Karte. Die Attribute ergänzen, was die Karte zeigt:

| Attribut | Bedeutung |
|---|---|
| `projected_end_balance_total` | „Erwartet bei Abrechnung“: der erwartete Saldo der nächsten Abrechnung; rechnet eine Abrechnung mehrere Verträge ab (Tarifwechsel beim selben Versorger), ihre Summe |
| `projected_end_range_total` | `[von, bis]`, wenn die Schätzung unsicher ist; die Karte zeigt dann nur diese Spanne, der Wert darüber ist ein einzelner Punkt daraus |
| `projected_end_balance` | der erwartete Saldo nur des laufenden Vertrags |
| `measured_balance` | der Saldo bis zur letzten Ablesung, ohne Schätzung („Saldo am …“) |
| `measured_until` | der Tag dieser Ablesung |

In einer Vorlage: `{{ state_attr('sensor.strom_hauptzahler_saldo', 'projected_end_balance_total') }}`
(die Entitäts-ID unter Einstellungen → Geräte & Dienste → Entitäten prüfen).

#### Gut zu wissen

- Die Zähler-Sensoren sind Auswertungen, keine Zählerstände, deshalb ohne
  Zustandsklasse. Fürs Energie-Dashboard die Zähler aus Home Assistant selbst
  nehmen, mit den Preis-Sensoren der Integration.
- Ein neuer Zähler im Energietracker erscheint nach dem Neuladen der
  Integration. Ein im Energietracker gelöschter Zähler lässt sich danach auf
  seiner Geräteseite löschen.
- Jede neue Art von Punkt in „Zu tun“ zählt mit, ohne Update der Integration.
- Heizöl und Pellets: „Tage seit Ablesung“ bleibt unbekannt, solange nur
  Lieferungen erfasst sind. **Bestand** und **Füllstand** kommen aus dem
  Tankbuch des Energietrackers: Nach der letzten Lieferung „bis voll“ oder dem
  letzten Peilstand ist der Bestand aus dem bisherigen Verbrauch und den
  Heizgradtagen geschätzt.
- Home Assistant 2026.3 zeigt einen negativen Saldo in Kacheln ohne Minus. Der
  Zustand des Sensors behält das Vorzeichen (negativ = Guthaben), und Home
  Assistant 2026.12 zeigt es an.

### Kalender und Aufgabenlisten

Mit dem Energietracker 3.15.0 bekommt das Gerät **Energietracker** dazu:

| Entität | Was sie zeigt |
|---|---|
| Kalender **Fristen und Termine** | Termine, Kündigungsstichtage, Vertragsenden, Preisgarantien und weitere Fristen mit eigenem Datum, 365 Tage voraus, dazu Überfälliges; dieselben Einträge wie das Kalender-Abo des Energietrackers, ohne die Hinweise, die immer auf „heute“ stehen. Erledigtes bleibt mit „✓“ stehen. |
| Kalender **Abschläge** | jeder Abschlag deiner Verträge (Gas, Strom, Wasser, Fernwärme) mit Betrag. Rechnet der Energietracker die Abschläge tagesanteilig (seine Vorgabe), kennt er keinen Tag der Abbuchung: Der Abschlag steht dann am Fälligkeitstag seiner Einstellungen (Vorgabe der 1.) und sagt „Tag angenommen“. |
| Aufgabenliste **Zu tun** | die fälligen Punkte, die du auch im Energietracker abhakst. **Hakst du hier ab, ist der Punkt im Energietracker erledigt**, mit Eintrag im Verlauf. Die Beschreibung sagt, was der Haken heißt: meist „erledigt“, bei manchen Punkten eine Entscheidung (etwa „Du liest am Preiswechsel nicht ab“). Einen Kündigungsstichtag hakt die Integration nur als erledigt ab; ob du gekündigt hast, trägst du im Energietracker ein. Rückgängig geht dort unter **Zu tun → Verlauf**. Anlegen, Umbenennen und Löschen gehen hier nicht. |
| Aufgabenliste **Hinweise** | fällige Punkte, die sich aus den Daten erledigen, etwa eine fällige Ablesung. Ohne Kästchen. |

Mit eingeschalteter Anmeldung braucht das Abhaken einen Schlüssel mit Bereich
**Lesen und abhaken**. Er liest wie **Lesen** und darf sonst nichts ändern.
Mit einem Schlüssel **Lesen** bleibt der Punkt offen, und ein
Reparaturhinweis sagt, wie du den Schlüssel tauschst.

### Diagnose

**Einstellungen → Geräte & Dienste → Energietracker → ⋮ → Diagnose
herunterladen** liefert eine Datei für die Fehlersuche: die Versionen von Home
Assistant, Integration und Energietracker, den letzten Abruf und Fehler, die
Entitäten und den Aufbau der Antworten des Energietrackers. **Ohne Schlüssel
und ohne deine Daten:** Der Schlüssel steht nur als `set` darin, die Adresse
nur als Art (lokaler Name, private oder öffentliche Adresse, Domain), jeder
Text, jede Kennung, jeder Tag und jeder Betrag nur als `<text>`, `<number>`,
`<date>`. Zu sehen bleiben Zählungen, Einheiten, Währung, Arten und
Versionsnummern. So kannst du die Datei an ein Issue hängen.

### Wenn etwas nicht stimmt

| Was du siehst | Warum, und was zu tun ist |
|---|---|
| „Erneute Authentifizierung erforderlich“ (auch unter **Einstellungen → Reparaturen**) | im Energietracker wurde die Anmeldung eingeschaltet oder der Schlüssel widerrufen. Einen Schlüssel mit Bereich **Lesen** eintragen, für die Aufgabenliste **Lesen und abhaken**. |
| Reparaturhinweis „Der Energietracker ist zu alt“ | die Installation läuft mit einer Version vor 3.9.0. Den Energietracker aktualisieren; die Integration versucht es von selbst weiter, der Hinweis verschwindet. |
| Reparaturhinweis „Der Energietracker ist zu alt für Kalender und Aufgabenlisten“ | die Installation läuft mit einer Version vor 3.15.0. Die Sensoren laufen weiter; Kalender und Aufgabenlisten kommen mit dem Update. |
| Reparaturhinweis „Der Schlüssel für den Energietracker darf nur lesen“ | ein Punkt wurde mit einem Schlüssel **Lesen** abgehakt. Im Energietracker einen Schlüssel mit Bereich **Lesen und abhaken** anlegen und unter **Einstellungen → Geräte & Dienste → Energietracker → ⋮ → Neu konfigurieren** eintragen. |
| Abhaken: „Dieser Punkt hat sich im Energietracker inzwischen geändert“ | der Punkt hat ein neues Datum oder wurde im Energietracker erledigt. Die Liste wird neu geladen. |
| Sensoren „nicht verfügbar“ | der Energietracker ist nicht erreichbar. Die Integration fragt beim nächsten Abruf wieder. |
| Reparaturhinweis „Energietracker rechnet in einer anderen Währung“ | Home Assistant prüft die Währung eines Preises nicht, deshalb bleiben die Preis-Sensoren nicht verfügbar. Im Energietracker oder in Home Assistant (Einstellungen → System → Allgemein) dieselbe Währung einstellen. |
| Einrichtung: „Die Antwort kommt nicht vom Energietracker“ | die Adresse führt zu einem anderen Dienst, oder der Pfad fehlt (`/energietracker`). |

### Benachrichtigungen

Fällige Termine, Fristen, Warnungen und neue Dokumente meldet der
Energietracker selbst (**Verbindungen → Benachrichtigungen**; bis 3.11 unter
Einstellungen → Integrationen); dafür braucht es keine Integration. Siehe
[Handbuch, Schritt 6](https://github.com/Bingerminger/energietracker/blob/main/docs/anleitungen/home-assistant.md#schritt-6--benachrichtigungen-an-home-assistant-v390).

### Entfernen

**Einstellungen → Geräte & Dienste → Energietracker → ⋮ → Löschen**, danach
die Integration im Marketplace entfernen (bis Home Assistant 2026.10 in HACS)
oder den Ordner `custom_components/energietracker` löschen und Home Assistant
neu starten.

### Fragen und Fehler

**Fehler und Fragen zur Integration gehören in die
[Issues](https://github.com/Bingerminger/energietracker-integration/issues) hier;**
Ideen für den Energietracker selbst in die
[Discussions](https://github.com/Bingerminger/energietracker/discussions) des
Hauptprojekts.

### Datenschutz

Die Integration spricht nur die Adresse an, die du einträgst. Nichts verlässt
dein Heimnetz, außer diese Adresse liegt außerhalb. Der Schlüssel bleibt in
Home Assistant. Die Integration schreibt eines in den Energietracker: einen
Punkt aus „Zu tun“, den du abhakst.

### Versionen

Die Integration zählt eigene Versionen (SemVer, ab 1.0.0). Sie nutzt nur die
stabilen Schnittstellen `GET /api/summary`, `GET /api/todo`, `GET /api/calendar`
und `POST /api/todo/done` des Energietrackers, die nur wachsen: Ein neues
Release des Energietrackers braucht kein neues Release der Integration.

- **1.3.0:** Preise für das Energie-Dashboard (Energietracker 3.15.0):
  Arbeitspreis je Zähler und Zählwerk, bei Gas auch je m³, Einspeisevergütung
  und Grundpreis je Tag, umgeschaltet genau um Mitternacht; ein
  Reparaturhinweis, wenn der Energietracker in einer anderen Währung rechnet als
  Home Assistant; Kalender „Fristen und Termine“ und „Abschläge“,
  Aufgabenlisten „Zu tun“ (hier abhaken, im Energietracker erledigt) und
  „Hinweise“ (Energietracker 3.15.0); „Diagnose herunterladen“ ohne Schlüssel
  und ohne deine Daten; Reparaturhinweise, wenn der Energietracker zu alt für
  Kalender und Listen ist und wenn der Schlüssel nur lesen darf; den Schlüssel
  tauschst du mit „Neu konfigurieren“; kürzere Kachelnamen im englischen
  Dashboard. Die bisherigen Sensoren bleiben gleich.
- **1.2.0:** Verbrauch und Prognose zeigen das Symbol der Verbrauchsart statt
  überall eines Blitzes; ein Gerät, dessen Zählername die Verbrauchsart schon
  enthält, nennt sie nicht mehr doppelt („Hauptzähler Gas“, nicht „Gas
  Hauptzähler Gas“), solche Geräte bekommen mit dem Update einen neuen Namen;
  ein fertiges Dashboard in `examples/dashboard.yaml`; jedes Release trägt die
  Integration als `energietracker.zip`; eine Kategorie im Marketplace
  (**Energie → Zähler & Überwachung**); die Geräte werden auf dem Weg angelegt,
  den Home Assistant 2026.11 eingeführt hat, bevor der alte Weg in 2026.12
  abgekündigt wird; ein Knopf in diesem README für Marketplace und HACS.
  Sensoren und Werte bleiben gleich, bestehende Installationen behalten ihre
  Entitäts-IDs.
- Frühere Versionen: [Releases](https://github.com/Bingerminger/energietracker-integration/releases).

### Lizenz

GNU Affero General Public License v3.0 oder neuer, wie der Energietracker
selbst ([LICENSE](LICENSE)).
