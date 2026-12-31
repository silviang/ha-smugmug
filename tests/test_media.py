"""Test browsing and showing photos."""

from io import BytesIO

from PIL import Image
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.smugmug.api import SmugMugClient, SmugMugError, is_smugmug_url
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
from homeassistant.core import HomeAssistant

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
    ("options", "size"), [({}, (3840, 2560)), ({"picture_shape": "tv"}, TV_SIZE)]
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


async def test_unload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Stop showing photos of a removed account."""
    assert await hass.config_entries.async_unload(loaded.entry_id)
    with pytest.raises(BrowseError):
        await async_browse_media(hass, ROOT)


def test_fit_to_tv() -> None:
    """Fill the screen with landscape photos, keep portrait photos whole."""
    landscape = Image.open(BytesIO(fit_to_tv(jpeg(1500, 1000))))
    assert landscape.size == TV_SIZE
    assert landscape.getpixel((5, 5))[0] > 200
    portrait = Image.open(BytesIO(fit_to_tv(jpeg(1000, 1500))))
    assert portrait.size == TV_SIZE
    assert portrait.getpixel((5, 5))[0] < 20
    assert portrait.getpixel((1920, 5))[0] > 200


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
