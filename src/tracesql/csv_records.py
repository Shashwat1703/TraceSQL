"""Strict, streaming CSV records with bounded field and column storage."""

from collections.abc import Iterable, Iterator


class CsvRecordError(ValueError):
    def __init__(self, code: str, detail: str, record: int):
        super().__init__(detail)
        self.code = code
        self.record = record


def csv_records(
    chunks: Iterable[str], max_columns: int, max_field_chars: int,
) -> Iterator[tuple[str, ...]]:
    """Decode comma-separated records and preserve newlines inside quoted fields."""
    fields: list[str] = []
    field: list[str] = []
    state = "start"
    record = 1
    skip_lf = False
    for chunk in chunks:
        for char in chunk:
            if skip_lf:
                skip_lf = False
                if char == "\n":
                    continue
            if char == "\x00":
                raise CsvRecordError("nul_character", "Remove the NUL character from this record.", record)
            if state == "quoted":
                if char == '"':
                    state = "closed"
                    continue
            elif char == ",":
                if len(fields) + 1 >= max_columns:
                    raise CsvRecordError("column_limit", f"Use at most {max_columns} columns.", record)
                fields.append("".join(field))
                field.clear()
                state = "start"
                continue
            elif char in "\r\n":
                cells = () if state == "start" and not fields else (*fields, "".join(field))
                yield cells
                fields.clear()
                field.clear()
                state = "start"
                record += 1
                skip_lf = char == "\r"
                continue
            elif char == '"' and state == "start":
                state = "quoted"
                continue
            elif char == '"' and state == "closed":
                state = "quoted"
            elif char == '"' or state == "closed":
                raise CsvRecordError("invalid_quoting", "Quote the entire field and double embedded quotes.", record)
            else:
                state = "plain"

            if len(field) >= max_field_chars:
                raise CsvRecordError(
                    "field_limit", f"Use at most {max_field_chars} characters per field.", record,
                )
            field.append(char)

    if state == "quoted":
        raise CsvRecordError("invalid_quoting", "Close the quoted field before the end of the file.", record)
    if state != "start" or fields:
        yield (*fields, "".join(field))
