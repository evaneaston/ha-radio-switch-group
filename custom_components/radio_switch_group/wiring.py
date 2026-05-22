"""HA-coupled tracker for a labeled radio switch group.

Subscribes to labeled-entity state changes and applies mutex / reconcile
decisions directly via HA service calls. Separated from tracker.py so
the pure helpers there remain importable in unit tests without a
homeassistant installation.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)

from .const import (
    CONF_MODE,
    CONF_PREFERRED_MEMBER,
    CONF_RECONCILE_INTERVAL_MINUTES,
    DEFAULT_MODE,
    DEFAULT_RECONCILE_INTERVAL_MINUTES,
)
from .tracker import (
    Action,
    ClearInvalidPreferredNotification,
    RaiseInvalidPreferredNotification,
    TurnOffEntities,
    TurnOnEntities,
    decide_actions_on_member_change,
    decide_actions_on_reconcile,
    diff_tracked,
    resolve_labeled_entities,
)

_LOGGER = logging.getLogger(__name__)

# Dispatcher signal — one per config entry. Entities subscribe to be notified
# whenever the group state changes (after actions are applied).
SIGNAL_GROUP_CHANGED = "radio_switch_group_{entry_id}"

# Events emitted by the entity / label registry. Imported lazily inside
# the class so the unit-test path (which imports just resolve_labeled_entities)
# never needs them.
_REGISTRY_EVENTS = ("entity_registry_updated", "label_registry_updated")


class LabeledGroupTracker:
    """Owns the per-label subscription set and re-resolves on registry change.

    On each tracked-member state transition it calls the pure decision logic
    in tracker.py and applies the returned Actions as HA service calls.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self._entry_id: str = entry.entry_id
        self._label_id: str = (entry.options or entry.data).get("label") or entry.data[
            "label"
        ]
        self._refresh_options()
        self._tracked: set[str] = set()
        self._unsub_state: Callable[[], None] | None = None
        self._unsub_registry: list[Callable[[], None]] = []
        self._unsub_periodic: Callable[[], None] | None = None
        self._unsub_started: Callable[[], None] | None = None

    # ------------------------------------------------------------------
    # Public properties (consumed by Task 5 entities)
    # ------------------------------------------------------------------

    @property
    def entry_id(self) -> str:
        return self._entry_id

    @property
    def label_id(self) -> str:
        return self._label_id

    @property
    def tracked_members(self) -> frozenset[str]:
        return frozenset(self._tracked)

    def on_members(self) -> tuple[str, ...]:
        """Return entity_ids of tracked members whose current state is 'on'."""
        return tuple(
            eid for eid, st in self._snapshot_member_states().items() if st == "on"
        )

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    def _refresh_options(self) -> None:
        cfg = {**self._entry.data, **self._entry.options}
        self._mode: str = cfg.get(CONF_MODE, DEFAULT_MODE)
        self._preferred_member: str = cfg.get(CONF_PREFERRED_MEMBER, "") or ""
        self._reconcile_interval_minutes: int = int(
            cfg.get(CONF_RECONCILE_INTERVAL_MINUTES, DEFAULT_RECONCILE_INTERVAL_MINUTES)
        )

    async def async_apply_options(self) -> None:
        """Re-read entry options; reschedule periodic reconcile if interval changed."""
        old_interval = self._reconcile_interval_minutes
        self._refresh_options()
        if self._reconcile_interval_minutes != old_interval and self._unsub_periodic:
            self._unsub_periodic()
            self._unsub_periodic = async_track_time_interval(
                self._hass,
                self._tick_reconcile,
                timedelta(minutes=self._reconcile_interval_minutes),
            )
        await self.async_reconcile()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def async_setup(self) -> None:
        self._refresh()
        for event_type in _REGISTRY_EVENTS:
            self._unsub_registry.append(
                self._hass.bus.async_listen(event_type, self._on_registry_change)
            )
        # Periodic reconcile
        self._unsub_periodic = async_track_time_interval(
            self._hass,
            self._tick_reconcile,
            timedelta(minutes=self._reconcile_interval_minutes),
        )
        # HA-start reconcile
        if self._hass.is_running:
            self._hass.async_create_task(self.async_reconcile())
        else:

            @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
            def _on_ha_started(_evt: Event) -> None:
                self._hass.async_create_task(self.async_reconcile())

            self._unsub_started = self._hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, _on_ha_started
            )

    async def async_unload(self) -> None:
        if self._unsub_periodic:
            self._unsub_periodic()
            self._unsub_periodic = None
        if self._unsub_started:
            self._unsub_started()
            self._unsub_started = None
        if self._unsub_state:
            self._unsub_state()
            self._unsub_state = None
        for unsub in self._unsub_registry:
            unsub()
        self._unsub_registry.clear()
        self._tracked.clear()

    # ------------------------------------------------------------------
    # State-change handler
    # ------------------------------------------------------------------

    @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
    def _on_member_change(self, event: Event) -> None:
        eid = event.data["entity_id"]
        new = event.data.get("new_state")
        new_state = new.state if new else "off"
        member_states = self._snapshot_member_states()
        actions = decide_actions_on_member_change(
            members=tuple(sorted(self._tracked)),
            member_states=member_states,
            winner=eid,
            new_state=new_state,
            mode=self._mode,
            preferred_member=self._preferred_member,
            label_id=self._label_id,
        )
        self._hass.async_create_task(self._apply_actions(actions))

    # ------------------------------------------------------------------
    # Reconcile
    # ------------------------------------------------------------------

    async def async_reconcile(self) -> None:
        """Re-apply the group's invariant (called on HA start, periodic, manual)."""
        member_states = self._snapshot_member_states()
        actions = decide_actions_on_reconcile(
            members=tuple(sorted(self._tracked)),
            member_states=member_states,
            mode=self._mode,
            preferred_member=self._preferred_member,
            label_id=self._label_id,
        )
        await self._apply_actions(actions)

    @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
    def _tick_reconcile(self, _now: datetime) -> None:
        self._hass.async_create_task(self.async_reconcile())

    # ------------------------------------------------------------------
    # set_active (called by Task 5 select entity)
    # ------------------------------------------------------------------

    async def async_set_active(self, target: str | None) -> None:
        """Turn `target` on and all others off.

        If `target` is None, turn all off (allow_all_off) or fall back to
        reconcile (force_one_always_on).
        """
        if target is None:
            if self._mode == "allow_all_off":
                on = list(self._tracked)
                if on:
                    await self._hass.services.async_call(
                        "homeassistant", "turn_off", {"entity_id": on}
                    )
                    async_dispatcher_send(
                        self._hass, SIGNAL_GROUP_CHANGED.format(entry_id=self._entry_id)
                    )
            else:
                await self.async_reconcile()
            return
        # Turn target on; turn others off
        others = [eid for eid in self._tracked if eid != target]
        await self._hass.services.async_call(
            "homeassistant", "turn_on", {"entity_id": [target]}
        )
        if others:
            await self._hass.services.async_call(
                "homeassistant", "turn_off", {"entity_id": others}
            )
        async_dispatcher_send(
            self._hass, SIGNAL_GROUP_CHANGED.format(entry_id=self._entry_id)
        )

    # ------------------------------------------------------------------
    # Registry change
    # ------------------------------------------------------------------

    @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
    def _on_registry_change(self, _event: Event) -> None:
        self._refresh()

    @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
    def _refresh(self) -> None:
        registry = er.async_get(self._hass)
        new_set = resolve_labeled_entities(registry, self._label_id)
        if new_set == self._tracked:
            return
        added, removed = diff_tracked(previous=self._tracked, current=new_set)
        _LOGGER.debug(
            "radio_switch_group[%s] tracked-set change: +%s -%s",
            self._label_id,
            sorted(added),
            sorted(removed),
        )
        self._tracked = new_set
        if self._unsub_state:
            self._unsub_state()
            self._unsub_state = None
        if new_set:
            self._unsub_state = async_track_state_change_event(
                self._hass, list(new_set), self._on_member_change
            )

    # ------------------------------------------------------------------
    # Action executor
    # ------------------------------------------------------------------

    def _snapshot_member_states(self) -> dict[str, str]:
        """Return {entity_id -> current state} for every tracked member.

        Defaults to 'off' if the entity has no state yet.
        """
        snapshot: dict[str, str] = {}
        for eid in self._tracked:
            st = self._hass.states.get(eid)
            snapshot[eid] = st.state if st else "off"
        return snapshot

    async def _apply_actions(self, actions: tuple[Action, ...]) -> None:
        if not actions:
            return
        for action in actions:
            if isinstance(action, TurnOnEntities):
                if action.entity_ids:
                    await self._hass.services.async_call(
                        "homeassistant",
                        "turn_on",
                        {"entity_id": list(action.entity_ids)},
                    )
            elif isinstance(action, TurnOffEntities):
                if action.entity_ids:
                    await self._hass.services.async_call(
                        "homeassistant",
                        "turn_off",
                        {"entity_id": list(action.entity_ids)},
                    )
            elif isinstance(action, RaiseInvalidPreferredNotification):
                await self._hass.services.async_call(
                    "persistent_notification",
                    "create",
                    {
                        "notification_id": (
                            f"radio_switch_group_{action.label_id}_preferred_invalid"
                        ),
                        "title": (
                            f"Radio Switch Group '{action.label_id}': preferred member invalid"
                        ),
                        "message": (
                            f"The preferred member '{action.preferred_member}' is no longer in "
                            f"the '{action.label_id}' label set or is unavailable. The group has "
                            f"degraded to allow_all_off behavior until the preferred member is "
                            f"reconfigured."
                        ),
                    },
                )
            elif isinstance(action, ClearInvalidPreferredNotification):
                await self._hass.services.async_call(
                    "persistent_notification",
                    "dismiss",
                    {
                        "notification_id": (
                            f"radio_switch_group_{action.label_id}_preferred_invalid"
                        )
                    },
                )
        async_dispatcher_send(
            self._hass, SIGNAL_GROUP_CHANGED.format(entry_id=self._entry_id)
        )
