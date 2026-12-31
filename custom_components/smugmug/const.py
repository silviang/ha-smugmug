"""Constants for the SmugMug integration."""

from typing import Final

DOMAIN: Final = "smugmug"

CONF_API_SECRET: Final = "api_secret"
CONF_ACCESS_TOKEN_SECRET: Final = "access_token_secret"

CONF_PICTURE_SHAPE: Final = "picture_shape"
SHAPE_ORIGINAL: Final = "original"
SHAPE_TV: Final = "tv"
SHAPES: Final = [SHAPE_ORIGINAL, SHAPE_TV]

API_KEY_URL: Final = "https://api.smugmug.com/api/developer/apply"
