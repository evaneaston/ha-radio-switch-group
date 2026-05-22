"""Radio Switch Group integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PLATFORMS
from .wiring import LabeledGroupTracker


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a Radio Switch Group from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    tracker = LabeledGroupTracker(hass, entry)
    hass.data[DOMAIN][entry.entry_id] = tracker
    await tracker.async_setup()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    tracker: LabeledGroupTracker | None = hass.data[DOMAIN].get(entry.entry_id)
    if tracker is None:
        return
    new_label = (entry.options or entry.data).get("label")
    if new_label and new_label != tracker.label_id:
        # Label changed — update the entry's unique_id and title, then reload
        # so the tracker re-resolves the entity set under the new label.
        hass.config_entries.async_update_entry(
            entry,
            unique_id=new_label,
            title=f"Radio Switch Group: {new_label}",
        )
        await hass.config_entries.async_reload(entry.entry_id)
        return
    await tracker.async_apply_options()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    tracker: LabeledGroupTracker | None = hass.data.get(DOMAIN, {}).pop(
        entry.entry_id, None
    )
    unloaded: bool = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and tracker is not None:
        await tracker.async_unload()
    return unloaded
