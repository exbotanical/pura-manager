from io import BytesIO

import pytest
from PIL import Image

from pura_manager.config.model import TransformSettings
from pura_manager.devices.shanling_m0_pura import ShanlingM0Pura
from pura_manager.transform.art import ArtPolicy, image_size
from tests.transform.media import jpeg

POLICY = ArtPolicy(
    TransformSettings(art_max_px=1000, art_jpeg_quality=90),
    ShanlingM0Pura.converted_art_modes,
)


def _png(size: tuple[int, int]) -> bytes:
    output = BytesIO()
    Image.new("RGB", size).save(output, "PNG")
    return output.getvalue()


@pytest.mark.parametrize(
    ("data", "needed"),
    [
        (jpeg((1000, 1000)), False),
        (jpeg((1001, 600)), True),
        (jpeg((500, 500), "CMYK"), True),
        (jpeg((500, 500), "L"), False),
        (_png((1200, 100)), True),
        (b"not an image", False),
    ],
    ids=["1000-rgb", "1001x600", "cmyk", "grey", "large-png", "garbage"],
)
def test_needs_conversion(data: bytes, *, needed: bool) -> None:
    assert POLICY.needs_conversion(data) is needed


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (jpeg((1001, 600)), ("RGB", (1000, 599))),
        (jpeg((500, 500), "CMYK"), ("RGB", (500, 500))),
        (jpeg((2000, 2000), "L"), ("L", (1000, 1000))),
        (jpeg((800, 800), progressive=True), ("RGB", (800, 800))),
        (_png((1200, 1200)), ("RGB", (1000, 1000))),
    ],
    ids=["1001x600", "cmyk", "grey", "progressive", "png"],
)
def test_convert(data: bytes, expected: tuple[str, tuple[int, int]]) -> None:
    with Image.open(BytesIO(POLICY.convert(data))) as image:
        observed = (image.format, image.mode, image.size, "progressive" in image.info)
    assert observed == ("JPEG", *expected, False)


def test_image_size() -> None:
    assert (image_size(jpeg((40, 30))), image_size(b"junk")) == ((40, 30), None)
