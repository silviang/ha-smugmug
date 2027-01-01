"""Fit a photo to a 16:9 TV screen."""

from io import BytesIO

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

TV_SIZE = (3840, 2160)

# The background is blurred at a small size, which is fast and looks the same.
_BLUR_SIZE = (480, 270)
_BLUR_RADIUS = 14
_BLUR_BRIGHTNESS = 0.6


def fit_to_tv(content: bytes, *, blur: bool = False) -> bytes:
    """Return the photo as a 3840 x 2160 JPEG.

    Landscape photos are cropped a little to fill the screen. Portrait and
    square photos would lose too much, so they are shown whole, on black or on
    a blurred copy of themselves.
    """
    with Image.open(BytesIO(content)) as opened:
        photo = ImageOps.exif_transpose(opened).convert("RGB")
    if photo.width > photo.height:
        result = ImageOps.fit(photo, TV_SIZE, Image.Resampling.LANCZOS)
    elif blur:
        result = _blurred_background(photo)
        whole = ImageOps.contain(photo, TV_SIZE, Image.Resampling.LANCZOS)
        result.paste(whole, ((TV_SIZE[0] - whole.width) // 2, 0))
    else:
        result = ImageOps.pad(photo, TV_SIZE, Image.Resampling.LANCZOS, color="black")
    output = BytesIO()
    result.save(output, "JPEG", quality=92)
    return output.getvalue()


def _blurred_background(photo: Image.Image) -> Image.Image:
    """Return the photo filling the screen, blurred and a little darker."""
    small = ImageOps.fit(photo, _BLUR_SIZE, Image.Resampling.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(_BLUR_RADIUS))
    small = ImageEnhance.Brightness(small).enhance(_BLUR_BRIGHTNESS)
    return small.resize(TV_SIZE, Image.Resampling.BICUBIC)
