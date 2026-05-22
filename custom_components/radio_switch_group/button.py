"""Button entity to manually reconcile a radio switch group."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .wiring import LabeledGroupTracker


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    tracker: LabeledGroupTracker = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([RadioSwitchGroupReconcileButton(tracker)])


class RadioSwitchGroupReconcileButton(ButtonEntity):  # type: ignore[misc]  # HA ButtonEntity is Any without stubs
    _attr_icon = "mdi:autorenew"

    def __init__(self, tracker: LabeledGroupTracker) -> None:
        self._tracker = tracker
        self._attr_unique_id = f"{tracker.entry_id}_reconcile"
        self._attr_name = "Reconcile"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self._tracker.entry_id)})

    async def async_press(self) -> None:
        await self._tracker.async_reconcile()
