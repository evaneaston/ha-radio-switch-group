"""Pure-Python helpers used by the LabeledGroupTracker.

Kept HA-free so the resolution rules can be unit-tested without a
homeassistant installation. The HA-coupled tracker class itself lives
in wiring.py.
"""

from dataclasses import dataclass
from typing import Protocol


class _LabeledEntity(Protocol):
    entity_id: str
    labels: set[str]


class _EntityRegistryLike(Protocol):
    entities: dict[str, _LabeledEntity]


def resolve_labeled_entities(registry: _EntityRegistryLike, label_id: str) -> set[str]:
    """Return the set of entity_ids in `registry` carrying `label_id`."""
    return {eid for eid, entry in registry.entities.items() if label_id in entry.labels}


def diff_tracked(*, previous: set[str], current: set[str]) -> tuple[set[str], set[str]]:
    """Return (added, removed) for the transition previous → current."""
    return current - previous, previous - current


@dataclass(frozen=True)
class TurnOnEntities:
    entity_ids: tuple[str, ...]


@dataclass(frozen=True)
class TurnOffEntities:
    entity_ids: tuple[str, ...]


@dataclass(frozen=True)
class RaiseInvalidPreferredNotification:
    label_id: str
    preferred_member: str


@dataclass(frozen=True)
class ClearInvalidPreferredNotification:
    label_id: str


Action = (
    TurnOnEntities
    | TurnOffEntities
    | RaiseInvalidPreferredNotification
    | ClearInvalidPreferredNotification
)


def _preferred_is_valid(
    *, preferred_member: str, members: tuple[str, ...], member_states: dict[str, str]
) -> bool:
    return (
        bool(preferred_member)
        and preferred_member in members
        and member_states.get(preferred_member) not in (None, "unavailable", "unknown")
    )


def decide_actions_on_member_change(
    *,
    members: tuple[str, ...],
    member_states: dict[str, str],
    winner: str,
    new_state: str,
    mode: str,
    preferred_member: str,
    label_id: str = "",
) -> tuple[Action, ...]:
    """Decide what to do when a labeled member's state changes."""
    if new_state == "on":
        others = tuple(eid for eid in members if eid != winner)
        return (TurnOffEntities(entity_ids=others),) if others else ()

    # new_state == "off"
    if mode != "force_one_always_on":
        return ()
    any_on = any(s == "on" for s in member_states.values())
    if any_on:
        return ()
    if _preferred_is_valid(
        preferred_member=preferred_member,
        members=members,
        member_states=member_states,
    ):
        return (TurnOnEntities(entity_ids=(preferred_member,)),)
    return (
        RaiseInvalidPreferredNotification(
            label_id=label_id, preferred_member=preferred_member
        ),
    )


def decide_actions_on_reconcile(
    *,
    members: tuple[str, ...],
    member_states: dict[str, str],
    mode: str,
    preferred_member: str,
    label_id: str = "",
) -> tuple[Action, ...]:
    """Decide what to do during a reconcile pass (HA start, periodic, manual)."""
    on_members = tuple(eid for eid in members if member_states.get(eid) == "on")
    on_count = len(on_members)

    if mode == "allow_all_off":
        if on_count > 1:
            return (TurnOffEntities(entity_ids=on_members),)
        return ()

    # force_one_always_on
    valid = _preferred_is_valid(
        preferred_member=preferred_member,
        members=members,
        member_states=member_states,
    )
    if valid:
        actions: list[Action] = [ClearInvalidPreferredNotification(label_id=label_id)]
        if preferred_member not in on_members:
            actions.append(TurnOnEntities(entity_ids=(preferred_member,)))
        off_targets = tuple(eid for eid in on_members if eid != preferred_member)
        if off_targets:
            actions.append(TurnOffEntities(entity_ids=off_targets))
        if len(actions) == 1:  # only the clear-notification, group already healthy
            return ()
        return tuple(actions)

    # force_one with invalid preferred → degrade
    actions = [
        RaiseInvalidPreferredNotification(
            label_id=label_id, preferred_member=preferred_member
        )
    ]
    if on_count > 1:
        actions.append(TurnOffEntities(entity_ids=on_members))
    return tuple(actions)
