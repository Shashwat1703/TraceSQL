"""Structural checks at the point where the pinned dialect parsers still have source evidence."""

from dataclasses import dataclass

from sqlglot import exp
from sqlglot.dialects.duckdb import DuckDB
from sqlglot.tokens import TokenType as T

from .report import Gap, SourceFragment
from .static_limits import FRAGMENT_CHARS


@dataclass(frozen=True, kw_only=True)
class SyntaxGap(Gap):
    diagnostic_code: str
    category: str
    guidance: str
    statement_id: str | None


@dataclass(frozen=True)
class SyntaxLocation(SourceFragment):
    line: int = 1
    column: int = 1
    end_line: int = 1
    end_column: int = 1


def location(sql, start, end, precision):
    if not 0 <= start <= end <= len(sql) or end - start > FRAGMENT_CHARS:
        return None

    def coordinates(offset):
        return sql.count("\n", 0, offset) + 1, offset - sql.rfind("\n", 0, offset)

    return SyntaxLocation(sql[start:end], precision, None, start, end,
                          *coordinates(start), *coordinates(end))


MESSAGES = {
    "reserved_table_alias": ("This unquoted word is reserved in relation alias position.",
                             "Choose an ordinary name or quote the alias in the submitted dialect."),
    "wildcard_alias": ("A star projection cannot take a column alias in this dialect.",
                       "Use FROM to name the input, or alias a single output expression."),
    "missing_projection": ("SELECT requires an output expression.", "Supply a projection after SELECT."),
    "empty_projection_item": ("A projection list contains an empty item.",
                              "Supply the expression or remove the extra comma."),
    "empty_function_argument": ("A function argument is missing before a comma.",
                                "Supply the argument or remove the extra comma."),
    "missing_join_condition": ("The explicit ON clause requires a condition.", "Supply the join predicate."),
    "missing_where_condition": ("WHERE requires a condition.", "Supply the filter predicate."),
    "missing_having_condition": ("HAVING requires a condition.", "Supply the group filter predicate."),
    "empty_join_using": ("USING requires a join column.", "Name the shared join column or columns."),
    "using_parentheses": ("JOIN USING requires a parenthesized column list.", "Enclose the shared columns in parentheses."),
    "empty_using_item": ("A join column is missing at this separator.", "Supply a column or remove the extra comma."),
    "invalid_using_item": ("JOIN USING requires a single unqualified column name per item.",
                           "Use the shared column name, or express a comparison with ON."),
    "empty_group_item": ("A grouping item is missing at this separator.", "Supply a grouping expression or remove the extra comma."),
    "empty_order_item": ("An ordering item is missing at this separator.", "Supply an ordering expression or remove the extra comma."),
    "trailing_function_comma": ("The function argument list ends with a comma.", "Supply the final argument or remove the comma."),
    "trailing_projection_comma": ("A comma ends the projection before FROM.", "Supply the final projection or remove the comma."),
    "missing_table_alias": ("The explicit table AS clause requires a name.", "Supply the relation alias or remove AS."),
    "empty_group_by": ("GROUP BY requires a grouping element.", "Supply the grouping expression."),
    "missing_alias": ("AS requires an alias here.", "Supply an output name or remove AS."),
    "scalar_cte_body": ("The CTE contains a scalar where a query is required.", "Supply a query in the CTE."),
    "unmatched_delimiter": ("A query delimiter is unmatched.", "Check the opening and closing delimiters."),
}


class Malformed(ValueError):
    def __init__(self, code, token, *, insertion=False, single=True):
        super().__init__(code)
        self.code = code
        self.token = token
        self.insertion = insertion
        self.single = single

    def gap(self, legacy_code, statement_id, fragment):
        detail, guidance = MESSAGES[self.code]
        return SyntaxGap(legacy_code, fragment, detail, diagnostic_code=self.code,
                         category="malformed_sql", guidance=guidance, statement_id=statement_id)


def parser_gap(code, detail, statement_id=None, fragment=None):
    return SyntaxGap(code, fragment, detail, diagnostic_code=code, category="parser_failure",
                     guidance="Check the statement against the configured dialect's syntax.",
                     statement_id=statement_id)


class StructuralChecks:
    """Use SQLGlot expression parsing in both dialects, before its permissive defaults."""

    strict_trailing_commas = False
    _inside_join = False
    # Databricks' documented words requiring backticks for a table alias.
    reserved_table_aliases = frozenset("""
        anti cross except full inner intersect join lateral left mask minus natural on right semi union using
    """.split())

    def _parse_join(self, *args, **kwargs):
        previous = self._inside_join
        self._inside_join = True
        try:
            return super()._parse_join(*args, **kwargs)
        finally:
            self._inside_join = previous

    def _require_item(self, code):
        if self._curr.token_type == T.COMMA:
            self._invalid(code, self._curr)

    def _parse_grouping_element(self):
        self._require_item("empty_group_item")
        separator = self._prev
        item = super()._parse_grouping_element()
        if (item is None and separator.token_type == T.COMMA and self._curr.token_type == T.WITH
                and self._next.token_type in (T.ROLLUP, T.CUBE)):
            self._invalid("empty_group_item", separator)
        return item

    def _parse_grouping_set(self):
        self._require_item("empty_group_item")
        separator = self._prev
        parenthesized = self._curr.token_type == T.L_PAREN
        item = super()._parse_grouping_set()
        if self.strict_trailing_commas and item is None and separator.token_type == T.COMMA:
            self._invalid("empty_group_item", separator)
        if parenthesized and item is not None:
            self._check_group_closer()
        return item

    def _parse_cube_or_rollup(self, with_prefix=False):
        item = super()._parse_cube_or_rollup(with_prefix)
        if item is not None and not with_prefix:
            self._check_group_closer()
        return item

    def _check_group_closer(self):
        if self.strict_trailing_commas and self._prev.token_type == T.R_PAREN and self._index >= 2:
            separator = self._tokens[self._index - 2]
            if separator.token_type == T.COMMA:
                self._invalid("empty_group_item", separator)

    def _parse_ordered(self, parse_method=None):
        self._require_item("empty_order_item")
        separator = self._prev
        item = super()._parse_ordered(parse_method)
        if self.strict_trailing_commas and item is None and separator.token_type == T.COMMA:
            self._invalid("empty_order_item", separator)
        return item

    def _parse_table_alias(self, alias_tokens=None):
        prefix = self._curr
        explicit = prefix.token_type == T.ALIAS
        name_token = self._next if explicit else prefix
        if (isinstance(self.dialect, DuckDB) and name_token
                and self.sql[name_token.start:name_token.start + 1] == "`"):
            self.raise_error("Backtick relation aliases are outside the DuckDB parser profile")
        result = super()._parse_table_alias(alias_tokens)
        # SQLGlot also uses this routine with ID_VAR_TOKENS for the CTE
        # declaration name. The relation alias rule does not apply there.
        if (result is not None and isinstance(result.this, exp.Identifier)
                and alias_tokens is not self.ID_VAR_TOKENS
                and result.name.lower() in self.reserved_table_aliases):
            if not result.this.quoted:
                self._invalid("reserved_table_alias", name_token)
            if not isinstance(self.dialect, DuckDB) and name_token.token_type == T.STRING:
                self.raise_error("The configured dialect requires a delimited alias identifier")
        if explicit and (result is not None or self._prev is prefix):
            if result is None or result.this is None:
                self._invalid("missing_table_alias", prefix)
            if isinstance(result.this, exp.Identifier):
                # Explicit AS lets SQLGlot coerce even numbers and punctuation into
                # Identifier nodes. Keep lexer-recognized names and contextual words.
                name_like = (name_token.token_type in (T.VAR, T.IDENTIFIER, T.STRING)
                             or name_token.text.isidentifier())
                if not result.name or not name_like:
                    self._invalid("missing_table_alias", name_token)
        return result

    def _parse_function_args(self, alias=False):
        args = super()._parse_function_args(alias)
        if self.strict_trailing_commas and self._prev.token_type == T.COMMA and self._curr.token_type == T.R_PAREN:
            self._invalid("trailing_function_comma", self._prev)
        return args

    def _invalid(self, code, token=None, *, insertion=False):
        raise Malformed(code, token, insertion=insertion, single=len(self._chunks) == 1)

    def _warn_unsupported(self):
        # Upstream's fallback logs the caller's SQL. Report the coverage boundary instead.
        pass

    def _projection_item(self):
        if self._curr.token_type == T.COMMA:
            self._invalid("empty_projection_item", self._curr)
        return self._parse_expression()

    def _parse_projections(self):
        prefix = self._prev
        expressions = self._parse_csv(self._projection_item)
        if self.strict_trailing_commas and self._prev.token_type == T.COMMA and self._curr.token_type == T.FROM:
            self._invalid("trailing_projection_comma", self._prev)
        if not expressions:
            if self._curr.token_type == T.DISTINCT and not self._next:
                prefix = self._curr
            elif self._curr and self._curr.token_type not in (T.FROM, T.R_PAREN, T.WHERE, T.UNION):
                self.raise_error("Expected a projection")
            self._invalid("missing_projection", prefix, insertion=True)
        return expressions, None

    def _parse_lambda(self, alias=False):
        # SQLGlot calls this for each ordinary function argument, including empty slots.
        if self._curr.token_type == T.COMMA:
            self._invalid("empty_function_argument", self._curr)
        return super()._parse_lambda(alias=alias)

    def _parse_disjunction(self):
        prefix = self._prev
        predicate = super()._parse_disjunction()
        if predicate is None and self._prev is prefix:
            code = {T.ON: "missing_join_condition", T.WHERE: "missing_where_condition",
                    T.HAVING: "missing_having_condition"}.get(prefix.token_type)
            if code:
                self._invalid(code, prefix)
        return predicate

    def _parse_using_identifiers(self):
        prefix = self._prev
        if not self._inside_join:
            columns = super()._parse_using_identifiers()
            if not columns:
                self._invalid("empty_join_using", prefix)
            return columns
        if self._curr.token_type != T.L_PAREN:
            self._invalid("using_parentheses", prefix)

        def column():
            self._require_item("empty_using_item")
            if self.strict_trailing_commas and self._curr.token_type == T.R_PAREN and self._prev.token_type == T.COMMA:
                self._invalid("empty_using_item", self._prev)
            if self._curr.token_type == T.R_PAREN:
                return None
            token = self._curr
            if (token.token_type in (T.COLON, T.PLACEHOLDER, T.PARAMETER)
                    or (token.text.upper() == "IDENTIFIER" and self._next.token_type == T.L_PAREN)):
                self.raise_error("A runtime-dependent USING column could not be assessed")
            item = self._parse_id_var(any_token=False)
            if item is None and isinstance(self.dialect, DuckDB) and token.token_type == T.STRING:
                item = self._parse_string_as_identifier()
            if not isinstance(item, exp.Identifier) or token.token_type == T.NUMBER:
                self._invalid("invalid_using_item", token)
            if self._curr.token_type not in (T.COMMA, T.R_PAREN):
                self._invalid("invalid_using_item", self._curr)
            return item

        columns = self._parse_wrapped_csv(column)
        if not columns:
            self._invalid("empty_join_using", prefix)
        return columns

    def _parse_group(self, skip_group_by_token=False):
        prefix = self._prev if skip_group_by_token else self._curr
        start = self._index
        group = super()._parse_group(skip_group_by_token)
        if group is not None:
            # Only inspect parentheses belonging to grouping lists or grouping
            # tuples. Expression and function argument lists have their own parser.
            lists = []
            for index in range(start, self._index):
                token = self._tokens[index]
                prev = self._tokens[index - 1].token_type if index else None
                if token.token_type == T.L_PAREN:
                    lists.append(prev in (T.ROLLUP, T.CUBE, T.GROUPING_SETS) or
                                 ((not lists or lists[-1]) and prev in (T.GROUP_BY, T.COMMA, T.L_PAREN)))
                elif token.token_type == T.R_PAREN and lists:
                    lists.pop()
                elif token.token_type == T.COMMA and lists and lists[-1] and prev in (T.L_PAREN, T.COMMA):
                    self._invalid("empty_group_item", token)
        if self.strict_trailing_commas and group is not None and self._prev.token_type == T.COMMA:
            self._invalid("empty_group_item", self._prev)
        if group is not None and not any(group.args.values()) and "all" not in group.args:
            self._invalid("empty_group_by", prefix)
        return group

    def _parse_alias(self, this, explicit=False):
        prefix = self._curr
        if (explicit and this is None and prefix.token_type == T.COMMA
                and self._prev.token_type in (T.L_PAREN, T.COMMA)):
            # The IF function parses its arguments as explicitly aliasable expressions.
            self._invalid("empty_function_argument", prefix)
        result = super()._parse_alias(this, explicit)
        if this is not None and result is this and prefix.token_type == T.ALIAS and self._prev is prefix:
            self._invalid("missing_alias", prefix)
        return result

    def _parse_cte(self):
        cte = super()._parse_cte()
        if isinstance(cte, exp.CTE) and isinstance(cte.this, (exp.Column, exp.Literal, exp.Binary,
                                                               exp.Boolean, exp.Null, exp.AggFunc)):
            self._invalid("scalar_cte_body")
        return cte


class DiagnosticDuckDBParser(StructuralChecks, DuckDB.Parser):
    # DuckDB 2.0.1: reserved and type/function keywords disallowed in
    # relation alias position. Regression checks use the original engine grammar.
    reserved_table_aliases = frozenset("""
        all analyse analyze and anti any array as asc asof asymmetric at authorization binary both by case cast
        check collate collation column concurrently constraint create cross default deferrable desc describe
        distinct do else end except false fetch for foreign freeze from full glob group having ilike in initially
        inner intersect into is isnull join lambda lateral leading left like limit natural not notnull null offset
        on only or order outer overlaps pivot pivot_longer pivot_wider placing positional primary qualify references
        returning right select semi show similar some summarize symmetric table tablesample then to trailing true
        union unique unpack unpivot using variadic verbose when where window with
    """.split())


def duckdb_parse(sql, tokens=None):
    dialect = DuckDB()
    return DiagnosticDuckDBParser(dialect=dialect).parse(
        dialect.tokenize(sql) if tokens is None else tokens, sql,
    )


def native_gap(error, legacy_code, sql):
    if isinstance(error, Malformed):
        token = error.token
        fragment = None
        if token is not None:
            start, end = token.start, token.end + 1
            fragment = location(sql, end if error.insertion else start, end,
                                "insertion_boundary" if error.insertion else "exact_token")
        return error.gap(legacy_code, "s1" if error.single else None, fragment)
    return parser_gap(legacy_code, str(error))
