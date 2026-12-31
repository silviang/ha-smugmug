"""Show SmugMug folders, galleries and photos under Media."""

from __future__ import annotations

from urllib.parse import quote

from homeassistant.components.media_player import BrowseError, MediaClass
from homeassistant.components.media_source import (
    BrowseMediaSource,
    MediaSource,
    MediaSourceItem,
    PlayMedia,
    Unresolvable,
)
from homeassistant.core import HomeAssistant

from .api import Node, Photo, SmugMugAuthError, SmugMugError
from .const import DOMAIN
from .models import SmugMugConfigEntry
from .view import async_get_loaded_entry, shows_tv_shape


async def async_get_media_source(hass: HomeAssistant) -> MediaSource:
    """Set up the SmugMug media source."""
    return SmugMugMediaSource(hass)


class SmugMugMediaSource(MediaSource):
    """Browse SmugMug.

    Items are identified by ``nickname/node/<id>``, ``nickname/album/<key>`` and
    ``nickname/image/<id>``, so they keep working after a new sign-in.
    """

    name = "SmugMug"

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the media source."""
        super().__init__(DOMAIN)
        self.hass = hass

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        """Return a folder or a gallery."""
        if not item.identifier:
            entries: list[SmugMugConfigEntry] = (
                self.hass.config_entries.async_loaded_entries(DOMAIN)
            )
            if not entries:
                raise BrowseError(
                    translation_domain=DOMAIN, translation_key="not_connected"
                )
            if len(entries) > 1:
                return _directory(
                    None,
                    self.name,
                    [
                        _directory(entry.unique_id, entry.runtime_data.account.name)
                        for entry in entries
                    ],
                )
            # With a single account, open its folders right away.
            return await self._async_browse(entries[0], "", "", None, self.name)

        nickname, _, rest = item.identifier.partition("/")
        kind, _, key = rest.partition("/")
        entry = async_get_loaded_entry(self.hass, nickname)
        if entry is None:
            raise BrowseError(
                translation_domain=DOMAIN, translation_key="not_connected"
            )
        return await self._async_browse(entry, kind, key, item.identifier, None)

    async def _async_browse(
        self,
        entry: SmugMugConfigEntry,
        kind: str,
        key: str,
        identifier: str | None,
        title: str | None,
    ) -> BrowseMediaSource:
        client = entry.runtime_data.client
        nickname = entry.unique_id
        try:
            if kind == "album" and key:
                photos = await client.async_get_photos(key)
                return _directory(
                    identifier,
                    await client.async_get_album_title(key),
                    [_photo(nickname, photo) for photo in photos.items],
                    MediaClass.IMAGE,
                    not_shown=photos.not_shown,
                )
            if kind == "" or (kind == "node" and key):
                account = entry.runtime_data.account
                nodes = await client.async_get_children(key or account.root_node)
                if title is None:
                    title = (
                        await client.async_get_node_title(key) if key else account.name
                    )
                return _directory(
                    identifier,
                    title,
                    [_node(nickname, node) for node in nodes.items],
                    not_shown=nodes.not_shown,
                )
        except SmugMugAuthError as err:
            entry.async_start_reauth(self.hass)
            raise BrowseError(
                translation_domain=DOMAIN, translation_key="sign_in_expired"
            ) from err
        except SmugMugError as err:
            raise BrowseError(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        raise BrowseError(translation_domain=DOMAIN, translation_key="unknown_item")

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        """Return the address of a photo."""
        nickname, _, rest = item.identifier.partition("/")
        kind, _, image_id = rest.partition("/")
        if kind != "image" or not image_id:
            raise Unresolvable(
                translation_domain=DOMAIN, translation_key="unknown_item"
            )
        entry = async_get_loaded_entry(self.hass, nickname)
        if entry is None:
            raise Unresolvable(
                translation_domain=DOMAIN, translation_key="not_connected"
            )
        try:
            file = await entry.runtime_data.client.async_get_photo_file(image_id)
        except SmugMugAuthError as err:
            entry.async_start_reauth(self.hass)
            raise Unresolvable(
                translation_domain=DOMAIN, translation_key="sign_in_expired"
            ) from err
        except SmugMugError as err:
            raise Unresolvable(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        return PlayMedia(
            _picture_path(nickname, image_id, "photo"),
            "image/jpeg" if shows_tv_shape(entry) else file.mime_type,
        )


def _picture_path(nickname: str | None, image_id: str, size: str) -> str:
    return f"/api/smugmug/{quote(nickname or '', safe='')}/{image_id}/{size}"


def _directory(
    identifier: str | None,
    title: str,
    children: list[BrowseMediaSource] | None = None,
    children_media_class: MediaClass = MediaClass.DIRECTORY,
    *,
    thumbnail: str | None = None,
    not_shown: int = 0,
) -> BrowseMediaSource:
    return BrowseMediaSource(
        domain=DOMAIN,
        identifier=identifier,
        media_class=MediaClass.DIRECTORY,
        media_content_type="",
        title=title,
        can_play=False,
        can_expand=True,
        children=children,
        children_media_class=children_media_class,
        thumbnail=thumbnail,
        not_shown=not_shown,
    )


def _node(nickname: str | None, node: Node) -> BrowseMediaSource:
    identifier = (
        f"{nickname}/album/{node.album_key}"
        if node.album_key
        else f"{nickname}/node/{node.node_id}"
    )
    return _directory(
        identifier,
        node.title,
        children_media_class=(
            MediaClass.IMAGE if node.album_key else MediaClass.DIRECTORY
        ),
        thumbnail=(
            _picture_path(nickname, node.highlight, "thumbnail")
            if node.highlight
            else None
        ),
    )


def _photo(nickname: str | None, photo: Photo) -> BrowseMediaSource:
    return BrowseMediaSource(
        domain=DOMAIN,
        identifier=f"{nickname}/image/{photo.image_id}",
        media_class=MediaClass.IMAGE,
        media_content_type=photo.mime_type,
        title=photo.title,
        can_play=True,
        can_expand=False,
        thumbnail=_picture_path(nickname, photo.image_id, "thumbnail"),
    )
