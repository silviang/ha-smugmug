# SmugMug for Home Assistant

Browse your [SmugMug](https://www.smugmug.com/) folders, galleries and photos
under **Media** in Home Assistant, and use them anywhere Home Assistant accepts
a picture, such as on a Samsung The Frame TV.

- Shows your own folders and galleries, including unlisted and private ones.
- Only reads. It cannot change, upload or delete anything on SmugMug.
- Always up to date. Nothing is copied; photos are fetched when you open them.
- Can fit photos to a 16:9 TV screen.

This is a community project. It is not made or endorsed by SmugMug.

## Requirements

- Home Assistant 2026.12 or newer.
- A SmugMug account, and a
  [SmugMug API key](https://api.smugmug.com/api/developer/apply) with its secret.

## Installation

1. In Home Assistant, go to **Settings > Marketplace** and select
   **Add from link**.
2. Enter `silviang/ha-smugmug` and select **Add**, then **Install**.
3. Restart Home Assistant if it asks you to.

## Set up

1. Go to **Settings > Devices & services > Add integration** and choose
   **SmugMug**.
2. Enter the API key and secret.
3. Open the SmugMug link in the form and allow access. SmugMug shows a six-digit
   code.
4. Enter the code in Home Assistant.

Your galleries are now under **Media > SmugMug**.

## Options

Select **Configure** on the integration to choose the shape of the photos:

| Shape | What you get |
|---|---|
| Original shape (default) | The photo as it is, up to 3840 pixels on its longest side. |
| Fit to a 16:9 TV | A 3840 × 2160 JPEG. Landscape photos are cropped a little to fill the screen. Portrait and square photos are shown whole on black. |

## Show a photo on a Samsung The Frame TV

With the
[Samsung The Frame](https://github.com/roquerodrigo/ha-samsung-frame)
integration, use its **Upload artwork** action and pick the picture from
**SmugMug**. In YAML:

```yaml
action: samsung_frame.upload_artwork
data:
  config_entry_id: YOUR_TV
  image:
    media_content_id: media-source://smugmug/NICKNAME/image/IMAGE-0
    media_content_type: image/jpeg
  name: SmugMug
```

A fixed `name` replaces the previous picture instead of filling up the TV.

## Good to know

- Videos are not shown.
- A gallery shows its first 1,000 items.
- New photos can take up to five minutes to appear.
- Photos pass through Home Assistant, which only gives them to signed-in users.
- The API key, secret and sign-in are stored in Home Assistant, like those of
  other integrations. To withdraw access, remove it from the apps you allowed in
  your SmugMug account settings.

## Problems

Home Assistant asks you to sign in again when SmugMug no longer accepts the
sign-in. For anything else, open an
[issue](https://github.com/silviang/ha-smugmug/issues). Leave API
keys, secrets and codes out of it.

## Development

```sh
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

The tests run against a stand-in for SmugMug that checks every signature.

## License

[MIT](LICENSE)
