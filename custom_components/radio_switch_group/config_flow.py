"""Config flow for Radio Switch Group."""

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    LabelSelector,
    LabelSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_LABEL,
    CONF_MODE,
    CONF_PREFERRED_MEMBER,
    CONF_RECONCILE_INTERVAL_MINUTES,
    DEFAULT_MODE,
    DEFAULT_RECONCILE_INTERVAL_MINUTES,
    DOMAIN,
    MODES,
)

_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_LABEL): LabelSelector(LabelSelectorConfig()),
        vol.Required(CONF_MODE, default=DEFAULT_MODE): SelectSelector(
            SelectSelectorConfig(
                options=list(MODES),
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="mode",
            )
        ),
        # No default for preferred_member — passing default="" trips
        # EntitySelector's validation ("" is not a valid entity_id) and
        # the form rejects every submit where the user hasn't picked an
        # entity. Letting the key be omitted is the HA-native idiom for
        # "no selection." The integration treats missing / None / "" as
        # equivalent (see LabeledGroupTracker._refresh_options).
        vol.Optional(CONF_PREFERRED_MEMBER): EntitySelector(
            EntitySelectorConfig(domain=["switch", "input_boolean"])
        ),
        vol.Required(
            CONF_RECONCILE_INTERVAL_MINUTES, default=DEFAULT_RECONCILE_INTERVAL_MINUTES
        ): NumberSelector(
            NumberSelectorConfig(min=1, max=60, step=1, mode=NumberSelectorMode.BOX)
        ),
    }
)

_PREFERRED_DOMAINS = {"switch", "input_boolean"}


def _build_options_schema(
    current: dict[str, Any],
    valid_preferred: list[str],
) -> vol.Schema:
    """Build the options-flow schema, with preferred_member filtered to valid_preferred."""
    # Same reason as _DATA_SCHEMA: never pass default="" to an EntitySelector;
    # it rejects "" as not-an-entity-id and the form fails to submit when the
    # user wants no preferred member. Use `description={"suggested_value": ...}`
    # to pre-populate the picker from the saved value without enforcing it.
    preferred_marker_kwargs: dict[str, Any] = {}
    saved_preferred = current.get(CONF_PREFERRED_MEMBER)
    if saved_preferred:
        preferred_marker_kwargs["description"] = {"suggested_value": saved_preferred}

    return vol.Schema(
        {
            vol.Required(
                CONF_LABEL, default=current.get(CONF_LABEL, "")
            ): LabelSelector(LabelSelectorConfig()),
            vol.Required(
                CONF_MODE, default=current.get(CONF_MODE, DEFAULT_MODE)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=list(MODES),
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="mode",
                )
            ),
            vol.Optional(
                CONF_PREFERRED_MEMBER,
                **preferred_marker_kwargs,
            ): EntitySelector(
                EntitySelectorConfig(
                    domain=["switch", "input_boolean"],
                    include_entities=valid_preferred,
                )
            ),
            vol.Required(
                CONF_RECONCILE_INTERVAL_MINUTES,
                default=current.get(
                    CONF_RECONCILE_INTERVAL_MINUTES,
                    DEFAULT_RECONCILE_INTERVAL_MINUTES,
                ),
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=60, step=1, mode=NumberSelectorMode.BOX)
            ),
        }
    )


class RadioSwitchGroupOptionsFlow(OptionsFlow):  # type: ignore[misc]  # HA OptionsFlow is Any without stubs
    """Allow editing label, mode, preferred_member, and reconcile interval after setup."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        # The label used for filtering the preferred-member list. Starts as the
        # currently-saved label; updated to the user's newly-typed label on
        # validation failure so the picker re-filters immediately.
        label_for_filter = current.get(CONF_LABEL, "")

        if user_input is not None:
            new_label = user_input.get(CONF_LABEL, "")

            # Reject if another entry already claims this label.
            if new_label != current.get(CONF_LABEL, ""):
                for entry in self.hass.config_entries.async_entries(DOMAIN):
                    if (
                        entry.entry_id != self.config_entry.entry_id
                        and entry.unique_id == new_label
                    ):
                        errors["base"] = "label_already_configured"
                        break

            if not errors:
                return self.async_create_entry(title="", data=user_input)

            # Validation failed — re-render with the user's input and the new
            # label for preferred-member filtering.
            label_for_filter = new_label
            current = {**current, **user_input}

        # Resolve entities that carry the group's label AND are in the right domain.
        ent_reg = er.async_get(self.hass)
        valid_preferred = sorted(
            eid
            for eid, e in ent_reg.entities.items()
            if label_for_filter in (e.labels or set())
            and eid.split(".", 1)[0] in _PREFERRED_DOMAINS
        )

        schema = _build_options_schema(current, valid_preferred)
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors or {},
        )


class RadioSwitchGroupConfigFlow(ConfigFlow, domain=DOMAIN):  # type: ignore[call-arg, misc]  # HA ConfigFlow uses metaclass magic mypy can't see without stubs
    """User flow asks for a single label ID."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            label_id = user_input[CONF_LABEL]
            await self.async_set_unique_id(label_id)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=f"Radio Switch Group: {label_id}",
                data=user_input,
            )

        return self.async_show_form(
            step_id="user",
            data_schema=_DATA_SCHEMA,
        )

    @staticmethod
    @callback  # type: ignore[untyped-decorator]  # HA's @callback is untyped without stubs
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> RadioSwitchGroupOptionsFlow:
        return RadioSwitchGroupOptionsFlow()
