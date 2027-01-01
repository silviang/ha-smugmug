"""Small read-only client for the SmugMug API v2."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
import logging
import time
from typing import Any
from urllib.parse import parse_qs, quote, urlencode

import aiohttp
from oauthlib.oauth1 import Client as OAuth1Client
from yarl import URL

_LOGGER = logging.getLogger(__name__)

API_ORIGIN = "https://api.smugmug.com"
OAUTH_ORIGIN = "https://secure.smugmug.com/services/oauth/1.0a"

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
CACHE_SECONDS = 300
CACHE_ENTRIES = 200
THUMBNAIL_ENTRIES = 10_000
PAGE_SIZE = 100
MAX_ITEMS = 1000
MAX_IMAGE_BYTES = 50 * 1024 * 1024

# The longest side of a 4K screen. SmugMug's own "4K" size is 3840 wide.
MAX_SIDE = 3840

_IMAGE_FIELDS = "FileName,Format,ImageKey,IsVideo,Processing,Serial,ThumbnailUrl,Title"


class SmugMugError(Exception):
    """SmugMug could not be reached or gave an unusable answer."""


class SmugMugAuthError(SmugMugError):
    """SmugMug did not accept the API key or the sign-in."""


class SmugMugNotFoundError(SmugMugError):
    """The folder, gallery or photo does not exist, or is not visible."""


class SmugMugBadRequestError(SmugMugError):
    """SmugMug did not understand the request."""


@dataclass(frozen=True, slots=True)
class Token:
    """An OAuth token with its secret."""

    key: str
    secret: str


@dataclass(frozen=True, slots=True)
class Account:
    """The signed-in SmugMug account."""

    nickname: str
    name: str
    root_node: str


@dataclass(frozen=True, slots=True)
class Node:
    """A folder or a gallery."""

    title: str
    node_id: str | None
    album_key: str | None
    highlight: str | None


@dataclass(frozen=True, slots=True)
class Photo:
    """A photo in a gallery."""

    image_id: str
    title: str
    mime_type: str


@dataclass(frozen=True, slots=True)
class PhotoFile:
    """One downloadable size of a photo."""

    url: str
    mime_type: str


@dataclass(frozen=True, slots=True)
class Listing[T]:
    """The items of a folder or gallery, and how many were left out."""

    items: list[T]
    not_shown: int


def _mime_type(extension: str | None) -> str:
    """Return the type of the files SmugMug serves for a photo format."""
    match (extension or "").lower():
        case "png":
            return "image/png"
        case "gif":
            return "image/gif"
        case _:
            # SmugMug converts every other format, HEIC included, to JPEG.
            return "image/jpeg"


def is_smugmug_url(url: str) -> bool:
    """Return whether a URL is served by SmugMug over HTTPS."""
    parsed = URL(url)
    host = parsed.host or ""
    return parsed.scheme == "https" and (
        host == "smugmug.com" or host.endswith(".smugmug.com")
    )


class SmugMugClient:
    """Read folders, galleries and photos of one SmugMug account."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str,
        api_secret: str,
        token: Token | None = None,
    ) -> None:
        """Store the credentials."""
        self._session = session
        self._api_key = api_key
        self._api_secret = api_secret
        self._token = token
        self._cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._thumbnails: OrderedDict[str, str] = OrderedDict()
        self._use_filters = True

    # ---------------------------------------------------------------- sign-in

    async def async_get_request_token(self) -> Token:
        """Start a sign-in and return the temporary token for it."""
        return await self._async_get_token(
            "getRequestToken",
            OAuth1Client(
                self._api_key, client_secret=self._api_secret, callback_uri="oob"
            ),
        )

    @staticmethod
    def authorize_url(request_token: Token) -> str:
        """Return the SmugMug page where the user approves read-only access."""
        query = urlencode(
            {
                "oauth_token": request_token.key,
                "Access": "Full",
                "Permissions": "Read",
            }
        )
        return f"{OAUTH_ORIGIN}/authorize?{query}"

    async def async_get_access_token(self, request_token: Token, code: str) -> Token:
        """Exchange the code SmugMug showed the user for a lasting token."""
        self._token = await self._async_get_token(
            "getAccessToken",
            OAuth1Client(
                self._api_key,
                client_secret=self._api_secret,
                resource_owner_key=request_token.key,
                resource_owner_secret=request_token.secret,
                verifier=code,
            ),
        )
        return self._token

    async def _async_get_token(self, endpoint: str, signer: OAuth1Client) -> Token:
        url, headers, _ = signer.sign(f"{OAUTH_ORIGIN}/{endpoint}")
        try:
            async with self._session.get(
                URL(url, encoded=True), headers=headers, timeout=REQUEST_TIMEOUT
            ) as response:
                body = await response.text()
                status = response.status
        except (TimeoutError, aiohttp.ClientError) as err:
            raise SmugMugError(type(err).__name__) from err
        if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
            raise SmugMugError(f"HTTP {status}")
        fields = parse_qs(body)
        try:
            return Token(fields["oauth_token"][0], fields["oauth_token_secret"][0])
        except KeyError as err:
            raise SmugMugAuthError(f"HTTP {status}") from err

    # -------------------------------------------------------------------- API

    async def async_get_account(self) -> Account:
        """Return the account that signed in."""
        data = await self._async_get("/api/v2!authuser", {})
        try:
            user = data["Response"]["User"]
            return Account(
                nickname=user["NickName"],
                name=user.get("Name") or user["NickName"],
                root_node=user["Uris"]["Node"]["Uri"].rsplit("/", 1)[-1],
            )
        except (KeyError, TypeError) as err:
            raise SmugMugError("Unexpected account data") from err

    async def async_get_children(self, node_id: str) -> Listing[Node]:
        """Return the folders and galleries in a folder."""

        def parse(item: dict[str, Any], expansions: dict[str, Any]) -> Node | None:
            uris = item.get("Uris") or {}
            highlight = self._remember_thumbnail(
                (expansions.get(_uri(uris, "HighlightImage")) or {}).get("Image")
            )
            title = item.get("Name") or item.get("UrlName") or "?"
            if item.get("Type") == "Album" and (album := _uri(uris, "Album")):
                return Node(title, None, album.rsplit("/", 1)[-1], highlight)
            if item.get("Type") == "Folder" and item.get("NodeID"):
                return Node(title, item["NodeID"], None, highlight)
            return None

        return await self._async_get_list(
            f"/api/v2/node/{node_id}!children",
            "Node",
            {
                "_expand": "HighlightImage",
                "_filter": f"Name,NodeID,Type,UrlName,{_IMAGE_FIELDS}",
                "_filteruri": "Album,HighlightImage",
            },
            parse,
        )

    async def async_get_photos(self, album_key: str) -> Listing[Photo]:
        """Return the photos in a gallery."""

        def parse(item: dict[str, Any], _: dict[str, Any]) -> Photo | None:
            image_id = self._remember_thumbnail(item)
            if image_id is None or item.get("IsVideo") or item.get("Processing"):
                return None
            return Photo(
                image_id,
                item.get("Title") or item.get("FileName") or image_id,
                _mime_type(item.get("Format")),
            )

        return await self._async_get_list(
            f"/api/v2/album/{album_key}!images",
            "AlbumImage",
            {"_filter": _IMAGE_FIELDS, "_filteruri": ""},
            parse,
        )

    async def async_get_node_title(self, node_id: str) -> str:
        """Return the name of a folder."""
        data = await self._async_get(f"/api/v2/node/{node_id}", {})
        return data["Response"].get("Node", {}).get("Name") or "SmugMug"

    async def async_get_album_title(self, album_key: str) -> str:
        """Return the name of a gallery."""
        data = await self._async_get(f"/api/v2/album/{album_key}", {})
        return data["Response"].get("Album", {}).get("Name") or "SmugMug"

    async def async_get_photo_file(self, image_id: str) -> PhotoFile:
        """Return the largest size of a photo that a 4K screen can use."""
        data = await self._async_get(f"/api/v2/image/{image_id}!sizedetails", {})
        details = data["Response"].get("ImageSizeDetails") or {}
        sizes = [
            size
            for name in details.get("UsableSizes") or []
            if (size := details.get(name)) and size.get("Url") and size.get("Width")
        ]
        if not sizes:
            raise SmugMugNotFoundError(f"No picture sizes for {image_id}")
        fitting = [
            size for size in sizes if max(size["Width"], size["Height"]) <= MAX_SIDE
        ]
        best = (
            max(fitting, key=lambda size: size["Width"])
            if fitting
            else min(sizes, key=lambda size: size["Width"])
        )
        return PhotoFile(best["Url"], _mime_type(best.get("Ext")))

    async def async_get_thumbnail_url(self, image_id: str) -> str:
        """Return the address of the small preview of a photo."""
        if url := self._thumbnails.get(image_id):
            return url
        data = await self._async_get(f"/api/v2/image/{image_id}", {})
        image = data["Response"].get("Image")
        if self._remember_thumbnail(image) is None:
            raise SmugMugNotFoundError(f"No preview for {image_id}")
        return image["ThumbnailUrl"]

    def _remember_thumbnail(self, image: dict[str, Any] | None) -> str | None:
        """Keep the preview address of a photo and return the ID of the photo."""
        if not image or not image.get("ImageKey") or not image.get("ThumbnailUrl"):
            return None
        image_id = f"{image['ImageKey']}-{image.get('Serial') or 0}"
        self._thumbnails[image_id] = image["ThumbnailUrl"]
        self._thumbnails.move_to_end(image_id)
        while len(self._thumbnails) > THUMBNAIL_ENTRIES:
            self._thumbnails.popitem(last=False)
        return image_id

    async def _async_get_list[T](
        self,
        path: str,
        locator: str,
        params: dict[str, str],
        parse: Callable[[dict[str, Any], dict[str, Any]], T | None],
    ) -> Listing[T]:
        items: list[T] = []
        start = 1
        while True:
            if not self._use_filters:
                params = {k: v for k, v in params.items() if "_filter" not in k}
            page_params = {**params, "start": str(start), "count": str(PAGE_SIZE)}
            try:
                data = await self._async_get(path, page_params)
            except SmugMugBadRequestError:
                if not self._use_filters:
                    raise
                # The filters only make answers smaller; do without them.
                self._use_filters = False
                continue
            response = data["Response"]
            page = response.get(locator) or []
            expansions = data.get("Expansions") or {}
            items.extend(
                parsed
                for item in page
                if (parsed := parse(item, expansions)) is not None
            )
            total = (response.get("Pages") or {}).get("Total") or 0
            start += len(page)
            if not page or start > total:
                return Listing(items, 0)
            if start > MAX_ITEMS:
                return Listing(items, total - start + 1)

    async def _async_get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        """Return the JSON answer of an API path, kept for a few minutes."""
        query = urlencode(params, quote_via=quote)
        url = f"{API_ORIGIN}{path}" + (f"?{query}" if query else "")
        now = time.monotonic()
        if (cached := self._cache.get(url)) and cached[0] > now:
            return cached[1]
        data = await self._async_fetch_json(url)
        self._cache[url] = (now + CACHE_SECONDS, data)
        self._cache.move_to_end(url)
        while len(self._cache) > CACHE_ENTRIES:
            self._cache.popitem(last=False)
        return data

    async def _async_fetch_json(self, url: str) -> dict[str, Any]:
        signed_url, headers = self._sign(url)
        try:
            async with self._session.get(
                signed_url,
                headers={**headers, "Accept": "application/json"},
                timeout=REQUEST_TIMEOUT,
            ) as response:
                # Only the path: it has no keys or tokens in it.
                _LOGGER.debug("%s: HTTP %s", URL(url).path, response.status)
                if response.status == HTTPStatus.UNAUTHORIZED:
                    raise SmugMugAuthError("HTTP 401")
                if response.status in (HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND):
                    raise SmugMugNotFoundError(f"HTTP {response.status}")
                if response.status == HTTPStatus.BAD_REQUEST:
                    raise SmugMugBadRequestError("HTTP 400")
                if response.status >= HTTPStatus.BAD_REQUEST:
                    raise SmugMugError(f"HTTP {response.status}")
                data = await response.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise SmugMugError(type(err).__name__) from err
        if not isinstance(data, dict) or not isinstance(data.get("Response"), dict):
            raise SmugMugError("Unexpected answer")
        return data

    def _sign(self, url: str) -> tuple[URL, dict[str, str]]:
        signer = OAuth1Client(
            self._api_key,
            client_secret=self._api_secret,
            resource_owner_key=self._token.key if self._token else None,
            resource_owner_secret=self._token.secret if self._token else None,
        )
        signed_url, headers, _ = signer.sign(url)
        return URL(signed_url, encoded=True), headers

    # --------------------------------------------------------------- pictures

    async def async_download(self, url: str) -> bytes:
        """Download a picture.

        Picture addresses normally work on their own. Those of private galleries
        may need the sign-in, so a refused download is repeated with it.
        """
        if not is_smugmug_url(url):
            raise SmugMugError("Picture is not hosted by SmugMug")
        try:
            return await self._async_download(URL(url), {}, allow_redirects=True)
        except SmugMugNotFoundError:
            signed_url, headers = self._sign(str(URL(url)))
            return await self._async_download(
                signed_url, headers, allow_redirects=False
            )

    async def _async_download(
        self, url: URL, headers: dict[str, str], *, allow_redirects: bool
    ) -> bytes:
        content = bytearray()
        try:
            async with (
                asyncio.timeout(60),
                self._session.get(
                    url, headers=headers, allow_redirects=allow_redirects
                ) as response,
            ):
                _LOGGER.debug(
                    "Picture (%s): HTTP %s",
                    "signed" if headers else "not signed",
                    response.status,
                )
                if response.status in (
                    HTTPStatus.UNAUTHORIZED,
                    HTTPStatus.FORBIDDEN,
                    HTTPStatus.NOT_FOUND,
                ):
                    raise SmugMugNotFoundError(f"HTTP {response.status}")
                if response.status != HTTPStatus.OK:
                    raise SmugMugError(f"HTTP {response.status}")
                async for chunk in response.content.iter_chunked(64 * 1024):
                    content.extend(chunk)
                    if len(content) > MAX_IMAGE_BYTES:
                        raise SmugMugError("Picture is too large")
        except (TimeoutError, aiohttp.ClientError) as err:
            raise SmugMugError(type(err).__name__) from err
        return bytes(content)


def _uri(uris: dict[str, Any], name: str) -> str:
    """Return a link of an API object, whichever way SmugMug wrote it."""
    value = uris.get(name)
    if isinstance(value, dict):
        value = value.get("Uri")
    return value if isinstance(value, str) else ""
