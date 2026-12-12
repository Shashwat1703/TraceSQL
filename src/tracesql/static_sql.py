"""Databricks script boundaries and SQL text handling."""

from dataclasses import dataclass

from sqlglot import exp
from sqlglot.tokens import Token, TokenType

from .report import Fragment, Gap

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


def rendered(node: exp.Expr, clause: str | None = None) -> Fragment:
    return Fragment(node.sql(dialect=DIALECT, comments=False), "regenerated", clause)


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
            expected.append(OPENERS[kind])
        elif kind in CLOSERS:
            if not expected or expected.pop() != kind:
                yield Region(sql[tokens[start].start:], tuple(tokens[start:]), False)
                return
        elif kind == TokenType.SEMICOLON and not expected:
            if index > start:
                yield Region(sql[tokens[start].start:token.start].rstrip(), tuple(tokens[start:index]), True)
            start = index + 1
    if start < len(tokens):
        yield Region(sql[tokens[start].start:].rstrip(), tuple(tokens[start:]), not expected)


def relation_templates(sql: str, tokens: tuple[Token, ...]) -> tuple[dict[str, str], Gap | None]:
    """Recognize a whole relation placeholder in the feasibility profile."""
    fragments = {}
    for index, token in enumerate(tokens):
        kind = token.token_type
        if kind == TokenType.PARAMETER and token.text == "$":
            return {}, Gap("unsupported_template", Fragment(sql[token.start:tokens[-1].end + 1], "source_excerpt"))
        window = tokens[index:index + 5]
        kinds = tuple(part.token_type for part in window)
        if kinds[:2] != (TokenType.L_BRACE, TokenType.L_BRACE):
            continue
        simple = kinds == (
            TokenType.L_BRACE, TokenType.L_BRACE, TokenType.VAR, TokenType.R_BRACE, TokenType.R_BRACE,
        )
        follows_relation = index > 0 and tokens[index - 1].token_type in {TokenType.FROM, TokenType.JOIN}
        followed_by_dot = index + 5 < len(tokens) and tokens[index + 5].token_type == TokenType.DOT
        if not simple or not follows_relation or followed_by_dot:
            end = next(
                (part.end for part in tokens[index:] if part.token_type == TokenType.R_BRACE),
                token.end,
            )
            end += sql[end + 1:end + 2] == "}"
            return {}, Gap("unsupported_template", Fragment(sql[token.start:end + 1], "source_excerpt"))
        fragments[window[2].text.lower()] = sql[token.start:window[-1].end + 1]
    return fragments, None
