"""Shared Lark front end used by the NB09 editor demonstrations."""

from dataclasses import asdict, dataclass
import json
import sys

from lark import Lark
from lark.exceptions import UnexpectedCharacters, UnexpectedToken
from lark.visitors import Interpreter


grammar = r"""
    start: statement*
    ?statement: declaration | assignment | print_stmt
    declaration: LPAR DECL NAME INT RPAR
    assignment: LPAR SET NAME expr RPAR
    print_stmt: LPAR PRINT expr RPAR
    ?expr: SIGNED_INT -> number
         | NAME       -> var
         | LPAR OP expr expr RPAR -> bin_expr

    LPAR: "("
    RPAR: ")"
    DECL.2: /\bdecl\b/
    SET.2: /\bset\b/
    PRINT.2: /\bprint\b/
    INT.2: /\bint\b/
    OP: /[+-]/
    NAME: /\b[a-zA-Z_][a-zA-Z0-9_]*\b/
    SIGNED_INT: /[+-]?[0-9]+/
    %import common.WS
    %ignore WS
"""

parser = Lark(grammar, parser="lalr", lexer="basic", propagate_positions=True)


@dataclass
class Diagnostic:
    message: str
    line: int
    column: int
    end_line: int
    end_column: int
    phase: str
    code: str
    severity: str = "error"

    def to_dict(self):
        return asdict(self)


def parse_document(text):
    try:
        return parser.parse(text), []
    except UnexpectedCharacters as error:
        return None, [Diagnostic(
            f"Unexpected character {error.char!r}.",
            error.line, error.column, error.line, error.column + 1,
            phase="lexical", code="unexpected-character",
        )]
    except UnexpectedToken as error:
        token = error.token
        if token.type == "$END":
            line = text.count("\n") + 1
            column = len(text.rsplit("\n", 1)[-1]) + 1
            message, span, code = "Unexpected end of input.", (line, column, line, column), "unexpected-end"
        else:
            message = f"Unexpected {token.type} {str(token)!r}."
            span, code = (token.line, token.column, token.end_line, token.end_column), "unexpected-token"
        if error.expected:
            message += f" Expected: {', '.join(sorted(error.expected))}."
        return None, [Diagnostic(message, *span, phase="syntactic", code=code)]


def syntax_diagnostics(text):
    return parse_document(text)[1]


def semantic_diagnostic(token, message, code, severity="error"):
    return Diagnostic(
        message, token.line, token.column, token.end_line, token.end_column,
        phase="semantic", code=code, severity=severity,
    )


def outline_symbol(tree, name):
    return {
        "name": str(name),
        "line": tree.meta.line, "column": tree.meta.column,
        "end_line": tree.meta.end_line, "end_column": tree.meta.end_column,
        "name_line": name.line, "name_column": name.column,
        "name_end_line": name.end_line, "name_end_column": name.end_column,
    }


class FrontendAnalysis(Interpreter):
    """Visit statements in order and collect editor results."""

    def __init__(self):
        self.declarations = {}
        self.read_names = set()
        self.diagnostics = []
        self.symbols = []
        self.references = []

    def start(self, tree):
        self.visit_children(tree)
        for name, token in self.declarations.items():
            if name not in self.read_names:
                self.diagnostics.append(semantic_diagnostic(
                    token, f"'{name}' is never read.", "unused-declaration", "warning",
                ))

    def declaration(self, tree):
        name = tree.children[2]
        if str(name) in self.declarations:
            self.diagnostics.append(semantic_diagnostic(
                name, f"'{name}' is already declared.", "duplicate-declaration",
            ))
        else:
            self.declarations[str(name)] = name
        self.symbols.append(outline_symbol(tree, name))

    def assignment(self, tree):
        target = tree.children[2]
        if str(target) not in self.declarations:
            self.diagnostics.append(semantic_diagnostic(
                target, f"'{target}' is not declared.", "undeclared-name",
            ))
        self.visit(tree.children[3])

    def print_stmt(self, tree):
        self.visit_children(tree)

    def bin_expr(self, tree):
        self.visit_children(tree)

    def var(self, tree):
        name = tree.children[0]
        self.read_names.add(str(name))
        declaration = self.declarations.get(str(name))
        self.references.append((name, declaration))
        if declaration is None:
            self.diagnostics.append(semantic_diagnostic(
                name, f"'{name}' is not declared.", "undeclared-name",
            ))


def inspect_tree(tree):
    analysis = FrontendAnalysis()
    analysis.visit(tree)
    return analysis


def semantic_diagnostics(tree):
    return inspect_tree(tree).diagnostics


def analyze(text):
    tree, diagnostics = parse_document(text)
    if diagnostics:
        return diagnostics
    return semantic_diagnostics(tree)


def document_symbols(text):
    """Return a flat outline of declarations with source and selection ranges."""
    tree, diagnostics = parse_document(text)
    if diagnostics:
        return []

    return inspect_tree(tree).symbols


def hover_text(text, line, character):
    """Return hover text at a zero-based position, or None if no symbol is there."""
    tree, diagnostics = parse_document(text)
    if diagnostics:
        return None

    for name, declaration in inspect_tree(tree).references:
        start = name.column - 1
        end = name.end_column - 1
        if name.line - 1 == line and start <= character < end:
            if declaration is not None:
                return (
                    f"`{name}`: `int`\n\n"
                    f"Declared at line {declaration.line}."
                )
    return None


def main():
    text = sys.stdin.read()
    if "--symbols" in sys.argv[1:]:
        print(json.dumps(document_symbols(text)))
    else:
        print(json.dumps([diagnostic.to_dict() for diagnostic in analyze(text)]))


if __name__ == "__main__":
    main()
