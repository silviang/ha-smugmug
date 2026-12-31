"""Shared test setup."""

from collections.abc import AsyncGenerator
from unittest.mock import patch

from aiohttp.test_utils import TestServer
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.smugmug.const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .fake_smugmug import ACCESS, KEY, SECRET, FakeSmugMug


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load this integration."""


@pytest.fixture
async def smugmug(socket_enabled: None) -> AsyncGenerator[FakeSmugMug]:
    """Run the stand-in for SmugMug."""
    fake = FakeSmugMug()
    server = TestServer(fake.app)
    await server.start_server()
    fake.origin = str(server.make_url("")).rstrip("/")
    with (
        patch("custom_components.smugmug.api.API_ORIGIN", fake.origin),
        patch("custom_components.smugmug.api.OAUTH_ORIGIN", f"{fake.origin}/oauth"),
        patch("custom_components.smugmug.api.is_smugmug_url", return_value=True),
    ):
        yield fake
    await server.close()


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a connected account."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="silvi",
        title="Silvi's Photos",
        data={
            "api_key": KEY,
            "api_secret": SECRET,
            "access_token": ACCESS[0],
            "access_token_secret": ACCESS[1],
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, smugmug: FakeSmugMug, entry: MockConfigEntry
) -> MockConfigEntry:
    """Return an account that is set up."""
    assert await async_setup_component(hass, "media_source", {})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
