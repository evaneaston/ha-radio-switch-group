"""Constants for the radio_switch_group integration."""

DOMAIN = "radio_switch_group"
CONF_LABEL = "label"

CONF_MODE = "mode"
CONF_PREFERRED_MEMBER = "preferred_member"
CONF_RECONCILE_INTERVAL_MINUTES = "reconcile_interval_minutes"

MODE_ALLOW_ALL_OFF = "allow_all_off"
MODE_FORCE_ONE_ALWAYS_ON = "force_one_always_on"
MODES = (MODE_ALLOW_ALL_OFF, MODE_FORCE_ONE_ALWAYS_ON)

DEFAULT_MODE = MODE_ALLOW_ALL_OFF
DEFAULT_RECONCILE_INTERVAL_MINUTES = 5

PLATFORMS = ["select", "button"]
