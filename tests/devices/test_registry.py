import unicodedata
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, ClassVar

import pytest
from music_manager_runtime.errors import ConfigError
from PIL import Image

from pura_manager.cli.render import sync_summary
from pura_manager.devices import registry
from pura_manager.devices.shanling_m0_pura import ShanlingM0Pura
from pura_manager.reconcile.wanted import PlannedAudio, PlannedPlaylist
from pura_manager.sync.executor import SyncReport
from pura_manager.transform.art import ArtPolicy
from tests.fakes import FakeAlbum, make_settings
from tests.reconcile.scenario import Scenario
from tests.transform.media import jpeg

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from music_manager_runtime.config import TomlTable

    from pura_manager.devices.device import SyncOutcome

UNKNOWN = "unknown model 'ipod'; known: shanling-m0-pura, fake-player"
ASTRAL_TITLE = "Movement I \U0001d15f"


class FakePlayer:
    model: ClassVar[str] = "fake-player"
    display_name: ClassVar[str] = "Fake Player"
    config_defaults: ClassVar[TomlTable] = {
        "card": {"playlist_dir": "Lists", "managed_file_warning": 3},
        "transform": {"art_max_px": 200},
    }
    highest_code_point: ClassVar[int] = 0x10FFFF
    converted_art_modes: ClassVar[frozenset[str]] = frozenset({"L"})

    def render_playlist(self, paths: Iterable[PurePosixPath]) -> bytes:
        return "".join(f"/{path}\n" for path in paths).encode()

    def card_genre(self, genres: Sequence[str]) -> str | None:
        return "; ".join(genres) or None

    def unopenable_name(self, code_points: Sequence[str]) -> str:
        return f"fake: {code_points}"

    def instructions(self, outcome: SyncOutcome) -> list[str]:
        return [f"fake: rescan {outcome.files_changed}"]


@pytest.fixture(autouse=True)
def fake_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(registry, "DEVICES", (ShanlingM0Pura, FakePlayer))


def _scenario(tmp_path: Path) -> Scenario:
    return Scenario.create(tmp_path, "[device]", 'model = "fake-player"')


def test_device_supplies_config_defaults(tmp_path: Path) -> None:
    settings = _scenario(tmp_path).settings
    assert (
        settings.card.playlist_dir,
        settings.card.managed_file_warning,
        settings.transform.art_max_px,
        "\U0001d15f" in settings.names.replace,
    ) == ("Lists", 3, 200, False)


def test_user_config_overrides_the_device(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path,
        'playlist_dir = "Mine"',
        "[device]",
        'model = "fake-player"',
        "[transform]",
        "art_max_px = 640",
    )
    assert (settings.card.playlist_dir, settings.transform.art_max_px) == ("Mine", 640)


def test_unknown_model_lists_the_known_ones(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as raised:
        _ = make_settings(tmp_path, "[device]", 'model = "ipod"')
    assert str(raised.value).splitlines() == [
        f"{tmp_path / 'settings.toml'}: device.model: value error, {UNKNOWN}"
    ]


def test_reconcile_and_playlists_use_the_device(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    record = scenario.album(
        FakeAlbum(
            1, "A", "One", scenario.music / "A/One", (ASTRAL_TITLE,), genres=("G", "H")
        )
    )
    wanted = scenario.wanted([record])
    # NFC decomposes U+1D15F, a composition exclusion; no replacement maps it.
    track = PurePosixPath(
        unicodedata.normalize("NFC", f"Music/A/One/01 {ASTRAL_TITLE}.flac")
    )
    audio = wanted.files[track]
    playlist = wanted.files[PurePosixPath("Lists/Genre - G.m3u")]
    plan = scenario.plan(wanted, {})
    assert (
        isinstance(audio, PlannedAudio) and audio.genre,
        isinstance(playlist, PlannedPlaylist) and playlist.data,
        plan.blocking,
    ) == ("G; H", f"/{track}\n".encode(), [])


def test_transform_uses_the_device_art_modes(tmp_path: Path) -> None:
    settings = _scenario(tmp_path).settings
    policy = ArtPolicy(settings.transform, FakePlayer.converted_art_modes)
    grey = BytesIO()
    Image.new("L", (100, 100)).save(grey, "JPEG")
    assert (
        policy.needs_conversion(grey.getvalue()),
        policy.needs_conversion(jpeg((100, 100), "CMYK")),
        policy.needs_conversion(jpeg((201, 10))),
    ) == (True, False, True)


def test_instructions_come_from_the_device() -> None:
    report = SyncReport(written=1)
    assert sync_summary(report, FakePlayer())[-1] == "fake: rescan True"
