# Radio Switch Group

Make a set of Home Assistant switches behave like radio buttons: **at most
one on at a time**, with an optional "always keep one on" mode.

Membership is driven entirely by a label. Add the label to a switch or
input_boolean and it joins the group; remove the label and it leaves. No
dashboard edits, no per-switch automation rewrites.

## A concrete example

You have three "Now Playing" indicator lights — `switch.now_playing_kitchen`,
`switch.now_playing_office`, `switch.now_playing_bedroom`. You want exactly
one of them lit at any moment to show where music is currently playing.

1. In Home Assistant, create a label called `now_playing` and apply it to
   all three switches.
2. Add this integration and point it at the `now_playing` label, with mode
   **`force_one_always_on`** and `switch.now_playing_kitchen` as the
   preferred fallback.
3. Turning any of the three on automatically turns the other two off.
   Turning off the last on-switch re-activates the kitchen one.

## Install

### HACS (recommended)

1. In HACS, open the menu in the top-right and choose **Custom repositories**.
2. Add `https://github.com/evaneaston/ha-radio-switch-group`, category
   **Integration**.
3. Install **Radio Switch Group** and restart Home Assistant.

### Manual

1. Copy `custom_components/radio_switch_group/` into your Home Assistant
   `config/custom_components/` directory.
2. Restart Home Assistant.

## Set up a group

1. **Settings → Devices & Services → Add Integration**, search for
   **Radio Switch Group**.
2. Pick the label whose entities should form the group.
3. Choose a mode:
   - **`allow_all_off`** (default) — at most one on. Everything-off is
     fine.
   - **`force_one_always_on`** — at most one on, and never zero. If the
     last on-switch is turned off, the **preferred member** is
     re-activated. If the preferred member is missing or unavailable, the
     group degrades to all-off and surfaces a persistent notification.
4. (Optional) Pick a preferred member and a reconcile interval (default
   5 minutes).

Each configured group becomes a device with two entities:

- `select.<group>_active_member` — the currently active labeled member
  (or `none`). Setting the option flips members atomically.
- `button.<group>_reconcile` — manually re-apply the group's invariant.

Both are standard Home Assistant entities — `select.select_option` and
`button.press` work from scripts, voice commands, and automations.

## How reconciliation works

The mutex (turning off the others when one comes on) is the main mechanism
and reacts immediately to any source of change — manual taps, other
automations, hardware events.

On top of that, the integration re-applies the invariant:

- on every Home Assistant restart,
- every N minutes (configurable),
- and any time you press the device's **Reconcile** button.

The periodic reconcile is a safety net rather than the primary mechanism;
in normal operation you shouldn't see it doing anything visible.

## Pairs well with

The [Switch Group Card](https://github.com/evaneaston/ha-switch-group-card)
renders the same labeled group as a vertical list of toggle rows. Use the
card with `show_master_toggle: false` for radio groups — the integration
already enforces single-selection, so a master toggle would be misleading.

## Issues and source

Development happens in the upstream monorepo:
<https://github.com/evaneaston/ha-apps>. Please file issues and PRs there.
