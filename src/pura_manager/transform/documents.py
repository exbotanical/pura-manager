from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from mutagen import MutagenError
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TCON, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover
from mutagen.wave import WAVE

from pura_manager.transform.art import JPEG_MIME, image_size

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from pura_manager.transform.art import ArtPolicy

ID3_UTF8 = 3
ID3_V23 = 3
ID3_V24 = 4
FLAC_DEPTH = 24
FRONT_COVER = 3
FLAC_GENRE = "GENRE"
MP4_GENRE = "\xa9gen"
MP4_COVER = "covr"
PNG_MIME = "image/png"


@dataclass(frozen=True, slots=True)
class EmbeddedPicture:
    data: bytes
    mime: str
    kind: int


class TagDocument(Protocol):
    """The tags of one audio file that the copy transform reads and rewrites."""

    def genres(self) -> list[str]: ...

    def set_genre(self, value: str | None) -> None:
        """Write ``value`` as the only genre, or remove the genre when None."""
        ...

    def pictures(self) -> list[EmbeddedPicture]: ...

    def replace_pictures(self, pictures: Sequence[EmbeddedPicture]) -> None:
        """Replace each embedded picture by the one at the same position."""
        ...

    def save(self) -> None: ...


class Id3Document:
    def __init__(self, tags: ID3, save: Callable[[ID3], None]) -> None:
        self._tags: ID3 = tags
        self._save: Callable[[ID3], None] = save

    def genres(self) -> list[str]:
        return [
            text
            for frame in self._tags.getall("TCON")
            if isinstance(frame, TCON)
            for text in frame.text
        ]

    def set_genre(self, value: str | None) -> None:
        if value is None:
            self._tags.delall("TCON")
        else:
            self._tags.setall("TCON", [TCON(encoding=ID3_UTF8, text=[value])])

    def pictures(self) -> list[EmbeddedPicture]:
        return [
            EmbeddedPicture(frame.data, frame.mime, frame.type)
            for frame in self._frames()
        ]

    def replace_pictures(self, pictures: Sequence[EmbeddedPicture]) -> None:
        # The frames keep their picture type and description.
        for frame, picture in zip(self._frames(), pictures, strict=True):
            frame.data = picture.data
            frame.mime = picture.mime

    def save(self) -> None:
        self._save(self._tags)

    def _frames(self) -> list[APIC]:
        return [frame for frame in self._tags.getall("APIC") if isinstance(frame, APIC)]


class FlacDocument:
    def __init__(self, audio: FLAC) -> None:
        self._audio: FLAC = audio

    def genres(self) -> list[str]:
        tags = self._audio.tags
        return tags[FLAC_GENRE] if tags is not None and FLAC_GENRE in tags else []

    def set_genre(self, value: str | None) -> None:
        if self._audio.tags is None:
            self._audio.add_tags()
        tags = _added(self._audio.tags)
        if value is not None:
            tags[FLAC_GENRE] = [value]
        elif FLAC_GENRE in tags:
            del tags[FLAC_GENRE]

    def pictures(self) -> list[EmbeddedPicture]:
        return [
            EmbeddedPicture(picture.data, picture.mime, picture.type)
            for picture in self._audio.pictures
        ]

    def replace_pictures(self, pictures: Sequence[EmbeddedPicture]) -> None:
        rebuilt = [
            _flac_picture(old, new)
            for old, new in zip(self._audio.pictures, pictures, strict=True)
        ]
        self._audio.clear_pictures()
        for picture in rebuilt:
            self._audio.add_picture(picture)

    def save(self) -> None:
        self._audio.save()


class Mp4Document:
    def __init__(self, audio: MP4) -> None:
        self._audio: MP4 = audio

    def genres(self) -> list[str]:
        return [value for value in self._values(MP4_GENRE) if isinstance(value, str)]

    def set_genre(self, value: str | None) -> None:
        if self._audio.tags is None:
            self._audio.add_tags()
        tags = _added(self._audio.tags)
        if value is not None:
            tags[MP4_GENRE] = [value]
        elif MP4_GENRE in tags:
            del tags[MP4_GENRE]

    def pictures(self) -> list[EmbeddedPicture]:
        return [
            EmbeddedPicture(bytes(cover), _mp4_mime(cover), FRONT_COVER)
            for cover in self._covers()
        ]

    def replace_pictures(self, pictures: Sequence[EmbeddedPicture]) -> None:
        covers = self._covers()
        if not covers:
            return
        _added(self._audio.tags)[MP4_COVER] = [
            cover if picture.data == bytes(cover) else MP4Cover(picture.data)
            for cover, picture in zip(covers, pictures, strict=True)
        ]

    def save(self) -> None:
        self._audio.save()

    def _covers(self) -> list[MP4Cover]:
        return [
            value for value in self._values(MP4_COVER) if isinstance(value, MP4Cover)
        ]

    def _values(self, key: str) -> list[object]:
        tags = self._audio.tags
        return tags[key] if tags is not None and key in tags else []


def open_mp3(path: Path) -> TagDocument:
    try:
        tags = ID3(str(path))
    except ID3NoHeaderError:
        tags = ID3()
    return Id3Document(tags, lambda saved: _save_id3(saved, path))


def open_wave(path: Path) -> TagDocument:
    audio = WAVE(str(path))
    if audio.tags is None:
        audio.add_tags()
    return Id3Document(_added(audio.tags), lambda _: audio.save(v2_version=ID3_V24))


def open_flac(path: Path) -> TagDocument:
    return FlacDocument(FLAC(str(path)))


def open_mp4(path: Path) -> TagDocument:
    return Mp4Document(MP4(str(path)))


# Keyed by the beets ``format`` field of an item.
FORMAT_DOCUMENTS: Mapping[str, Callable[[Path], TagDocument]] = {
    "MP3": open_mp3,
    "WAVE": open_wave,
    "FLAC": open_flac,
    "AAC": open_mp4,
    "ALAC": open_mp4,
}


def retag(document: TagDocument, genre: str | None, policy: ArtPolicy) -> bool:
    """Set ``genre`` and convert the pictures that need it; return whether saved."""
    changed = False
    if document.genres() != ([] if genre is None else [genre]):
        document.set_genre(genre)
        changed = True
    pictures = document.pictures()
    if any(policy.needs_conversion(picture.data) for picture in pictures):
        document.replace_pictures([_converted(picture, policy) for picture in pictures])
        changed = True
    if changed:
        document.save()
    return changed


def _added[T](tags: T | None) -> T:
    if tags is None:
        message = "mutagen added no tags"
        raise MutagenError(message)
    return tags


def _converted(picture: EmbeddedPicture, policy: ArtPolicy) -> EmbeddedPicture:
    if not policy.needs_conversion(picture.data):
        return picture
    return EmbeddedPicture(policy.convert(picture.data), JPEG_MIME, picture.kind)


def _save_id3(tags: ID3, path: Path) -> None:
    # mutagen loads v2.3 frames as v2.4; saving v2.3 needs them converted back.
    if tags.version[1] == ID3_V23:
        tags.update_to_v23()
        tags.save(str(path), v2_version=ID3_V23, v23_sep=None)
    else:
        tags.save(str(path), v2_version=ID3_V24, v23_sep=None)


def _flac_picture(old: Picture, new: EmbeddedPicture) -> Picture:
    if new.data == old.data:
        return old
    picture = Picture()
    picture.type = old.type
    picture.desc = old.desc
    picture.mime = new.mime
    picture.width, picture.height = image_size(new.data) or (0, 0)
    picture.depth = FLAC_DEPTH
    picture.data = new.data
    return picture


def _mp4_mime(cover: MP4Cover) -> str:
    return PNG_MIME if cover.imageformat == MP4Cover.FORMAT_PNG else JPEG_MIME
