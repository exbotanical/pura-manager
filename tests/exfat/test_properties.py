import string
import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from pura_manager.exfat.names import (
    MAX_NAME_UNITS,
    NameProblem,
    collision_key,
    utf16_units,
    validate_component,
)
from pura_manager.exfat.upcase import UpcaseTable

TABLE = UpcaseTable.load()


@given(st.text(min_size=1))
def test_length_problem_iff_over_255_units(name: str) -> None:
    problems = validate_component(name)
    too_long = utf16_units(name) > MAX_NAME_UNITS and name not in {".", ".."}
    assert (NameProblem.TOO_LONG in problems) is too_long


@given(st.text())
def test_normal_forms_collide(name: str) -> None:
    nfd = unicodedata.normalize("NFD", name)
    assert collision_key(nfd, TABLE) == collision_key(name, TABLE)


@given(st.text(alphabet=string.ascii_letters + string.digits + " -_"))
def test_ascii_case_collides(name: str) -> None:
    assert collision_key(name.lower(), TABLE) == collision_key(name.upper(), TABLE)
