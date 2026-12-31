"""Fit a photo to a 16:9 TV screen."""

from io import BytesIO

from PIL import Image, ImageOps

TV_SIZE = (3840, 2160)


def fit_to_tv(content: bytes) -> bytes:
    """Return the photo as a 3840 x 2160 JPEG.

    Landscape photos are cropped a little to fill the screen. Portrait and
    square photos would lose too much, so they are shown whole on black.
    """
    with Image.open(BytesIO(content)) as opened:
        photo = ImageOps.exif_transpose(opened).convert("RGB")
    if photo.width > photo.height:
        result = ImageOps.fit(photo, TV_SIZE, Image.Resampling.LANCZOS)
    else:
        result = ImageOps.pad(photo, TV_SIZE, Image.Resampling.LANCZOS, color="black")
    output = BytesIO()
    result.save(output, "JPEG", quality=92)
    return output.getvalue()
