"""Test connecting an account."""

from pytest_homeassistant.common import MockConfigEntry

from custom_components.smugmug.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .fake_smugmug import ACCESS, CODE, KEY, SECRET, FakeSmugMug

KEYS = {"api_key": f" {KEY} ", "api_secret": SECRET}


async def _start(hass: HomeAssistant, keys: dict[str, str]):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(result["flow_id"], keys)


async def test_sign_in(hass: HomeAssistant, smugmug: FakeSmugMug) -> None:
    """Connect an account, with one mistyped code on the way."""
    result = await _start(hass, KEYS)
    assert result["step_id"] == "authorize"
    url = result["description_placeholders"]["authorize_url"]
    assert "oauth_token=request-token" in url
    assert "Permissions=Read" in url

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": "000000"}
    )
    assert result["errors"] == {"base": "invalid_code"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": CODE}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Silvi's Photos"
    assert result["result"].unique_id == "silvi"
    assert result["data"]["access_token"] == ACCESS[0]


async def test_wrong_key(hass: HomeAssistant, smugmug: FakeSmugMug) -> None:
    """Say so when SmugMug refuses the key."""
    result = await _start(hass, {**KEYS, "api_secret": "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_connected_twice(
    hass: HomeAssistant, smugmug: FakeSmugMug, loaded: MockConfigEntry
) -> None:
    """Refuse to connect the same account again."""
    result = await _start(hass, KEYS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": CODE}
    )
    assert result["reason"] == "already_configured"


async def test_sign_in_again(
    hass: HomeAssistant, smugmug: FakeSmugMug, entry: MockConfigEntry
) -> None:
    """Ask to sign in again when SmugMug revokes access."""
    smugmug.token_ok = False
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"

    smugmug.token_ok = True
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], KEYS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": CODE}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"


async def test_sign_in_to_other_account(
    hass: HomeAssistant, smugmug: FakeSmugMug, loaded: MockConfigEntry
) -> None:
    """Keep the connected account when someone else signs in."""
    loaded.async_start_reauth(hass)
    await hass.async_block_till_done()
    [flow] = hass.config_entries.flow.async_progress()
    smugmug.nickname = "someone-else"
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], KEYS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": CODE}
    )
    assert result["reason"] == "wrong_account"


async def test_smugmug_down(hass: HomeAssistant, smugmug: FakeSmugMug) -> None:
    """Let the user try again when SmugMug has problems."""
    smugmug.broken = True
    result = await _start(hass, KEYS)
    assert result["errors"] == {"base": "cannot_connect"}

    smugmug.broken = False
    result = await hass.config_entries.flow.async_configure(result["flow_id"], KEYS)
    assert result["step_id"] == "authorize"
    smugmug.broken = True
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": CODE}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    smugmug.broken = False
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"code": CODE}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Choose the TV shape."""
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"picture_shape": "tv_blur"}
    )
    assert loaded.options == {"picture_shape": "tv_blur"}
