# SmugMug for Home Assistant

[![Validate](https://github.com/silviang/ha-smugmug/actions/workflows/validate.yml/badge.svg)](https://github.com/silviang/ha-smugmug/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/silviang/ha-smugmug)](https://github.com/silviang/ha-smugmug/releases)
[![License](https://img.shields.io/github/license/silviang/ha-smugmug)](LICENSE)

Browse your [SmugMug](https://www.smugmug.com/) folders, galleries and photos
under **Media** in Home Assistant, and use them where Home Assistant lets you
pick a picture from Media, such as on a Samsung The Frame TV.

![SmugMug folders and galleries in the Home Assistant media browser](https://raw.githubusercontent.com/silviang/ha-smugmug/main/docs/images/folders.png)

- Shows all your own folders and galleries, including unlisted and private ones.
- Only reads. It cannot change, upload or delete anything on SmugMug.
- Copies nothing. Photos are fetched from SmugMug when you open them.
- Can fit photos to a 16:9 TV screen.
- Supports more than one SmugMug account.

This is a community project. It is not made or endorsed by SmugMug.

**Contents:** [Requirements](#requirements) ·
[Install](#install) ·
[Set up](#set-up) ·
[Use your photos](#use-your-photos) ·
[Options](#options) ·
[Limits](#limits) ·
[Privacy and security](#privacy-and-security) ·
[Troubleshooting](#troubleshooting) ·
[Update or remove](#update-or-remove) ·
[Contribute](#contribute)

## Requirements

- Home Assistant 2026.12 or newer.
- A SmugMug account.
- Your own SmugMug API key and secret. [Set up](#set-up) explains how to get
  them.

## Install

1. In Home Assistant, go to **Settings > Marketplace** and select
   **Add from link**.
2. Enter `silviang/ha-smugmug` and select **Add**.
3. Select **Install**, and restart Home Assistant if it asks you to.

<details>
<summary>Install by hand instead</summary>

1. Download the source code of the
   [latest release](https://github.com/silviang/ha-smugmug/releases/latest).
2. Copy the folder `custom_components/smugmug` into the `custom_components`
   folder of your Home Assistant configuration. Create that folder if you do not
   have it.
3. Restart Home Assistant.

</details>

## Set up

### 1. Get an API key from SmugMug

Sign in to SmugMug and open the
[API key form](https://api.smugmug.com/api/developer/apply).

| Field | What to enter |
|---|---|
| Name | `Home Assistant`, or any name you will recognize |
| Type | **Plug-In** |
| Use | **Non-Commercial**, for use at home |
| Description | For example: "Shows my own photos in Home Assistant at home. Read-only." |

Read the terms and apply. SmugMug then shows a **key** and a **secret**. Keep
them somewhere safe, such as a password manager, and do not share them.

### 2. Connect Home Assistant

1. Go to **Settings > Devices & services**, select **Add integration** and
   choose **SmugMug**.
2. Enter the API key and the secret.
3. Select the **Open SmugMug** link and allow access. SmugMug shows a six-digit
   code.
4. Enter the code in Home Assistant.

![The sign-in step asks for the six-digit code from SmugMug](https://raw.githubusercontent.com/silviang/ha-smugmug/main/docs/images/sign-in.png)

To connect another account, add the integration again with an API key from that
account.

## Use your photos

### Browse

Open **Media > SmugMug**. Folders and galleries appear in the same order as on
your SmugMug site. Select a photo to see it in full.

![A gallery open in the media browser](https://raw.githubusercontent.com/silviang/ha-smugmug/main/docs/images/gallery.png)

### Show a photo on a Samsung The Frame TV

You also need the
[Samsung The Frame](https://github.com/roquerodrigo/ha-samsung-frame)
integration, which is a separate project.

1. In the options of the SmugMug integration, choose one of the two
   [**Fit to a 16:9 TV**](#options) shapes. A TV can refuse to show a photo of
   another shape when you also choose a matte.
2. Go to **Tools > Actions** and choose **Samsung The Frame: Upload artwork**.
3. Pick your TV. Under **Image**, open **SmugMug** and pick a photo.
4. Under **Name**, enter `SmugMug`. Uploads with the same name replace each
   other, so they do not fill up the TV.
5. Select **Perform action**.

### Show a different photo every day

This automation picks a random photo from a list each morning, and only while
the TV shows art:

```yaml
alias: SmugMug photo of the day
triggers:
  - trigger: time
    at: "06:00:00"
conditions:
  - condition: state
    entity_id: switch.the_frame_art_mode
    state: "on"
actions:
  - action: samsung_frame.upload_artwork
    data:
      config_entry_id: YOUR_TV
      name: SmugMug
      image:
        media_content_type: image/jpeg
        media_content_id: >-
          {{ [
            "media-source://smugmug/NICKNAME/image/FIRST-0",
            "media-source://smugmug/NICKNAME/image/SECOND-0",
            "media-source://smugmug/NICKNAME/image/THIRD-0"
          ] | random }}
```

Replace the entity ID, `YOUR_TV` and the three photos with your own. To find the
values, pick your TV and a photo in the **Upload artwork** action as described
above, then switch the editor to YAML mode.

## Options

Go to **Settings > Devices & services > SmugMug** and select **Configure**.

| Shape of the photos | What you get |
|---|---|
| Original shape (default) | The photo as it is, up to 3840 pixels on its longest side. |
| Fit to a 16:9 TV, black background | A JPEG of 3840 × 2160 pixels. Landscape photos are cropped a little to fill the screen. Portrait and square photos are shown whole on black. |
| Fit to a 16:9 TV, blurred background | The same, but portrait and square photos are shown on a blurred, slightly darker copy of themselves. |

The same choice is available as the **Photo shape** selector of your account, so
you can put it on a dashboard or change it in an automation.

Previews in the media browser always keep the shape SmugMug gives them.

## Limits

- Videos are not shown.
- A folder or gallery shows its first 1,000 items.
- New photos and changes can take up to five minutes to appear.
- Photos need an internet connection, because they stay on SmugMug.
- There is no search across galleries. You can filter the gallery you have open.

## Privacy and security

- Home Assistant asks SmugMug for read-only access.
- The key, the secret and the sign-in are stored in the configuration of your
  Home Assistant, like those of other integrations. They are also part of its
  backups.
- Photos travel from SmugMug through your Home Assistant to your browser or TV.
  Home Assistant only gives them to signed-in users and to links it has signed.
- **Every user of your Home Assistant can see the connected galleries,** also
  the private ones.
- The integration contacts SmugMug only. It collects nothing.

## Troubleshooting

| What you see | What to do |
|---|---|
| "SmugMug did not accept this API key and secret" | Copy both again from SmugMug, without spaces. Check that they are not swapped. |
| "SmugMug did not accept the code" | Each link works once. Open the new link in the form and use the new code. |
| "SmugMug did not answer as expected" | SmugMug may have a problem or your internet connection may be down. Try again later. |
| Home Assistant asks you to sign in again | Access was withdrawn or the API key was removed. Select the notice and follow the steps. |
| "This SmugMug account is not connected" | Go to **Settings > Devices & services > SmugMug** and check for an error there. |
| A photo does not open | It may have been deleted, or SmugMug may still be processing it. Wait five minutes and open the gallery again. |
| A gallery or photo is missing | Check [Limits](#limits). Galleries of other people are not shown, even if they share them with you. |

If that does not help:

1. Go to **Settings > Devices & services > SmugMug** and turn on debug logging
   from the menu.
2. Repeat what went wrong, then turn debug logging off. Home Assistant downloads
   the log.
3. [Open an issue](https://github.com/silviang/ha-smugmug/issues/new/choose) and
   include the lines about `smugmug`. **Remove keys, secrets, codes and anything
   private first.**

## Update or remove

**Update:** new versions appear under **Settings > Updates**. Restart Home
Assistant after an update. The [changelog](CHANGELOG.md) lists what changed.

**Remove:**

1. Go to **Settings > Devices & services > SmugMug** and delete the account.
2. Remove the integration in **Settings > Marketplace** and restart.
3. Optional: withdraw access on the **Privacy** tab of your SmugMug site
   settings.

## Contribute

Bug reports, ideas and pull requests are welcome.
[CONTRIBUTING.md](CONTRIBUTING.md) explains how to run and test the integration.

## License

[MIT](LICENSE)
