"""Find & Replace — full find/replace with regex support (Word/Docs style).

Supports plain text and regex matching, case sensitivity, and whole word
matching. Returns match positions for highlighting in the editor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Match:
    """A single find match."""

    char_start: int
    char_end: int
    text: str
    groups: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "char_start": self.char_start,
            "char_end": self.char_end,
            "text": self.text,
            "groups": list(self.groups),
        }


@dataclass(frozen=True)
class FindOptions:
    """Options for find/replace operations."""

    case_sensitive: bool = False
    whole_word: bool = False
    regex: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_sensitive": self.case_sensitive,
            "whole_word": self.whole_word,
            "regex": self.regex,
        }


def _build_pattern(query: str, options: FindOptions) -> re.Pattern[str]:
    """Build a compiled regex pattern from query and options."""
    flags = 0 if options.case_sensitive else re.IGNORECASE
    if options.regex:
        pattern = query
    else:
        pattern = re.escape(query)
    if options.whole_word:
        pattern = rf"\b{pattern}\b"
    return re.compile(pattern, flags)


def find(content: str, query: str, options: FindOptions | None = None) -> list[Match]:
    """Find all matches of query in content.

    Returns a list of Match objects with positions.
    """
    if not query:
        return []
    opts = options or FindOptions()
    try:
        pattern = _build_pattern(query, opts)
    except re.error:
        return []
    matches: list[Match] = []
    for m in pattern.finditer(content):
        matches.append(
            Match(
                char_start=m.start(),
                char_end=m.end(),
                text=m.group(0),
                groups=m.groups(),
            )
        )
    return matches


def replace(
    content: str,
    query: str,
    replacement: str,
    options: FindOptions | None = None,
) -> tuple[str, int]:
    """Replace the first match of query in content with replacement.

    Returns (new_content, count_of_replacements).
    """
    if not query:
        return content, 0
    opts = options or FindOptions()
    try:
        pattern = _build_pattern(query, opts)
    except re.error:
        return content, 0
    new_content, count = pattern.subn(replacement, content, count=1)
    return new_content, count


def replace_all(
    content: str,
    query: str,
    replacement: str,
    options: FindOptions | None = None,
) -> tuple[str, int]:
    """Replace all matches of query in content with replacement.

    Returns (new_content, count_of_replacements).
    """
    if not query:
        return content, 0
    opts = options or FindOptions()
    try:
        pattern = _build_pattern(query, opts)
    except re.error:
        return content, 0
    new_content, count = pattern.subn(replacement, content)
    return new_content, count


def find_and_replace(
    content: str,
    query: str,
    replacement: str,
    options: FindOptions | None = None,
    replace_all_matches: bool = False,
) -> dict[str, Any]:
    """Find and replace in content. Returns a result dict.

    If replace_all_matches is True, replaces all matches.
    Otherwise replaces only the first match.
    """
    matches = find(content, query, options)
    if not matches:
        return {
            "matches": [],
            "count": 0,
            "content": content,
            "replaced": 0,
        }

    if replace_all_matches:
        new_content, replaced = replace_all(content, query, replacement, options)
    else:
        new_content, replaced = replace(content, query, replacement, options)

    return {
        "matches": [m.to_dict() for m in matches],
        "count": len(matches),
        "content": new_content,
        "replaced": replaced,
    }
