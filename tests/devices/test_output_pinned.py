"""Card output recorded before the device refactor; any change rewrites cards."""

import hashlib
from pathlib import Path

from pura_manager.playlists.loader import LoadedPlaylist
from pura_manager.playlists.model import PlaylistFile, TrackEntry
from pura_manager.reconcile.wanted import PlannedAudio, PlannedPlaylist
from pura_manager.transform.art import ArtPolicy
from pura_manager.transform.documents import FORMAT_DOCUMENTS, retag
from pura_manager.transform.version import transform_version
from tests.fakes import FakeAlbum
from tests.reconcile.scenario import Scenario
from tests.transform.media import copy_fixture, jpeg, seed

DRUMMING = "A:\\Music\\Steve Reich\\Drumming (1971)\\"
ANTICLINES = b"A:\\Music\\Lucrecia Dalt\\Anticlines (2018)\\01 Helio Tanz.flac\r\n"
DRUMMING_PLAYLIST = (
    f"{DRUMMING}01 Part I.flac\r\n{DRUMMING}02 Part II \u2669.flac\r\n".encode()
)
PINNED_FILES: dict[str, bytes | str | None] = {
    "Music/Lucrecia Dalt/Anticlines (2018)/01 Helio Tanz.flac": "Hip-Hop/Rap",
    "Music/Steve Reich/Drumming (1971)/01 Part I.flac": "Process Music",
    "Music/Steve Reich/Drumming (1971)/02 Part II \u2669.flac": "Process Music",
    "_explaylist_data/Genre - American Minimalism.m3u": DRUMMING_PLAYLIST,
    "_explaylist_data/Genre - Hip-Hop\uff0fRap.m3u": ANTICLINES,
    "_explaylist_data/Genre - Process Music.m3u": DRUMMING_PLAYLIST,
    "_explaylist_data/Late Night.m3u": ANTICLINES,
}
PINNED_DIGESTS = {
    "art-rgb-1400": "66cf8891294fc5fa715ac540e3dc7c9a273038055d8cfb64996e2cb3e9229dd0",
    "art-cmyk-500": "a68a62aa7eaaa05582f1d856d3855c0e55fefc238c8bde65d2961f96cb565333",
    "flac": "92f46ae6204f05923cbdd4d5748f32432ec4efd6d2b5789942c50e639b5985a2",
    "mp3": "b8cb3eb08274e92dbf0119c355ae6bc89aa37b870d721581491a2c28d4aebfc9",
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_card_paths_genres_and_playlist_bytes(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    drumming = scenario.album(
        FakeAlbum(
            1,
            "Steve Reich",
            "Drumming",
            scenario.music / "music_archive/Steve Reich/Drumming (1971)",
            ("Part I", "Part II \U0001d15f"),
            genres=("Process Music", "American Minimalism"),
        )
    )
    anticlines = scenario.album(
        FakeAlbum(
            2,
            "Lucrecia Dalt",
            "Anticlines",
            scenario.music / "Lucrecia Dalt/Anticlines (2018)",
            ("Helio Tanz",),
            genres=("Hip-Hop/Rap",),
        )
    )
    entry = TrackEntry(artist="Lucrecia Dalt", title="Helio Tanz")
    playlist = PlaylistFile(name="Late Night", track=(entry,))
    loaded = LoadedPlaylist(Path("/p/m.toml"), playlist, None)
    wanted = scenario.wanted([drumming, anticlines], [loaded])
    observed: dict[str, bytes | str | None] = {}
    for path, planned in sorted(wanted.files.items()):
        if isinstance(planned, PlannedPlaylist):
            observed[str(path)] = planned.data
        elif isinstance(planned, PlannedAudio):
            observed[str(path)] = planned.genre
    assert observed == PINNED_FILES


def test_transform_version(tmp_path: Path) -> None:
    settings = Scenario.create(tmp_path).settings
    assert transform_version(settings.transform) == "1:c406439c54dd"


def test_transformed_bytes(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    device = scenario.device
    policy = ArtPolicy(scenario.settings.transform, device.converted_art_modes)
    flac = copy_fixture("FLAC", tmp_path)
    seed(
        flac,
        "FLAC",
        ["Jungle", "Drum & Bass"],
        [jpeg((1400, 1400)), jpeg((500, 500), "CMYK")],
    )
    _ = retag(FORMAT_DOCUMENTS["FLAC"](flac), "Jungle", policy)
    mp3 = copy_fixture("MP3", tmp_path)
    seed(mp3, "MP3", ["Jungle", "Drum & Bass"], [jpeg((1400, 1400))])
    _ = retag(FORMAT_DOCUMENTS["MP3"](mp3), "Jungle", policy)
    assert {
        "art-rgb-1400": _sha256(policy.convert(jpeg((1400, 1400)))),
        "art-cmyk-500": _sha256(policy.convert(jpeg((500, 500), "CMYK"))),
        "flac": _sha256(flac.read_bytes()),
        "mp3": _sha256(mp3.read_bytes()),
    } == PINNED_DIGESTS
