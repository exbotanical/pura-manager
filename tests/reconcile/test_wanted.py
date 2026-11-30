from pathlib import Path, PurePosixPath

from pura_manager.playlists.loader import LoadedPlaylist
from pura_manager.playlists.model import PlaylistFile, TrackEntry
from pura_manager.reconcile.wanted import PlannedArt, PlannedAudio, PlannedPlaylist
from tests.fakes import FakeAlbum
from tests.reconcile.scenario import Scenario
from tests.transform.media import jpeg


def _playlist(name: str, *entries: TrackEntry) -> LoadedPlaylist:
    return LoadedPlaylist(
        Path(f"/p/{name}.toml"), PlaylistFile(name=name, track=entries), None
    )


def test_selected_album_with_art_and_genre(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    folder = scenario.music / "music_archive/Steve Reich/Drumming (1971)"
    record = scenario.album(
        FakeAlbum(1, "Steve Reich", "Drumming", folder, ("A", "B"), genres=("Process",))
    )
    _ = (folder / "cover.png").write_bytes(b"png bytes")
    wanted = scenario.wanted([record])
    kinds = {
        str(path): type(planned).__name__ for path, planned in wanted.files.items()
    }
    genre = wanted.files[PurePosixPath("Music/Steve Reich/Drumming (1971)/01 A.flac")]
    assert (
        kinds,
        isinstance(genre, PlannedAudio) and genre.genre,
        wanted.findings,
    ) == (
        {
            "Music/Steve Reich/Drumming (1971)/01 A.flac": "PlannedAudio",
            "Music/Steve Reich/Drumming (1971)/02 B.flac": "PlannedAudio",
            "Music/Steve Reich/Drumming (1971)/cover.png": "PlannedArt",
            "_explaylist_data/Genre - Process.m3u": "PlannedPlaylist",
        },
        "Process",
        [],
    )


def test_artpath_wins_and_converted_art_is_jpeg(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    folder = scenario.music / "A/One"
    art = scenario.music / "art/big.png"
    art.parent.mkdir()
    _ = art.write_bytes(jpeg((1400, 1400)))
    _ = scenario.music.joinpath("A").mkdir()
    record = scenario.album(FakeAlbum(1, "A", "One", folder, artpath=art))
    _ = (folder / "cover.jpg").write_bytes(jpeg((10, 10)))
    planned = scenario.wanted([record]).files[PurePosixPath("Music/A/One/cover.jpg")]
    assert isinstance(planned, PlannedArt)
    assert planned.source == art


def test_playlist_only_track_joins_its_genre(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    selected = scenario.album(
        FakeAlbum(1, "A", "One", scenario.music / "A/One", genres=("Jungle",))
    )
    other = scenario.album(
        FakeAlbum(
            2, "B", "Two", scenario.music / "B/Two", ("x", "y"), genres=("Jungle",)
        )
    )
    playlist = _playlist("Mix", TrackEntry(artist="B", title="y"))
    wanted = scenario.wanted([selected], [playlist], library=[other])
    genre = wanted.files[PurePosixPath("_explaylist_data/Genre - Jungle.m3u")]
    mix = wanted.files[PurePosixPath("_explaylist_data/Mix.m3u")]
    assert (
        sorted(str(path) for path in wanted.files if path.suffix == ".flac"),
        isinstance(genre, PlannedPlaylist) and genre.data.decode().splitlines(),
        isinstance(mix, PlannedPlaylist) and mix.data,
    ) == (
        ["Music/A/One/01 One.flac", "Music/B/Two/02 y.flac"],
        ["A:\\Music\\A\\One\\01 One.flac", "A:\\Music\\B\\Two\\02 y.flac"],
        b"A:\\Music\\B\\Two\\02 y.flac\r\n",
    )


def test_findings(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    present = scenario.album(FakeAlbum(1, "A", "One", scenario.music / "A/One"))
    missing = FakeAlbum(2, "B", "Two", scenario.music / "B/Two").record()
    outside = FakeAlbum(3, "C", "Three", tmp_path / "elsewhere").record()
    invalid = LoadedPlaylist(Path("/p/bad.toml"), None, "name: Field required")
    unresolved = _playlist("Mix", TrackEntry(artist="Nobody", title="x"))
    wanted = scenario.wanted([present, missing, outside], [invalid, unresolved])
    assert (
        [finding.check for finding in wanted.findings],
        [finding.path for finding in wanted.unresolved],
    ) == (["source", "path"], ["/p/bad.toml", "/p/Mix.toml"])
