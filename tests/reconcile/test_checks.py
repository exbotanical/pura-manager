import os
from typing import TYPE_CHECKING

import pytest

from pura_manager.card.scan import CardScanner
from pura_manager.reconcile.checks import (
    PLAN_CHECKS,
    ConflictCheck,
    PlanContext,
    UnresolvableCheck,
)
from tests.fakes import FakeAlbum
from tests.manifest_entries import audio
from tests.reconcile.scenario import DEVICE, TABLE, Scenario

if TYPE_CHECKING:
    from pathlib import Path

    from pura_manager.card.manifest import FileEntry


@pytest.mark.parametrize(
    ("occupy", "managed"),
    [
        ("Music/A/One/01 One.flac", ()),
        ("Music/A/One/01 One.flac/", ()),
        ("Music/a/One/x.mp3", ()),
        ("Music/a/One/x.mp3", ("Music/a/One/y.mp3",)),
        ("Music/A/One/01 ONE.flac", ()),
    ],
    ids=[
        "file",
        "dir",
        "case-variant-dir-unmanaged",
        "case-variant-dir-partly-managed",
        "case-variant-file",
    ],
)
def test_conflict_blocks(tmp_path: Path, occupy: str, managed: tuple[str, ...]) -> None:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(FakeAlbum(1, "A", "One", scenario.music / "A/One"))
    target = scenario.card / occupy
    target.parent.mkdir(parents=True, exist_ok=True)
    if occupy.endswith("/"):
        target.mkdir()
    else:
        _ = target.write_bytes(b"theirs")
    plan = scenario.plan(scenario.wanted([record]), {path: audio() for path in managed})
    assert [finding.check for finding in plan.blocking] == ["conflict"]


def test_tracked_file_is_no_conflict(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(FakeAlbum(1, "A", "One", scenario.music / "A/One"))
    target = scenario.card / "Music/A/One/01 One.flac"
    target.parent.mkdir(parents=True)
    _ = target.write_bytes(b"ours")
    plan = scenario.plan(
        scenario.wanted([record]), {str(target.relative_to(scenario.card)): audio()}
    )
    assert plan.blocking == []


def test_unresolvable_blocks(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path, "[playlists]", "genre_min_albums = 1")
    record = scenario.album(
        FakeAlbum(1, "A", "One", scenario.music / "A/One", genres=("G",))
    )
    (scenario.card / "_explaylist_data").mkdir()

    def lstat(path: Path) -> os.stat_result:
        if path.name == "_explaylist_data":
            raise FileNotFoundError(path)
        return os.lstat(path)

    tree = CardScanner(TABLE, lstat).scan(scenario.card)
    context = PlanContext(
        scenario.wanted([record]), tree, {}, TABLE, DEVICE, scenario.device, 0, 0, 0
    )
    findings = UnresolvableCheck().run(context)
    assert (
        [finding.path for finding in findings],
        f"sudo fsck.exfat -y {DEVICE}" in findings[0].detail,
        ConflictCheck().run(context),
    ) == (["_explaylist_data"], True, [])


def test_collision(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    archived = scenario.album(
        FakeAlbum(1, "A", "One", scenario.music / "music_archive/A/One")
    )
    current = scenario.album(FakeAlbum(2, "A", "One", scenario.music / "a/one"))
    plan = scenario.plan(scenario.wanted([archived, current]), {})
    assert sorted({finding.check for finding in plan.blocking}) == ["collision"]


def test_name_problem(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    # 240 units fit, but the partial name adds 21 and exceeds 255.
    record = scenario.album(
        FakeAlbum(1, "A", "One", scenario.music / "A/One", ("x" * 231,))
    )
    plan = scenario.plan(scenario.wanted([record]), {})
    assert [(finding.check, finding.detail) for finding in plan.blocking] == [
        ("name", "longer than 255 UTF-16 units")
    ]


@pytest.mark.parametrize(("free", "blocked"), [(5, True), (9, False)])
def test_space(tmp_path: Path, free: int, *, blocked: bool) -> None:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(FakeAlbum(1, "A", "One", scenario.music / "A/One"))
    plan = scenario.plan(scenario.wanted([record]), {}, free_bytes=free)
    assert ([finding.check for finding in plan.blocking] == ["space"]) is blocked


def test_unknown_format_blocks(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(
        FakeAlbum(
            1, "A", "One", scenario.music / "A/One", extension="ogg", file_format="OGG"
        )
    )
    plan = scenario.plan(scenario.wanted([record]), {})
    assert [finding.check for finding in plan.blocking] == ["format"]


def test_every_check_is_registered() -> None:
    assert len({check.name for check in PLAN_CHECKS}) == len(PLAN_CHECKS)


def test_case_variant_directory_of_managed_files_is_renamed(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(FakeAlbum(1, "A", "One", scenario.music / "A/One"))
    managed: dict[str, FileEntry] = {}
    for name in ("Music/a/one/old.flac", "Music/a/x.flac"):
        target = scenario.card / name
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_bytes(b"ours")
        managed[name] = audio()
    plan = scenario.plan(scenario.wanted([record]), managed)
    assert (
        plan.blocking,
        [str(directory) for directory in plan.renamed_directories],
        sorted(str(delete.path) for delete in plan.deletes),
    ) == ([], ["Music/a"], ["Music/a/one/old.flac", "Music/a/x.flac"])


NOTE = "U+1F3B5 MUSICAL NOTE"
ADVICE = "add a [names].replace entry for it"


@pytest.mark.parametrize(
    ("title", "blocked"),
    [
        ("Movement I \U0001d158\U0001d165=176", False),
        ("Movement I \U0001d15f=176", False),
        ("Notes \U0001f3b5", True),
        ("Movement\uff1a I", False),
    ],
    ids=["decomposed", "composed", "other-astral", "bmp-fullwidth"],
)
def test_astral_names_block(tmp_path: Path, title: str, *, blocked: bool) -> None:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(
        FakeAlbum(1, "A", "One", scenario.music / "A/One", (title,))
    )
    plan = scenario.plan(scenario.wanted([record]), {})
    expected = (
        [
            (
                "name",
                "Music/A/One/01 Notes \U0001f3b5.flac",
                f"the player cannot open names with {NOTE}; {ADVICE}",
            )
        ]
        if blocked
        else []
    )
    assert [(f.check, f.path, f.detail) for f in plan.blocking] == expected
