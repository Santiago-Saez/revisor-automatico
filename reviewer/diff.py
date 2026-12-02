"""Obtención y parseo de `git diff base...HEAD`."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field


@dataclass
class Hunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[str] = field(default_factory=list)  # líneas con prefijo +,-,space

    @property
    def added_lines(self) -> list[tuple[int, str]]:
        """Devuelve [(nº línea nueva, contenido)] solo para líneas añadidas."""
        out: list[tuple[int, str]] = []
        lineno = self.new_start
        for ln in self.lines:
            if ln.startswith("+") and not ln.startswith("+++"):
                out.append((lineno, ln[1:]))
                lineno += 1
            elif ln.startswith("-") and not ln.startswith("---"):
                pass  # no avanza la numeración nueva
            else:
                lineno += 1
        return out


@dataclass
class FileDiff:
    path: str
    is_new: bool
    is_deleted: bool
    hunks: list[Hunk] = field(default_factory=list)


def get_diff(base: str = "main", staged: bool = False) -> str:
    """Devuelve el diff unificado de `base...HEAD` (o rama actual contra base)."""
    # Intentar merge-base para el caso rama vs main; caer a `git diff base` si no hay main.
    cmds = [
        ["git", "diff", f"{base}...HEAD", "--unified=3", "--no-color"],
        ["git", "diff", base, "--unified=3", "--no-color"],
    ]
    if staged:
        cmds.insert(0, ["git", "diff", "--cached", "--unified=3", "--no-color"])
    last_err = ""
    for cmd in cmds:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, check=True)
            if r.stdout.strip():
                return r.stdout
        except subprocess.CalledProcessError as e:
            last_err = e.stderr
    # Último recurso: diff sin commitear (útil en repos sin main todavía)
    try:
        r = subprocess.run(
            ["git", "diff", "--unified=3", "--no-color"],
            capture_output=True, text=True, check=True,
        )
        return r.stdout
    except subprocess.CalledProcessError:
        raise RuntimeError(f"No se pudo obtener git diff (base={base}): {last_err}")


def get_diff_range(spec: str) -> str:
    """Diff de un rango explícito (`HEAD~3..HEAD`, `main~1..main`, ...)."""
    r = subprocess.run(
        ["git", "diff", spec, "--unified=3", "--no-color"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"Rango inválido ({spec}): {r.stderr.strip()}")
    return r.stdout


def current_branch() -> str:
    r = subprocess.run(["git", "branch", "--show-current"],
                       capture_output=True, text=True)
    return r.stdout.strip() or "HEAD"


HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DIFF_RE = re.compile(r"^diff --git a/(.*?) b/(.*?)\s*$")


def parse_diff(diff_text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    hunk: Hunk | None = None

    for raw in diff_text.splitlines():
        m = DIFF_RE.match(raw)
        if m:
            current = FileDiff(path=m.group(2), is_new=False, is_deleted=False)
            files.append(current)
            hunk = None
            continue
        if raw.startswith("new file mode") and current:
            current.is_new = True
            continue
        if raw.startswith("deleted file mode") and current:
            current.is_deleted = True
            continue
        if raw.startswith("+++ ") or raw.startswith("--- "):
            continue
        hm = HUNK_RE.match(raw)
        if hm and current is not None:
            hunk = Hunk(
                old_start=int(hm.group(1)),
                old_count=int(hm.group(2) or 1),
                new_start=int(hm.group(3)),
                new_count=int(hm.group(4) or 1),
            )
            current.hunks.append(hunk)
            continue
        if hunk is not None and (raw.startswith(("+", "-", " ")) or raw == ""):
            hunk.lines.append(raw if raw else " ")
    return files
