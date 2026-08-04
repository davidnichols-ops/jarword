"""Tests for the find & replace module."""

from __future__ import annotations

from jarword_core.find_replace import (
    FindOptions,
    find,
    find_and_replace,
    replace,
    replace_all,
)


def test_find_plain_text():
    content = "Hello World, Hello Universe"
    matches = find(content, "Hello")
    assert len(matches) == 2
    assert matches[0].char_start == 0
    assert matches[0].char_end == 5
    assert matches[0].text == "Hello"
    assert matches[1].char_start == 13
    assert matches[1].char_end == 18


def test_find_case_insensitive_default():
    content = "Hello hello HELLO"
    matches = find(content, "hello")
    assert len(matches) == 3


def test_find_case_sensitive():
    content = "Hello hello HELLO"
    matches = find(content, "hello", FindOptions(case_sensitive=True))
    assert len(matches) == 1
    assert matches[0].text == "hello"


def test_find_whole_word():
    content = "cat category cat concatenate cat"
    matches = find(content, "cat", FindOptions(whole_word=True))
    assert len(matches) == 3  # not "category" or "concatenate"


def test_find_regex():
    content = "abc123 def456 ghi789"
    matches = find(content, r"\d+", FindOptions(regex=True))
    assert len(matches) == 3
    assert matches[0].text == "123"
    assert matches[1].text == "456"
    assert matches[2].text == "789"


def test_find_regex_with_groups():
    content = "2024-01-15"
    matches = find(content, r"(\d+)-(\d+)-(\d+)", FindOptions(regex=True))
    assert len(matches) == 1
    assert matches[0].groups == ("2024", "01", "15")


def test_find_empty_query():
    assert find("content", "") == []


def test_find_invalid_regex():
    assert find("content", "[invalid", FindOptions(regex=True)) == []


def test_find_no_matches():
    assert find("Hello World", "xyz") == []


def test_replace_first():
    content = "foo bar foo baz foo"
    new, count = replace(content, "foo", "qux")
    assert count == 1
    assert new == "qux bar foo baz foo"


def test_replace_all():
    content = "foo bar foo baz foo"
    new, count = replace_all(content, "foo", "qux")
    assert count == 3
    assert new == "qux bar qux baz qux"


def test_replace_case_insensitive():
    content = "Hello HELLO hello"
    new, count = replace_all(content, "hello", "hi")
    assert count == 3
    assert new == "hi hi hi"


def test_replace_case_sensitive():
    content = "Hello HELLO hello"
    new, count = replace_all(content, "hello", "hi", FindOptions(case_sensitive=True))
    assert count == 1
    assert new == "Hello HELLO hi"


def test_replace_regex():
    content = "2024-01-15"
    new, count = replace(content, r"(\d+)-(\d+)-(\d+)", r"\2/\3/\1", FindOptions(regex=True))
    assert count == 1
    assert new == "01/15/2024"


def test_replace_whole_word():
    content = "cat category cat"
    new, count = replace_all(content, "cat", "dog", FindOptions(whole_word=True))
    assert count == 2
    assert new == "dog category dog"


def test_replace_no_matches():
    new, count = replace("Hello", "xyz", "abc")
    assert count == 0
    assert new == "Hello"


def test_find_and_replace_single():
    content = "Hello World"
    result = find_and_replace(content, "World", "Universe")
    assert result["count"] == 1
    assert result["replaced"] == 1
    assert result["content"] == "Hello Universe"
    assert len(result["matches"]) == 1


def test_find_and_replace_all():
    content = "foo bar foo baz"
    result = find_and_replace(content, "foo", "qux", replace_all_matches=True)
    assert result["count"] == 2
    assert result["replaced"] == 2
    assert result["content"] == "qux bar qux baz"


def test_find_and_replace_no_matches():
    content = "Hello World"
    result = find_and_replace(content, "xyz", "abc")
    assert result["count"] == 0
    assert result["replaced"] == 0
    assert result["content"] == "Hello World"


def test_find_and_replace_regex():
    content = "2024-01-15 and 2024-12-31"
    result = find_and_replace(
        content, r"(\d+)-(\d+)-(\d+)", r"\2/\3/\1",
        FindOptions(regex=True), replace_all_matches=True,
    )
    assert result["count"] == 2
    assert result["replaced"] == 2
    assert result["content"] == "01/15/2024 and 12/31/2024"


def test_match_to_dict():
    from jarword_core.find_replace import Match
    m = Match(char_start=0, char_end=5, text="Hello", groups=("Hello",))
    d = m.to_dict()
    assert d["char_start"] == 0
    assert d["char_end"] == 5
    assert d["text"] == "Hello"
    assert d["groups"] == ["Hello"]


def test_find_options_to_dict():
    opts = FindOptions(case_sensitive=True, whole_word=True, regex=False)
    d = opts.to_dict()
    assert d["case_sensitive"] is True
    assert d["whole_word"] is True
    assert d["regex"] is False
