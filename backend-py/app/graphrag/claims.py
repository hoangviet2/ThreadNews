"""Claim identity: predicate synonyms + claim keys. The synonym map is shared with the client (one JSON file)."""

import json
import re
import unicodedata
from pathlib import Path

PREDICATES: dict[str, str] = json.loads((Path(__file__).parents[3] / "frontend/shared/src/graph/predicates.json").read_text())

_HONORIFICS = re.compile(r"\b(president|prime minister|pm|mr|mrs|ms|dr|sir|minister|ceo|senator|gov|governor)\b\.?", re.ASCII)


def norm_name(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.category(c).startswith("M")).lower()
    s = _HONORIFICS.sub(" ", s)
    s = "".join(c if c.isspace() or unicodedata.category(c)[0] in "LN" else " " for c in s)
    return " ".join(s.split())


def canonical_predicate(p: str) -> str:
    # Not norm_name: it drops honorifics, which would turn the predicate "CEO" into nothing.
    words = slug(p).replace("-", " ")
    return PREDICATES.get(words, words)


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "-".join("".join(c if unicodedata.category(c)[0] in "LN" else " " for c in s).split())


def fact_key(subject: str, predicate: str) -> str:
    """Identity of a fact across time (docs/architecture/03-data-model.md)."""
    return f"{slug(subject)}::{slug(canonical_predicate(predicate))}"


def norm_value(v: str) -> str:
    return re.sub(r"[\s,]+", " ", v.lower()).removeprefix("$").strip()
