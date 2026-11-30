import hashlib
from io import BytesIO
from typing import TYPE_CHECKING

import pytest
from mutagen.id3 import ID3, TCON
from PIL import Image

from pura_manager.config.model import TransformSettings
from pura_manager.devices.shanling_m0_pura import ShanlingM0Pura
from pura_manager.transform.art import ArtPolicy
from pura_manager.transform.documents import FORMAT_DOCUMENTS, retag
from tests.payload import audio_payload
from tests.transform.media import copy_fixture, jpeg, seed

if TYPE_CHECKING:
    from pathlib import Path

FORMATS = ["MP3", "WAVE", "FLAC", "AAC", "ALAC"]
POLICY = ArtPolicy(
    TransformSettings(art_max_px=1000, art_jpeg_quality=90),
    ShanlingM0Pura.converted_art_modes,
)


@pytest.mark.parametrize(
    ("file_format", "genre", "expected"),
    [*((name, "Jungle", ["Jungle"]) for name in FORMATS), ("FLAC", None, [])],
    ids=[*FORMATS, "none"],
)
def test_single_genre(
    tmp_path: Path, file_format: str, genre: str | None, expected: list[str]
) -> None:
    path = copy_fixture(file_format, tmp_path)
    seed(path, file_format, ["Jungle", "Drum & Bass"], [])
    open_document = FORMAT_DOCUMENTS[file_format]
    changed = retag(open_document(path), genre, POLICY)
    assert (changed, open_document(path).genres()) == (True, expected)


@pytest.mark.parametrize("file_format", ["MP3", "WAVE", "AAC"])
def test_genre_removed_without_beets_genre(tmp_path: Path, file_format: str) -> None:
    path = copy_fixture(file_format, tmp_path)
    seed(path, file_format, ["Jungle"], [])
    open_document = FORMAT_DOCUMENTS[file_format]
    _ = retag(open_document(path), None, POLICY)
    assert open_document(path).genres() == []


@pytest.mark.parametrize("file_format", FORMATS)
def test_audio_payload_unchanged(tmp_path: Path, file_format: str) -> None:
    path = copy_fixture(file_format, tmp_path)
    before = audio_payload(path, file_format)
    seed(path, file_format, ["Jungle", "Drum & Bass"], [jpeg((1400, 1400))])
    _ = retag(FORMAT_DOCUMENTS[file_format](path), "Jungle", POLICY)
    assert audio_payload(path, file_format) == before


@pytest.mark.parametrize("file_format", FORMATS)
def test_pictures_converted(tmp_path: Path, file_format: str) -> None:
    path = copy_fixture(file_format, tmp_path)
    small = jpeg((300, 300))
    seed(
        path,
        file_format,
        ["Jungle"],
        [jpeg((1400, 1400)), jpeg((500, 500), "CMYK"), small],
    )
    _ = retag(FORMAT_DOCUMENTS[file_format](path), "Jungle", POLICY)
    pictures = FORMAT_DOCUMENTS[file_format](path).pictures()
    observed: list[tuple[str, str, tuple[int, int], bool]] = []
    for picture in pictures:
        with Image.open(BytesIO(picture.data)) as image:
            observed.append(
                (picture.mime, image.mode, image.size, "progressive" in image.info)
            )
    assert (observed, pictures[2].data) == (
        [
            ("image/jpeg", "RGB", (1000, 1000), False),
            ("image/jpeg", "RGB", (500, 500), False),
            ("image/jpeg", "RGB", (300, 300), False),
        ],
        small,
    )


@pytest.mark.parametrize("file_format", FORMATS)
def test_unchanged_document_not_saved(tmp_path: Path, file_format: str) -> None:
    path = copy_fixture(file_format, tmp_path)
    seed(path, file_format, ["Jungle"], [jpeg((300, 300))])
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    changed = retag(FORMAT_DOCUMENTS[file_format](path), "Jungle", POLICY)
    assert (changed, hashlib.sha256(path.read_bytes()).hexdigest()) == (False, before)


def test_id3v23_stays_v23(tmp_path: Path) -> None:
    path = copy_fixture("MP3", tmp_path)
    tags = ID3()
    tags.add(TCON(encoding=3, text=["Jungle", "Drum & Bass"]))
    tags.update_to_v23()
    tags.save(str(path), v2_version=3)
    _ = retag(FORMAT_DOCUMENTS["MP3"](path), "Jungle", POLICY)
    assert (path.read_bytes()[3], FORMAT_DOCUMENTS["MP3"](path).genres()) == (
        3,
        ["Jungle"],
    )


def test_untagged_mp3_gains_a_tag(tmp_path: Path) -> None:
    path = copy_fixture("MP3", tmp_path)
    payload = audio_payload(path, "MP3")
    _ = path.write_bytes(payload)
    _ = retag(FORMAT_DOCUMENTS["MP3"](path), "Jungle", POLICY)
    assert (FORMAT_DOCUMENTS["MP3"](path).genres(), audio_payload(path, "MP3")) == (
        ["Jungle"],
        payload,
    )
