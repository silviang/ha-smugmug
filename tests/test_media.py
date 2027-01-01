"""Test browsing and showing photos."""

from io import BytesIO
from pathlib import Path
import re
from unittest.mock import patch

from PIL import Image
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.typing import ClientSessionGenerator
import yaml

from custom_components.smugmug.api import SmugMugClient, SmugMugError, is_smugmug_url
from custom_components.smugmug.const import DOMAIN
from custom_components.smugmug.picture import TV_SIZE, fit_to_tv
from homeassistant.components.media_player import BrowseError
from homeassistant.components.media_player.browse_media import (
    async_process_play_media_url,
)
from homeassistant.components.media_source import (
    Unresolvable,
    async_browse_media,
    async_resolve_media,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.setup import async_setup_component

from .fake_smugmug import FakeSmugMug, jpeg

ROOT = "media-source://smugmug"


async def test_browse(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Open the account, a folder and a gallery."""
    root = await async_browse_media(hass, ROOT)
    assert root.title == "SmugMug"
    assert [child.title for child in root.children] == ["Travel", "Private gallery"]
    assert root.children[1].thumbnail == "/api/smugmug/silvi/img1-0/thumbnail"

    folder = await async_browse_media(hass, root.children[0].media_content_id)
    assert folder.title == "Travel"
    assert folder.children == []

    gallery = await async_browse_media(hass, root.children[1].media_content_id)
    assert gallery.title == "Private gallery"
    # The third item is a video.
    assert [photo.title for photo in gallery.children] == ["IMG_1.HEIC", "Photo 2"]
    assert gallery.children[0].can_play
    assert gallery.children[0].media_content_type == "image/jpeg"


async def test_large_gallery(
    hass: HomeAssistant, smugmug: FakeSmugMug, loaded: MockConfigEntry
) -> None:
    """Read all pages up to the limit, and only once."""
    smugmug.photo_count = 1250
    smugmug.reject_filters = True
    gallery = await async_browse_media(hass, f"{ROOT}/silvi/album/alb1")
    assert len(gallery.children) == 999  # one of the first 1000 is a video
    assert gallery.not_shown == 250
    count = len(smugmug.requests)
    await async_browse_media(hass, f"{ROOT}/silvi/album/alb1")
    assert len(smugmug.requests) == count


@pytest.mark.parametrize(
    ("options", "size"),
    [
        ({}, (3840, 2560)),
        ({"picture_shape": "tv"}, TV_SIZE),
        ({"picture_shape": "tv_blur"}, TV_SIZE),
    ],
)
async def test_show_photo(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded: MockConfigEntry,
    options: dict[str, str],
    size: tuple[int, int],
) -> None:
    """Download a photo the way the Samsung The Frame integration does."""
    hass.config_entries.async_update_entry(loaded, options=options)
    media = await async_resolve_media(hass, f"{ROOT}/silvi/image/img1-0", None)
    assert media.mime_type == "image/jpeg"

    client = await hass_client_no_auth()
    assert (await client.get(media.url)).status == 401

    signed = async_process_play_media_url(hass, media.url, allow_relative_url=True)
    response = await client.get(signed)
    assert response.status == 200
    content = await response.read()
    assert content.startswith(b"\xff\xd8\xff")
    assert Image.open(BytesIO(content)).size == size


async def test_view_rejects(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, loaded: MockConfigEntry
) -> None:
    """Serve previews, and nothing that is not a photo."""
    client = await hass_client()
    base = "/api/smugmug/silvi"
    assert (await client.get(f"{base}/img1-0/thumbnail")).status == 200
    for path in ("img1-0/other", "gone-0/photo", "a..b-0/photo", "img1/photo"):
        assert (await client.get(f"{base}/{path}")).status == 404
    assert (await client.get("/api/smugmug/other/img1-0/photo")).status == 404


async def test_errors(
    hass: HomeAssistant, smugmug: FakeSmugMug, loaded: MockConfigEntry
) -> None:
    """Explain what cannot be opened."""
    for item in ("silvi/album/gone", "silvi/what/x", "other/album/alb1", "silvi/album"):
        with pytest.raises(BrowseError):
            await async_browse_media(hass, f"{ROOT}/{item}")
    for item in ("silvi/image/gone-0", "silvi/album/alb1", "other/image/img1-0"):
        with pytest.raises(Unresolvable):
            await async_resolve_media(hass, f"{ROOT}/{item}", None)

    smugmug.token_ok = False
    with pytest.raises(BrowseError):
        await async_browse_media(hass, f"{ROOT}/silvi/node/fold1")
    await hass.async_block_till_done()
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_smugmug_down(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    smugmug: FakeSmugMug,
    loaded: MockConfigEntry,
) -> None:
    """Report problems of SmugMug without asking to sign in again."""
    client = await hass_client()
    smugmug.broken = True
    with pytest.raises(BrowseError, match="HTTP 500"):
        await async_browse_media(hass, f"{ROOT}/silvi/album/alb1")
    with pytest.raises(Unresolvable, match="HTTP 500"):
        await async_resolve_media(hass, f"{ROOT}/silvi/image/img1-0", None)
    response = await client.get("/api/smugmug/silvi/img1-0/photo")
    assert response.status == 502
    assert not hass.config_entries.flow.async_progress()


async def test_starts_without_smugmug(
    hass: HomeAssistant, smugmug: FakeSmugMug, entry: MockConfigEntry
) -> None:
    """Try again later when SmugMug has problems while Home Assistant starts."""
    smugmug.broken = True
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_access_withdrawn(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    smugmug: FakeSmugMug,
    loaded: MockConfigEntry,
) -> None:
    """Ask once to sign in again, however many pictures are refused."""
    client = await hass_client()
    smugmug.token_ok = False
    with pytest.raises(Unresolvable):
        await async_resolve_media(hass, f"{ROOT}/silvi/image/img1-0", None)
    for size in ("photo", "thumbnail"):
        response = await client.get(f"/api/smugmug/silvi/img1-0/{size}")
        assert response.status == 502
    await hass.async_block_till_done()
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_two_accounts(
    hass: HomeAssistant, smugmug: FakeSmugMug, loaded: MockConfigEntry
) -> None:
    """Choose the account first when there is more than one."""
    smugmug.nickname = "emma"
    second = MockConfigEntry(domain=DOMAIN, unique_id="emma", data=dict(loaded.data))
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    root = await async_browse_media(hass, ROOT)
    assert [child.media_content_id for child in root.children] == [
        f"{ROOT}/silvi",
        f"{ROOT}/emma",
    ]
    account = await async_browse_media(hass, f"{ROOT}/emma")
    assert account.children[1].media_content_id == f"{ROOT}/emma/album/alb1"


async def test_picture_too_large(smugmug: FakeSmugMug, hass: HomeAssistant) -> None:
    """Give up on pictures that would fill the memory."""
    client = SmugMugClient(async_get_clientsession(hass), "a", "b")
    with (
        patch("custom_components.smugmug.api.MAX_IMAGE_BYTES", 1024),
        pytest.raises(SmugMugError, match="too large"),
    ):
        await client.async_download(f"{smugmug.origin}/pictures/huge.jpg")


async def test_readme_automation(hass: HomeAssistant) -> None:
    """Run the example automation from the README."""
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    [example] = re.findall(r"```yaml\n(alias: .*?)```", readme, re.DOTALL)
    calls = async_mock_service(hass, "samsung_frame", "upload_artwork")
    hass.states.async_set("switch.the_frame_art_mode", "on")
    assert await async_setup_component(
        hass, "automation", {"automation": yaml.safe_load(example)}
    )
    await hass.async_block_till_done()
    [automation] = hass.states.async_entity_ids("automation")
    await hass.services.async_call(
        "automation", "trigger", {"entity_id": automation}, blocking=True
    )
    await hass.async_block_till_done()
    [call] = calls
    assert call.data["name"] == "SmugMug"
    assert call.data["image"]["media_content_id"].startswith(f"{ROOT}/")
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": automation}, blocking=True
    )


async def test_unload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Stop showing photos of a removed account."""
    assert await hass.config_entries.async_unload(loaded.entry_id)
    with pytest.raises(BrowseError):
        await async_browse_media(hass, ROOT)


async def test_photo_shape_select(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Choose the shape with the selector, and follow the options."""
    [select] = hass.states.async_entity_ids("select")
    assert hass.states.get(select).state == "original"
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": select, "option": "tv_blur"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert loaded.options == {"picture_shape": "tv_blur"}
    assert hass.states.get(select).state == "tv_blur"
    hass.config_entries.async_update_entry(loaded, options={"picture_shape": "tv"})
    await hass.async_block_till_done()
    assert hass.states.get(select).state == "tv"


def test_fit_to_tv() -> None:
    """Fill the screen with landscape photos, keep portrait photos whole."""
    landscape = Image.open(BytesIO(fit_to_tv(jpeg(1500, 1000))))
    assert landscape.size == TV_SIZE
    assert landscape.getpixel((5, 5))[0] > 200
    portrait = Image.open(BytesIO(fit_to_tv(jpeg(1000, 1500))))
    assert portrait.size == TV_SIZE
    assert portrait.getpixel((5, 5))[0] < 20
    assert portrait.getpixel((1920, 5))[0] > 200


@pytest.mark.parametrize(("width", "height"), [(1000, 1500), (1000, 1000)])
def test_fit_to_tv_blurred(width: int, height: int) -> None:
    """Put photos that are not landscape on a darker copy of themselves."""
    photo = jpeg(width, height)
    fitted = Image.open(BytesIO(fit_to_tv(photo, blur=True)))
    assert fitted.size == TV_SIZE
    whole = fitted.getpixel((1920, 1080))[0]
    assert whole > 200
    for x in (5, 3834):
        assert 50 < fitted.getpixel((x, 1080))[0] < whole - 50
    landscape = jpeg(1500, 1000)
    assert fit_to_tv(landscape, blur=True) == fit_to_tv(landscape)


async def test_only_smugmug_hosts() -> None:
    """Never download from anywhere else."""
    assert is_smugmug_url("https://photos.smugmug.com/a.jpg")
    for url in (
        "http://photos.smugmug.com/a.jpg",
        "https://smugmug.com.example.org/a.jpg",
        "https://notsmugmug.com/a.jpg",
        "http://10.0.0.1/a.jpg",
    ):
        assert not is_smugmug_url(url)
        with pytest.raises(SmugMugError):
            await SmugMugClient(None, "a", "b").async_download(url)
