"""Select entity exposing the active member of a radio switch group."""

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .wiring import SIGNAL_GROUP_CHANGED, LabeledGroupTracker

_NONE_OPTION = "none"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    tracker: LabeledGroupTracker = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([RadioSwitchGroupActiveMemberSelect(tracker)])


class RadioSwitchGroupActiveMemberSelect(SelectEntity):  # type: ignore[misc]  # HA SelectEntity is Any without stubs
    _attr_should_poll = False
    _attr_icon = "mdi:radiobox-marked"

    def __init__(self, tracker: LabeledGroupTracker) -> None:
        self._tracker = tracker
        self._attr_unique_id = f"{tracker.entry_id}_active_member"
        self._attr_name = "Active member"
        self._unsub = None

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._tracker.entry_id)},
            name=f"Radio Switch Group: {self._tracker.label_id}",
            manufacturer="radio_switch_group",
        )

    @property
    def options(self) -> list[str]:
        return [_NONE_OPTION, *sorted(self._tracker.tracked_members)]

    @property
    def current_option(self) -> str:
        on_members = sorted(self._tracker.on_members())
        return on_members[0] if on_members else _NONE_OPTION

    async def async_select_option(self, option: str) -> None:
        await self._tracker.async_set_active(None if option == _NONE_OPTION else option)

    async def async_added_to_hass(self) -> None:
        self._unsub = async_dispatcher_connect(
            self.hass,
            SIGNAL_GROUP_CHANGED.format(entry_id=self._tracker.entry_id),
            self._handle_change,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._unsub:
            self._unsub()

    @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
    def _handle_change(self) -> None:
        self.async_write_ha_state()
