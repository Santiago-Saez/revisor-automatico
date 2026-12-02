"""Expande cada hunk a la función completa que lo contiene (Python vía AST)."""
from __future__ import annotations

import ast
import io
import subprocess
import tokenize
from dataclasses import dataclass


@dataclass
class FunctionContext:
    name: str
    start: int
    end: int
    source: str


def _file_at_revision(path: str) -> list[str] | None:
    """Contenido actual del fichero en disco (nueva versión). None si borrado."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return None


def _python_functions(lines: list[str]) -> list[FunctionContext]:
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError:
        return []
    out: list[FunctionContext] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", node.lineno)
            src = "\n".join(lines[node.lineno - 1 : end])
            out.append(FunctionContext(node.name, node.lineno, end, src))
    return out


def enclosing_function(path: str, lineno: int) -> FunctionContext | None:
    lines = _file_at_revision(path)
    if not lines or not path.endswith(".py"):
        return None
    best: FunctionContext | None = None
    for fn in _python_functions(lines):
        if fn.start <= lineno <= fn.end:
            if best is None or (fn.end - fn.start) < (best.end - best.start):
                best = fn  # la más interna
    return best


def expand_context(path: str, lineno: int, extra: int = 5) -> tuple[str, int, int]:
    """Devuelve (código, inicio, fin): función completa si existe, si no ventana ±extra."""
    fn = enclosing_function(path, lineno)
    if fn:
        return fn.source, fn.start, fn.end
    lines = _file_at_revision(path)
    if not lines:
        return "", lineno, lineno
    s = max(1, lineno - extra)
    e = min(len(lines), lineno + extra)
    return "\n".join(lines[s - 1 : e]), s, e


def regiones_string_multilinea(path: str) -> tuple[set[int], set[int]]:
    """(líneas interiores, líneas de apertura) de strings multilínea (.py).

    El código aparente dentro de esos strings (p. ej. un diff de ejemplo con
    `/` o `verify=False` en un test) no es código real: se excluye del análisis.
    """
    if not path.endswith(".py"):
        return set(), set()
    try:
        with open(path, "rb") as f:
            toks = tokenize.tokenize(f.readline)
            dentro: set[int] = set()
            aperturas: set[int] = set()
            for t in toks:
                if t.type == tokenize.STRING and t.end[0] > t.start[0]:
                    aperturas.add(t.start[0])
                    dentro.update(range(t.start[0] + 1, t.end[0] + 1))
            return dentro, aperturas
    except (OSError, SyntaxError, tokenize.TokenError, IndentationError):
        return set(), set()
