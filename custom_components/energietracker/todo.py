"""To-do lists (Energietracker 3.15.0, issue #83): "To do" and "Notices".

Both show the due items of "To do" in the app (``GET /api/todo``, the same as the sensor "To do"):

* **To do**: the items the app lets you tick off. Ticking one off here ticks it off in Energietracker
  (``POST /api/todo/done``), with an entry in its history; undo is in the app. The description says what ticking off
  means (for some kinds it is a decision, such as "no reading at the price change"). A key with scope "Read and tick
  off" is needed when sign-in is on; with a read key the item stays open and a repair issue explains it.
* **Notices**: items that clear themselves once the data fit (a reading, a bill). No checkbox.

Nothing else can be changed: no new items, no renaming, no removing, no un-ticking.
"""

from __future__ import annotations

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import CannotConnect, EnergietrackerError, InvalidAuth, ReadOnlyKey, Refused
from .const import DOMAIN
from .coordinator import EnergietrackerConfigEntry, EnergietrackerCoordinator, instance_id, read_only_key_issue_id
from .logic import TODO_LISTS, find_todo_item, refused_key, todo_list_items
from .sensor import EnergietrackerEntity

PARALLEL_UPDATES = 1   # one tick-off at a time


async def async_setup_entry(
    hass: HomeAssistant, entry: EnergietrackerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    instance = instance_id(entry)
    async_add_entities(EnergietrackerTodoList(coordinator, instance, key) for key in TODO_LISTS)


class EnergietrackerTodoList(EnergietrackerEntity, TodoListEntity):
    """``todo_list`` (can be ticked off) or ``notices`` (read only)."""

    def __init__(self, coordinator: EnergietrackerCoordinator, instance: str, key: str) -> None:
        super().__init__(coordinator, instance)
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{instance}_{key}"
        self._attr_device_info = self._installation()
        # The checkbox of Home Assistant's card sends the whole item back (`todo.update_item` with rename, status,
        # description and due_date; frontend 2026.3 and 2026.12). Without the two field features core refuses that call
        # before async_update_todo_item runs; a change of these fields is refused there (todo_read_only).
        self._attr_supported_features = (
            TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
            if TODO_LISTS[key] else TodoListEntityFeature(0)
        )

    @property
    def available(self) -> bool:
        # the fields to tick off come with the calendar (Energietracker 3.15.0)
        return super().available and self.coordinator.data.calendar is not None

    @property
    def todo_items(self) -> list[TodoItem] | None:
        return [
            TodoItem(uid=i["uid"], summary=i["summary"], status=TodoItemStatus.NEEDS_ACTION, due=i["due"], description=i["description"])
            for i in todo_list_items(self.coordinator.data.todo, self._key)
        ]

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Only ticking off: the item as it is, status completed. Anything else is refused with a reason."""
        current = find_todo_item(self.coordinator.data.todo, str(item.uid or ""))
        if current is None:
            await self.coordinator.async_refresh()
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="todo_gone")
        if item.status != TodoItemStatus.COMPLETED:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="todo_undo_in_app")
        if (item.summary or "") != current["summary"] or item.due != current["due"] or (item.description or None) != current["description"]:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="todo_read_only")
        entry = self.coordinator.config_entry
        try:
            await self.coordinator.client.todo_done(current["event_uid"], current["uid"])
        except ReadOnlyKey as err:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                read_only_key_issue_id(entry),
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="read_only_key",
            )
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="read_only_key") from err
        except Refused as err:
            await self.coordinator.async_refresh()
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=refused_key(err.code)) from err
        except InvalidAuth as err:
            entry.async_start_reauth(self.hass)
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_auth") from err
        except CannotConnect as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cannot_connect") from err
        except EnergietrackerError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="invalid_response",
                translation_placeholders={"detail": str(err) or err.__class__.__name__},
            ) from err
        ir.async_delete_issue(self.hass, DOMAIN, read_only_key_issue_id(entry))
        await self.coordinator.async_refresh()
