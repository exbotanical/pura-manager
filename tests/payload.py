import struct
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

FLAC_LAST_BLOCK = 0x80
ID3_HEADER_BYTES = 10
ID3V1_BYTES = 128
SYNCHSAFE_BITS = 7
MP4_EXTENDED_SIZE = 1
MP4_HEADER_BYTES = 8
MP4_EXTENDED_HEADER_BYTES = 16


def audio_payload(path: Path, file_format: str) -> bytes:
    """Return the bytes of the audio stream, without any tag or picture."""
    data = path.read_bytes()
    match file_format:
        case "FLAC":
            return _flac(data)
        case "MP3":
            return _mp3(data)
        case "AAC" | "ALAC":
            return _mp4_atom(data, b"mdat")
        case "WAVE":
            return _riff_chunk(data, b"data")
        case _:
            raise ValueError(file_format)


def _flac(data: bytes) -> bytes:
    offset = 4
    while True:
        header = data[offset]
        length = int.from_bytes(data[offset + 1 : offset + 4], "big")
        offset += 4 + length
        if header & FLAC_LAST_BLOCK:
            return data[offset:]


def _mp3(data: bytes) -> bytes:
    start = 0
    if data.startswith(b"ID3"):
        size = 0
        for byte in data[6:ID3_HEADER_BYTES]:
            size = (size << SYNCHSAFE_BITS) | byte
        start = ID3_HEADER_BYTES + size
    end = len(data)
    if data[-ID3V1_BYTES : -ID3V1_BYTES + 3] == b"TAG":
        end -= ID3V1_BYTES
    return data[start:end]


def _mp4_atom(data: bytes, wanted: bytes) -> bytes:
    offset = 0
    while offset < len(data):
        size, kind = struct.unpack(">I4s", data[offset : offset + MP4_HEADER_BYTES])
        header = MP4_HEADER_BYTES
        if size == MP4_EXTENDED_SIZE:
            (size,) = struct.unpack(">Q", data[offset + 8 : offset + 16])
            header = MP4_EXTENDED_HEADER_BYTES
        if kind == wanted:
            return data[offset + header : offset + size]
        offset += size
    raise LookupError(wanted)


def _riff_chunk(data: bytes, wanted: bytes) -> bytes:
    offset = 12
    while offset < len(data):
        kind, size = struct.unpack("<4sI", data[offset : offset + 8])
        if kind == wanted:
            return data[offset + 8 : offset + 8 + size]
        offset += 8 + size + (size % 2)
    raise LookupError(wanted)
