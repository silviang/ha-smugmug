"""Serve SmugMug pictures to signed-in users of Home Assistant."""

from __future__ import annotations

from functools import partial
from http import HTTPStatus
import logging
import re

from aiohttp.web import HTTPBadGateway, HTTPNotFound, Request, Response

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .api import SmugMugAuthError, SmugMugError, SmugMugNotFoundError
from .const import CONF_PICTURE_SHAPE, DOMAIN, SHAPE_ORIGINAL, SHAPE_TV_BLUR
from .models import SmugMugConfigEntry
from .picture import fit_to_tv

_LOGGER = logging.getLogger(__name__)
_IMAGE_ID = re.compile(r"[A-Za-z0-9]+-\d+")


@callback
def async_get_loaded_entry(
    hass: HomeAssistant, nickname: str
) -> SmugMugConfigEntry | None:
    """Return the account with this nickname if it is connected."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, nickname)
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry


def shows_tv_shape(entry: SmugMugConfigEntry) -> bool:
    """Return whether the photos of this account are fitted to a TV."""
    return entry.options.get(CONF_PICTURE_SHAPE, SHAPE_ORIGINAL) != SHAPE_ORIGINAL


class SmugMugPhotoView(HomeAssistantView):
    """Pass pictures on from SmugMug.

    The browser cannot sign requests, so private photos have to come through
    Home Assistant. Only signed-in users and signed paths get in.
    """

    url = "/api/smugmug/{nickname}/{image_id}/{size}"
    name = "api:smugmug:photo"

    def __init__(self, hass: HomeAssistant) -> None:
        """Store the Home Assistant instance."""
        self._hass = hass

    async def get(
        self, request: Request, nickname: str, image_id: str, size: str
    ) -> Response:
        """Return the preview or the full picture of a photo."""
        entry = async_get_loaded_entry(self._hass, nickname)
        if (
            entry is None
            or size not in ("thumbnail", "photo")
            or not _IMAGE_ID.fullmatch(image_id)
        ):
            raise HTTPNotFound
        client = entry.runtime_data.client
        mime_type = "image/jpeg"
        try:
            if size == "thumbnail":
                url = await client.async_get_thumbnail_url(image_id)
                content = await client.async_download(url)
            else:
                file = await client.async_get_photo_file(image_id)
                content = await client.async_download(file.url)
                mime_type = file.mime_type
                if shows_tv_shape(entry):
                    blur = entry.options[CONF_PICTURE_SHAPE] == SHAPE_TV_BLUR
                    content = await self._hass.async_add_executor_job(
                        partial(fit_to_tv, content, blur=blur)
                    )
                    mime_type = "image/jpeg"
        except SmugMugAuthError as err:
            entry.async_start_reauth(self._hass)
            raise HTTPBadGateway from err
        except SmugMugNotFoundError as err:
            raise HTTPNotFound from err
        except (SmugMugError, OSError) as err:
            _LOGGER.warning("Could not get photo %s from SmugMug: %s", image_id, err)
            raise HTTPBadGateway from err
        return Response(
            body=content,
            status=HTTPStatus.OK,
            content_type=mime_type,
            headers={"Cache-Control": "private, max-age=3600"},
        )
