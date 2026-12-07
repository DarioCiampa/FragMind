# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path

from fragmind.core.citations import (
    CITATIONS_USED,
    citation_keys,
    format_reference,
    has_placeholder,
    missing_identifiers,
    parse_bib,
    unverified_entries,
)


def test_bibliography_keys_are_consistent():
    entries = parse_bib()
    keys = set(entries)
    used = set(CITATIONS_USED)
    assert used <= keys, sorted(used - keys)
    assert keys <= used, sorted(keys - used)


def test_every_entry_has_identifier_and_verification():
    entries = parse_bib()
    assert missing_identifiers(entries) == []
    assert unverified_entries(entries) == []


def test_no_placeholder_in_release_sources():
    root = Path(__file__).resolve().parents[1]
    for path in (root / "fragmind").rglob("*.py"):
        assert not has_placeholder(path.read_text(encoding="utf-8")), path
    assert not has_placeholder((root / "references.bib").read_text(encoding="utf-8"))


def test_bib_is_readable_as_the_single_source():
    assert citation_keys()


def test_latex_accents_are_converted_to_unicode():
    reference = format_reference(parse_bib()["roussillon2009"])
    assert "Piégay" in reference
    assert "{'" not in reference and "\\'" not in reference


def test_riley_pages_and_toussaint_entry():
    entries = parse_bib()
    assert entries["riley1941"]["pages"] == "94--97"
    assert "toussaint1983" in entries
    assert entries["toussaint1983"]["pages"] == "A10.02/1--4"
