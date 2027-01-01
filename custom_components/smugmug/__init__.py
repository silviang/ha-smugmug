"""Browse the photos of a SmugMug account in Home Assistant."""

from __future__ import annotations

from homeassistant.const import CONF_ACCESS_TOKEN, CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import SmugMugAuthError, SmugMugClient, SmugMugError, Token
from .const import CONF_ACCESS_TOKEN_SECRET, CONF_API_SECRET, DOMAIN
from .models import SmugMugConfigEntry, SmugMugData
from .view import SmugMugPhotoView

PLATFORMS = [Platform.SELECT]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the view that serves the pictures."""
    hass.http.register_view(SmugMugPhotoView(hass))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SmugMugConfigEntry) -> bool:
    """Connect to a SmugMug account."""
    client = SmugMugClient(
        async_get_clientsession(hass),
        entry.data[CONF_API_KEY],
        entry.data[CONF_API_SECRET],
        Token(entry.data[CONF_ACCESS_TOKEN], entry.data[CONF_ACCESS_TOKEN_SECRET]),
    )
    try:
        account = await client.async_get_account()
    except SmugMugAuthError as err:
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="sign_in_expired"
        ) from err
    except SmugMugError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err
    entry.runtime_data = SmugMugData(client, account)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmugMugConfigEntry) -> bool:
    """Disconnect from a SmugMug account."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
