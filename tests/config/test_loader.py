from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.errors import ConfigError

from pura_manager.config.loader import deep_merge, load_settings

if TYPE_CHECKING:
    from pura_manager.config.toml import TomlTable

HOME = Path.home()
VALID = '[card]\nuuid = "9C33-6BBD"\n'


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(text, encoding="utf-8")
    return path


def test_valid_user_file_keeps_the_defaults(tmp_path: Path) -> None:
    settings = load_settings(_write(tmp_path, VALID))
    observed = (
        settings.card.uuid,
        settings.card.music_root,
        settings.card.playlist_dir,
        settings.library.database,
        settings.library.field_types,
        settings.names.replace["/"],
    )
    assert observed == (
        "9C33-6BBD",
        "Music",
        "_explaylist_data",
        HOME / ".local/share/beets/library.db",
        {"missing": "int"},
        "\uff0f",
    )


def test_nested_music_root_is_normalised(tmp_path: Path) -> None:
    text = VALID + 'music_root = "Audio/Beets"\n'
    assert load_settings(_write(tmp_path, text)).card.music_root == "Audio/Beets"


@pytest.mark.parametrize(
    "text",
    [
        "",
        '[card]\nuuid = "9c33-6bbd"\n',
        '[card]\nuuid = "9C336BBD"\n',
        VALID + "unknown = 1\n",
        VALID + "[unknown]\nkey = 1\n",
        VALID + '[library]\ndatabase = "relative/library.db"\n',
        VALID + '[library]\nfield_types = { missing = "text" }\n',
        VALID + 'music_root = "Music."\n',
        VALID + 'music_root = "a:b"\n',
        VALID + 'playlist_dir = ""\n',
        VALID + 'playlist_dir = "/abs"\n',
        VALID + '[playlists]\ngenre_name = "Genre"\n',
        VALID + '[playlists]\ngenre_name = "{genre} {other}"\n',
        VALID + "[playlists]\ngenre_min_albums = 0\n",
        VALID + '[names]\nreplace = { "" = "c" }\n',
        VALID + "[transform]\nart_jpeg_quality = 100\n",
        VALID + '[resources]\nio_class = "realtime"\n',
        "[card\n",
    ],
)
def test_invalid_config_raises(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        _ = load_settings(_write(tmp_path, text))


def test_missing_explicit_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        _ = load_settings(tmp_path / "absent.toml")


def test_absent_optional_file_names_the_path_and_the_key(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    with pytest.raises(ConfigError) as raised:
        _ = load_settings(path, required=False)
    message = str(raised.value)
    assert (message.startswith(f"{path}: card.uuid: "), ":;" in message) == (
        True,
        False,
    )


@pytest.mark.parametrize(
    ("base", "override", "expected"),
    [
        ({"a": {"b": 1, "c": 2}}, {"a": {"b": 3}}, {"a": {"b": 3, "c": 2}}),
        ({"a": {"b": 1}}, {"a": 5}, {"a": 5}),
        ({"a": [1, 2]}, {"a": [3]}, {"a": [3]}),
        ({}, {"x": "y"}, {"x": "y"}),
    ],
)
def test_deep_merge(base: TomlTable, override: TomlTable, expected: TomlTable) -> None:
    assert deep_merge(base, override) == expected
