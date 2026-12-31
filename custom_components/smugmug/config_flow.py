"""Connect a SmugMug account."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_API_KEY, CONF_CODE
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import SmugMugAuthError, SmugMugClient, SmugMugError, Token
from .const import (
    API_KEY_URL,
    CONF_ACCESS_TOKEN_SECRET,
    CONF_API_SECRET,
    CONF_PICTURE_SHAPE,
    DOMAIN,
    SHAPE_ORIGINAL,
    SHAPES,
)

KEY_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): TextSelector(),
        vol.Required(CONF_API_SECRET): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)
CODE_SCHEMA = vol.Schema({vol.Required(CONF_CODE): TextSelector()})


class SmugMugConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the API key, then for the code SmugMug shows."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._keys: dict[str, str] = {}
        self._client: SmugMugClient | None = None
        self._request_token: Token | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SmugMugOptionsFlow:
        """Return the options flow."""
        return SmugMugOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API key and its secret."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._keys = {key: value.strip() for key, value in user_input.items()}
            error = await self._async_start_sign_in()
            if error is None:
                return await self.async_step_authorize()
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                KEY_SCHEMA,
                {CONF_API_KEY: self._keys.get(CONF_API_KEY)} if self._keys else None,
            ),
            errors=errors,
            description_placeholders={"api_key_url": API_KEY_URL},
        )

    async def async_step_authorize(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the code SmugMug shows after the user approves access."""
        assert self._client is not None
        assert self._request_token is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                token = await self._client.async_get_access_token(
                    self._request_token, user_input[CONF_CODE].strip()
                )
                account = await self._client.async_get_account()
            except SmugMugAuthError:
                # SmugMug accepts a link only once, so offer a new one.
                errors["base"] = await self._async_start_sign_in() or "invalid_code"
            except SmugMugError:
                errors["base"] = await self._async_start_sign_in() or "cannot_connect"
            else:
                data = {
                    **self._keys,
                    CONF_ACCESS_TOKEN: token.key,
                    CONF_ACCESS_TOKEN_SECRET: token.secret,
                }
                await self.async_set_unique_id(account.nickname)
                if self.source == SOURCE_REAUTH:
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data=data
                    )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=account.name, data=data)
        return self.async_show_form(
            step_id="authorize",
            data_schema=CODE_SCHEMA,
            errors=errors,
            description_placeholders={
                "authorize_url": SmugMugClient.authorize_url(self._request_token)
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Sign in again when SmugMug no longer accepts the old sign-in."""
        return await self.async_step_user()

    async def _async_start_sign_in(self) -> str | None:
        """Get a new sign-in link, or return why that was not possible."""
        client = SmugMugClient(
            async_get_clientsession(self.hass),
            self._keys[CONF_API_KEY],
            self._keys[CONF_API_SECRET],
        )
        try:
            self._request_token = await client.async_get_request_token()
        except SmugMugAuthError:
            return "invalid_auth"
        except SmugMugError:
            return "cannot_connect"
        self._client = client
        return None


class SmugMugOptionsFlow(OptionsFlow):
    """Choose how photos are delivered."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the shape of the photos."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_PICTURE_SHAPE,
                        default=self.config_entry.options.get(
                            CONF_PICTURE_SHAPE, SHAPE_ORIGINAL
                        ),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=SHAPES,
                            translation_key=CONF_PICTURE_SHAPE,
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )
