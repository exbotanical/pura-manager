from pura_manager.card.manifest import AudioEntry, PlaylistEntry


def audio(card_sha256: str = "c1", source: str = "/m/a.flac") -> AudioEntry:
    return AudioEntry(
        source=source,
        source_size=10,
        source_mtime_ns=1,
        source_sha256="s1",
        genre="Jungle",
        transform_version="1:abc",
        card_size=10,
        card_sha256=card_sha256,
    )


def playlist(card_sha256: str = "p1") -> PlaylistEntry:
    return PlaylistEntry(playlist="Late Night", card_size=5, card_sha256=card_sha256)
