import shutil
from io import BytesIO
from pathlib import Path

from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TCON
from mutagen.mp4 import MP4, MP4Cover
from mutagen.wave import WAVE
from PIL import Image

from tests.beets_fixture import FIXTURE_FILES, FIXTURES

FRONT_COVER = 3


def copy_fixture(file_format: str, directory: Path) -> Path:
    name = FIXTURE_FILES[file_format]
    return Path(shutil.copyfile(FIXTURES / name, directory / name))


def jpeg(
    size: tuple[int, int], mode: str = "RGB", *, progressive: bool = False
) -> bytes:
    output = BytesIO()
    Image.new(mode, size).save(output, "JPEG", progressive=progressive)
    return output.getvalue()


def seed(
    path: Path, file_format: str, genres: list[str], pictures: list[bytes]
) -> None:
    """Write the tags beets would: every genre, and each picture embedded."""
    match file_format:
        case "MP3":
            tags = ID3()
            _seed_id3(tags, genres, pictures)
            tags.save(str(path))
        case "WAVE":
            audio = WAVE(str(path))
            if audio.tags is None:
                audio.add_tags()
            assert audio.tags is not None
            _seed_id3(audio.tags, genres, pictures)
            audio.save()
        case "FLAC":
            flac = FLAC(str(path))
            if flac.tags is None:
                flac.add_tags()
            assert flac.tags is not None
            flac.tags["GENRE"] = genres
            for data in pictures:
                picture = Picture()
                picture.type = FRONT_COVER
                picture.mime = "image/jpeg"
                picture.data = data
                flac.add_picture(picture)
            flac.save()
        case _:
            mp4 = MP4(str(path))
            if mp4.tags is None:
                mp4.add_tags()
            assert mp4.tags is not None
            mp4.tags["\xa9gen"] = genres
            mp4.tags["covr"] = [MP4Cover(data) for data in pictures]
            mp4.save()


def _seed_id3(tags: ID3, genres: list[str], pictures: list[bytes]) -> None:
    tags.add(TCON(encoding=3, text=genres))
    for number, data in enumerate(pictures):
        frame = APIC()
        frame.encoding = 3
        frame.mime = "image/jpeg"
        frame.type = FRONT_COVER
        frame.desc = f"cover {number}"
        frame.data = data
        tags.add(frame)
