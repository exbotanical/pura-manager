import pytest

from pura_manager.config.model import TransformSettings
from pura_manager.transform.version import transform_version

BASE = TransformSettings(art_max_px=1000, art_jpeg_quality=90)


@pytest.mark.parametrize(
    "changed",
    [
        TransformSettings(art_max_px=800, art_jpeg_quality=90),
        TransformSettings(art_max_px=1000, art_jpeg_quality=85),
    ],
)
def test_a_changed_art_setting_changes_the_version(changed: TransformSettings) -> None:
    assert transform_version(changed) != transform_version(BASE)


def test_version_is_stable() -> None:
    same = TransformSettings(art_max_px=1000, art_jpeg_quality=90)
    assert (transform_version(same), transform_version(BASE).startswith("1:")) == (
        transform_version(BASE),
        True,
    )
