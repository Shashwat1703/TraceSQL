"""In-process budgets for one parser-only investigation."""

INPUT_BYTES = 32 * 1024
STATEMENTS = 8
TOKENS = 4096
NESTING = 32
AST_NODES = 4096
AST_DEPTH = 64
SCOPES = 128
EDGES = 256
FINDINGS = 128
FRAGMENT_CHARS = 512
REPORT_BYTES = 256 * 1024


class LimitExceeded(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def check(value, maximum, code):
    if value > maximum:
        raise LimitExceeded(code)
