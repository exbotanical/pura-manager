import pytest

from pura_manager.card.manifest import Intent
from pura_manager.sync.recovery import (
    Drop,
    KeepNew,
    KeepPrevious,
    RemoveFile,
    Resolution,
    resolve_intents,
)
from tests.manifest_entries import audio

NEW = audio("new")
OLD = audio("old")


@pytest.mark.parametrize(
    ("digest", "previous", "expected"),
    [
        ("new", OLD, KeepNew("p", NEW)),
        ("old", OLD, KeepPrevious("p", OLD)),
        (None, OLD, Drop("p")),
        ("other", OLD, RemoveFile("p")),
        ("old", None, RemoveFile("p")),
    ],
    ids=["new", "previous", "absent", "other", "other-without-previous"],
)
def test_intent_resolution(
    digest: str | None, previous: object, expected: Resolution
) -> None:
    intent = Intent.model_validate({"path": "p", "entry": NEW, "previous": previous})
    assert resolve_intents([intent], lambda _: digest) == [expected]
