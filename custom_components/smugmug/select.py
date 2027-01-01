"""Choose the shape of the photos from a dashboard or an automation."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_PICTURE_SHAPE, DOMAIN, SHAPE_ORIGINAL, SHAPES
from .models import SmugMugConfigEntry

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmugMugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the selector of an account."""
    async_add_entities([SmugMugPhotoShapeSelect(entry)])


class SmugMugPhotoShapeSelect(SelectEntity):
    """The same choice as in the options of the integration."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_has_entity_name = True
    _attr_options = SHAPES
    _attr_should_poll = False
    _attr_translation_key = "photo_shape"

    def __init__(self, entry: SmugMugConfigEntry) -> None:
        """Initialize the selector."""
        self._entry = entry
        self._attr_unique_id = f"{entry.unique_id}_photo_shape"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, str(entry.unique_id))},
            manufacturer="SmugMug",
            name=f"SmugMug {entry.runtime_data.account.name}",
        )

    @property
    def current_option(self) -> str:
        """Return the shape that is set in the options."""
        shape: str = self._entry.options.get(CONF_PICTURE_SHAPE, SHAPE_ORIGINAL)
        return shape

    async def async_added_to_hass(self) -> None:
        """Follow changes made in the options."""
        self.async_on_remove(self._entry.add_update_listener(self._async_updated))

    async def async_select_option(self, option: str) -> None:
        """Store the shape in the options."""
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_PICTURE_SHAPE: option}
        )

    async def _async_updated(
        self, hass: HomeAssistant, entry: SmugMugConfigEntry
    ) -> None:
        """Show the new choice."""
        self.async_write_ha_state()
