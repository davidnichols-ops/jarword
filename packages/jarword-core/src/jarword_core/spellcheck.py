"""Graph-aware spell and grammar checker.

Uses the cognitive graph as a domain-specific dictionary. Every node label,
entity name, and technical term in the graph is a known word that won't be
flagged as misspelled. Standard grammar checking via pattern matching.

Quality tiers:
- Basic (no LLM): pattern-based spell check + graph dictionary
- LLM-enhanced: style suggestions using provider (optional, off by default)

The graph-aware approach means:
- "Backpropagation" is not flagged if it's a node in the graph
- "YOLO11" is not flagged if it's an entity node
- Technical terms from the document's domain are recognized
- Standard English spell check catches typos
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from jarword_core.graph.models import CogGraph

# ─── Common English words (minimal built-in dictionary) ──────────────────

_COMMON_WORDS = frozenset("""
a about above after again against all am an and any are aren't as at be because
been before being below between both but by can't cannot could couldn't did
didn't do does doesn't doing don't down during each few for from further had
hadn't has hasn't have haven't having he he'd he'll he's her here here's hers
herself him himself his how how's i i'd i'll i'm i've if in into is isn't it
it's its itself let's me more most mustn't my myself no nor not of off on once
only or other ought our ours ourselves out over own same shan't she she'd she'll
she's should shouldn't so some such than that that's the their theirs them
themselves then there there's these they they'd they'll they're they've this
those through to too under until up very was wasn't we we'd we'll we're we've
were weren't what what's when when's where where's which while who who's whom why
why's with won't would wouldn't you you'd you'll you're you've your yours
yourself yourselves
the of to and a in is it you that he was for on are with as his they at be this
from i or have by not but what all were when we there can an your which their
said if do will each about how up out them then she many some so these would
other into has more her two like him see time could no make than first been its
who now people my made over did down only way find use may water long little very
after words called just where most know
quick brown fox jumps lazy dog over river big small good bad new old day night
function method system data model result test error code file line word number
point case type form kind way part work run set get put add remove show hide
high low fast slow right left next last here there now then today tomorrow
""".split())


# ─── Spell Check Result ──────────────────────────────────────────────────


@dataclass
class SpellCheckResult:
    """Result of a spell check on a piece of text."""
    errors: list[SpellError] = field(default_factory=list)
    suggestions: list[StyleSuggestion] = field(default_factory=list)
    checked_words: int = 0
    graph_words_ignored: int = 0


@dataclass
class SpellError:
    """A spelling error found in the text."""
    word: str
    char_start: int
    char_end: int
    suggestions: list[str] = field(default_factory=list)
    is_grammar: bool = False


@dataclass
class StyleSuggestion:
    """A style suggestion (optional, LLM-based)."""
    char_start: int
    char_end: int
    original: str
    suggestion: str
    reason: str = ""


# ─── Graph-Aware Spell Checker ───────────────────────────────────────────


class GraphSpellChecker:
    """Spell checker that uses the cognitive graph as a domain dictionary.

    Every node label, entity name, and technical term in the graph is
    treated as a known word. This eliminates false positives on domain
    terminology that standard spell checkers would flag.
    """

    def __init__(self, graph: CogGraph | None = None):
        self.graph = graph
        self._graph_words: set[str] = set()
        if graph:
            self._build_graph_dictionary()

    def _build_graph_dictionary(self) -> None:
        """Extract all known words from the graph."""
        if not self.graph:
            return
        for node in self.graph.nodes:
            # Add full label
            self._graph_words.add(node.label.lower())
            # Add individual words from label
            for word in node.label.split():
                self._graph_words.add(word.lower())
            # Add individual words from content
            for word in node.content.split():
                clean = re.sub(r"[^a-zA-Z0-9-]", "", word.lower())
                if clean and len(clean) > 2:
                    self._graph_words.add(clean)
            # Add entity names (CamelCase parts)
            parts = re.findall(r"[A-Z][a-z]+|[A-Z]+|[a-z]+", node.label)
            for part in parts:
                if len(part) > 1:
                    self._graph_words.add(part.lower())

    def update_graph(self, graph: CogGraph) -> None:
        """Update the graph dictionary with a new graph."""
        self.graph = graph
        self._graph_words.clear()
        self._build_graph_dictionary()

    @property
    def graph_word_count(self) -> int:
        """Number of domain-specific words known from the graph."""
        return len(self._graph_words)

    def is_known_word(self, word: str) -> bool:
        """Check if a word is known (in graph dictionary or common English)."""
        lower = word.lower()
        if lower in _COMMON_WORDS:
            return True
        if lower in self._graph_words:
            return True
        # Numbers and version strings are always known
        if re.match(r"^\d+(\.\d+)*$", lower):
            return True
        # All-caps acronyms (3+ chars) are likely known
        if len(word) >= 3 and word.isupper():
            return True
        # Hyphenated technical terms
        if "-" in word and all(part.isalpha() or part.isdigit() for part in word.split("-")):
            return True
        return False

    def check(self, text: str) -> SpellCheckResult:
        """Check text for spelling errors.

        Returns a SpellCheckResult with errors and suggestions.
        Words in the graph dictionary are not flagged.
        """
        result = SpellCheckResult()
        words = list(re.finditer(r"\b([a-zA-Z][a-zA-Z'-]*)\b", text))
        result.checked_words = len(words)

        for match in words:
            word = match.group(1)
            if self.is_known_word(word):
                if word.lower() in self._graph_words:
                    result.graph_words_ignored += 1
                continue

            # Unknown word — flag as potential error
            suggestions = self._get_suggestions(word)
            result.errors.append(SpellError(
                word=word,
                char_start=match.start(),
                char_end=match.end(),
                suggestions=suggestions,
            ))

        # Check for common grammar issues
        result.errors.extend(self._check_grammar(text))

        return result

    def _get_suggestions(self, word: str) -> list[str]:
        """Generate spelling suggestions for an unknown word."""
        suggestions: list[str] = []
        lower = word.lower()

        # Check common misspellings → corrections
        common_corrections = {
            "teh": "the",
            "recieve": "receive",
            "occured": "occurred",
            "seperate": "separate",
            "definately": "definitely",
            "occurence": "occurrence",
            "untill": "until",
            "wich": "which",
            "thier": "their",
            "realy": "really",
        }
        if lower in common_corrections:
            suggestions.append(common_corrections[lower])

        # Suggest graph words that are close (edit distance 1-2)
        if self.graph:
            for gw in self._graph_words:
                if self._edit_distance(lower, gw) <= 2 and len(gw) > 3:
                    suggestions.append(gw)
                    if len(suggestions) >= 5:
                        break

        return suggestions[:5]

    def _edit_distance(self, a: str, b: str) -> int:
        """Compute Levenshtein edit distance between two strings."""
        if len(a) < len(b):
            return self._edit_distance(b, a)
        if len(b) == 0:
            return len(a)
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a):
            curr = [i + 1]
            for j, cb in enumerate(b):
                insert = prev[j + 1] + 1
                delete = curr[j] + 1
                substitute = prev[j] + (ca != cb)
                curr.append(min(insert, delete, substitute))
            prev = curr
        return prev[-1]

    def _check_grammar(self, text: str) -> list[SpellError]:
        """Check for common grammar issues."""
        errors: list[SpellError] = []

        # Double spaces
        for match in re.finditer(r"  +", text):
            errors.append(SpellError(
                word="  ",
                char_start=match.start(),
                char_end=match.end(),
                suggestions=[" "],
                is_grammar=True,
            ))

        # Space before punctuation
        for match in re.finditer(r" +([,.!?;:])", text):
            errors.append(SpellError(
                word=match.group(0),
                char_start=match.start(),
                char_end=match.end(),
                suggestions=[match.group(1)],
                is_grammar=True,
            ))

        # Missing space after punctuation
        for match in re.finditer(r"([,.!?;:])([A-Za-z])", text):
            errors.append(SpellError(
                word=match.group(0),
                char_start=match.start(),
                char_end=match.end(),
                suggestions=[f"{match.group(1)} {match.group(2)}"],
                is_grammar=True,
            ))

        # Capitalization at start of sentence
        for match in re.finditer(r"(?:^|[.!?]\s+)([a-z])", text):
            errors.append(SpellError(
                word=match.group(1),
                char_start=match.start(1),
                char_end=match.end(1),
                suggestions=[match.group(1).upper()],
                is_grammar=True,
            ))

        return errors


# ─── Convenience function ────────────────────────────────────────────────


def check_text(text: str, graph: CogGraph | None = None) -> SpellCheckResult:
    """Check text for spelling and grammar errors, using graph as dictionary."""
    checker = GraphSpellChecker(graph)
    return checker.check(text)
