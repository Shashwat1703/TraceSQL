"""Databricks script boundaries and SQL text handling."""

from contextvars import ContextVar
from dataclasses import dataclass
import re

from sqlglot import exp, tokenize
from sqlglot.errors import TokenError
from sqlglot.tokens import Token, TokenType

from .report import Fragment, SourceFragment
from .static_limits import FRAGMENT_CHARS

# Request-local restoration for regenerated SQL containing parser stand-ins.
restorations = ContextVar('static_template_restorations', default=None)


def restored(text):
    slots = restorations.get()
    if slots:
        return re.sub(r':?tracesql_slot_*[0-9]+x',
                      lambda m: slots[m[0].lstrip(':')].fragment.sql
                      if m[0].lstrip(':') in slots else m[0], text)
    return text


def excerpt(sql, start, end, precision='source_excerpt'):
    if end - start > FRAGMENT_CHARS:
        end = start + FRAGMENT_CHARS
        precision += '_prefix'
    return SourceFragment(sql[start:end], precision, None, start, end)

DIALECT = "databricks"
BLOCK_STARTS = {"BEGIN", "DECLARE", "IF", "FOR", "WHILE", "LOOP", "REPEAT", "CASE"}
OPENERS = {
    TokenType.L_PAREN: TokenType.R_PAREN,
    TokenType.L_BRACE: TokenType.R_BRACE,
    TokenType.L_BRACKET: TokenType.R_BRACKET,
}
CLOSERS = frozenset(OPENERS.values())


@dataclass(frozen=True)
class Region:
    sql: str
    tokens: tuple[Token, ...]
    boundary_known: bool
    unmatched: Token | None = None


def rendered(node: exp.Expr, clause: str | None = None) -> Fragment:
    sql = restored(node.sql(dialect=DIALECT, comments=False, unsupported_level="IGNORE"))
    precision = "regenerated" if len(sql) <= FRAGMENT_CHARS else "regenerated_prefix"
    return Fragment(sql[:FRAGMENT_CHARS], precision, clause)


class Navigator:
    """Verify a regenerated token sequence against parser-anchored original tokens."""

    def __init__(self, sql, region, edits):
        self.sql = sql
        self.tokens = region.tokens
        self.base = region.tokens[0].start
        self.by_start = {}
        self.replaced = set()
        index = shift = 0
        for i, token in enumerate(region.tokens):
            while index < len(edits) and edits[index][1] <= token.start:
                start, end, width = edits[index]
                shift += width - (end - start)
                index += 1
            if index < len(edits) and edits[index][0] <= token.start:
                self.replaced.add(i)
            else:
                self.by_start[token.start - self.base + shift] = i

    def locate(self, node, fragment):
        if node is None or fragment.precision != "regenerated":
            return None
        anchors = [self.by_start.get(part.meta["start"])
                   for part in node.walk() if "start" in part.meta]
        if not anchors or None in anchors:
            return None
        try:
            needle = tokenize(fragment.sql, read=DIALECT)
        except TokenError:
            return None
        width = len(needle)
        first, last = min(anchors), max(anchors)
        candidates = []
        for i in range(max(0, last - width + 1), min(first, len(self.tokens) - width) + 1):
            if not self.replaced.isdisjoint(range(i, i + width)):
                continue
            actual = self.tokens[i:i + width]
            if all(a.token_type == b.token_type and (
                a.text == b.text or (a.token_type != TokenType.STRING
                                     and a.text.casefold() == b.text.casefold()))
                   for a, b in zip(actual, needle)):
                candidates.append((actual[0].start, actual[-1].end + 1))
        if len(candidates) == 1:
            start, end = candidates[0]
            if end - start <= FRAGMENT_CHARS:
                return excerpt(self.sql, start, end)
        return None


def statement_regions(sql: str, tokens: list[Token]):
    """Split flat scripts without guessing through scripting blocks or mismatched delimiters."""
    start = 0
    expected = []
    for index, token in enumerate(tokens):
        kind = token.token_type
        if index == start and kind != TokenType.IDENTIFIER and token.text.upper() in BLOCK_STARTS:
            yield Region(sql[token.start:], tuple(tokens[index:]), False)
            return
        if kind in OPENERS:
            expected.append(token)
        elif kind in CLOSERS:
            if not expected or OPENERS[expected.pop().token_type] != kind:
                yield Region(sql[tokens[start].start:], tuple(tokens[start:]), False, token)
                return
        elif kind == TokenType.SEMICOLON and not expected:
            if index > start:
                yield Region(sql[tokens[start].start:token.start].rstrip(), tuple(tokens[start:index]), True)
            start = index + 1
    if start < len(tokens):
        yield Region(sql[tokens[start].start:].rstrip(), tuple(tokens[start:]), not expected,
                     expected[-1] if expected else None)
