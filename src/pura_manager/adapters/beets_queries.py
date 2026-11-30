import os
import re
import shlex

from beets.dbcore.query import AndQuery, MatchQuery, PathQuery, Query

from pura_manager.library.records import (
    AllOf,
    FieldEquals,
    ItemsUnder,
    QueryWords,
    Selector,
)
from pura_manager.runtime.errors import RuleError

# beets reads a term that names a field without a value as a match of everything.
FIELD_WITHOUT_VALUE = re.compile(r"[^:]+::?")


def compile_selector(selector: Selector) -> Query:
    """Return the beets query for ``selector``.

    ``ItemsUnder`` needs the library's music directory bound, as
    ``Library.music_dir_context`` binds it.
    """
    match selector:
        case FieldEquals(field=field, value=value):
            return MatchQuery(field, value)
        case AllOf(parts=parts):
            return AndQuery([compile_selector(part) for part in parts])
        case ItemsUnder(path=path):
            return PathQuery("path", os.fsencode(path))
        case QueryWords():
            # Library.albums and Library.items parse query words themselves.
            message = "a query selects only on its own"
            raise RuleError(message)


def validate_query_words(text: str) -> tuple[str, ...]:
    """Split ``text`` as a shell splits words, rejecting what selects everything."""
    try:
        words = tuple(shlex.split(text))
    except ValueError:
        message = f"unmatched quote: {text}"
        raise RuleError(message) from None
    if not words:
        message = f"no terms: {text!r}"
        raise RuleError(message)
    if any(FIELD_WITHOUT_VALUE.fullmatch(word) for word in words):
        message = f"a field without a value: {text}"
        raise RuleError(message)
    return words
