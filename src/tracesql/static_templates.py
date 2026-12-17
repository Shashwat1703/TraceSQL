"""Recognize bounded template tokens without expanding user input."""

import re
from dataclasses import dataclass, field

from sqlglot.tokens import TokenType as T

from .report import Gap, Template
from .static_sql import Region, excerpt

NAME = r"[A-Za-z_][A-Za-z_0-9]*"
BRACED = rf"(?:\{{\{{\s*{NAME}\s*\}}\}}|\$?\{{\s*{NAME}\s*\}})"
SLOT = re.compile(BRACED)
IDENTIFIER = re.compile(rf"(?:{BRACED}|[\w$])+")
SCALAR_PREFIX = {
    T.EQ, T.NEQ, T.GT, T.GTE, T.LT, T.LTE, T.PLUS, T.DASH, T.STAR, T.SLASH,
    T.THEN, T.ELSE, T.LIMIT,
}


@dataclass
class Prepared:
    sql: str
    slots: dict[str, Template]
    gap: Gap | None = None
    edits: list[tuple[int, int, int]] = field(default_factory=list)

    def original_token(self, source, region, token):
        """Invert parser coordinates only for spans wholly in unchanged source text."""
        shift = region.tokens[0].start
        for start, end, width in self.edits:
            parser_start = start - shift
            if token.end < parser_start:
                break
            if token.start < parser_start + width:
                return None
            shift += end - start - width
        start, end = token.start + shift, token.end + 1 + shift
        if (0 <= token.start <= token.end < len(self.sql)
                and source[start:end] == self.sql[token.start:token.end + 1]
                and any(t.start == start and t.end + 1 == end and t.token_type == token.token_type
                        for t in region.tokens)):
            return start, end
        return None


def prepare(sql: str, region: Region) -> Prepared:
    tokens = region.tokens
    token_ends = {t.end + 1: i + 1 for i, t in enumerate(tokens)}
    reserved = set(re.findall(r"tracesql_slot[0-9]+x", sql.lower()))
    slot_number = 0
    slots = {}
    pieces = []
    edits = []
    cursor = region.tokens[0].start

    def substitute(start, end, kind):
        nonlocal cursor, slot_number
        key = f"tracesql_slot{slot_number}x"
        while key in reserved:
            slot_number += 1
            key = f"tracesql_slot{slot_number}x"
        slot_number += 1
        slots[key] = Template(kind, excerpt(sql, start, end), (
            "opaque_relation" if kind == "identifier" else "unbound_parameter"
        ))
        replacement = key if kind == "identifier" else ":" + key
        pieces.extend((sql[cursor:start], replacement))
        edits.append((start, end, len(replacement)))
        cursor = end

    def component(i):
        if i >= len(tokens):
            return i
        token = tokens[i]
        if token.token_type == T.COLON and i + 1 < len(tokens):
            name = tokens[i + 1]
            if name.start == token.end + 1 and re.fullmatch(NAME, name.text):
                return i + 2
        if token.token_type == T.IDENTIFIER:
            return i + 1
        match = IDENTIFIER.match(sql, token.start)
        if match:
            return token_ends.get(match.end(), i)
        return i

    def unsupported(start, end):
        return Prepared("", slots, Gap("unsupported_template", excerpt(sql, start, end)))

    i = 0
    while i < len(tokens):
        token = tokens[i]
        prev = tokens[i - 1].token_type if i else None
        if prev in (T.FROM, T.JOIN):
            end = component(i)
            while end > i and end < len(tokens) and tokens[end].token_type == T.DOT:
                next_end = component(end + 1)
                if next_end == end + 1:
                    break
                end = next_end
            if end > i:
                # Inspect each component so that a comment between names stays inert.
                if any(t.token_type in (T.L_BRACE, T.COLON) or
                       (t.token_type == T.IDENTIFIER and SLOT.search(t.text))
                       for t in tokens[i:end]):
                    substitute(token.start, tokens[end - 1].end + 1, "identifier")
                    i = end
                    continue
        if token.token_type in (T.L_BRACE, T.PARAMETER):
            match = SLOT.match(sql, token.start)
            end = token_ends.get(match.end()) if match else None
            if not end or prev not in SCALAR_PREFIX:
                return unsupported(token.start, match.end() if match else tokens[-1].end + 1)
            substitute(token.start, match.end(), "value")
            i = end
            continue
        if token.token_type == T.COLON and i + 1 < len(tokens):
            name = tokens[i + 1]
            if (prev in SCALAR_PREFIX | {T.SELECT, T.COMMA, T.L_PAREN}
                    and name.start == token.end + 1 and re.fullmatch(NAME, name.text)):
                kind = ("identifier_argument" if prev == T.L_PAREN and i >= 2 and
                        tokens[i - 2].text.upper() == "IDENTIFIER" else "value")
                substitute(token.start, name.end + 1, kind)
                i += 2
                continue
        i += 1
    pieces.append(sql[cursor:tokens[0].start + len(region.sql)])
    return Prepared("".join(pieces), slots, edits=edits)
