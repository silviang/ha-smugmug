"""What the integration keeps for each account."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .api import Account, SmugMugClient

type SmugMugConfigEntry = ConfigEntry[SmugMugData]


@dataclass(frozen=True, slots=True)
class SmugMugData:
    """The connection to one SmugMug account."""

    client: SmugMugClient
    account: Account
