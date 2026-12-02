"""Orquesta diff -> contexto -> reglas -> filtro de ruido -> informe."""
from __future__ import annotations

import fnmatch
import re

import yaml

from . import checks
from .checks import Finding, sin_strings
from .context import expand_context, regiones_string_multilinea
from .diff import FileDiff, parse_diff

SEV_ORDER = {"baja": 0, "media": 1, "alta": 2}


def load_config(path: str | None) -> dict:
    default = {
        "checklist": {c: {"enabled": True} for c in checks.CATEGORIAS},
        "filtros": {"severidad_minima": "media", "confianza_minima": 0.6,
                    "excluir_estilo": True, "excluir_patrones": []},
        "contexto": {"lineas_extra": 5, "funcion_completa": True},
        "salida": {"formato": "markdown", "fail_on": "alta"},
    }
    if not path:
        return default
    with open(path, encoding="utf-8") as f:
        user = yaml.safe_load(f) or {}
    # merge superficial
    for k, v in user.items():
        if isinstance(v, dict) and k in default:
            default[k].update(v)
        else:
            default[k] = v
    return default


def _excluido(path: str, patrones: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, p) for p in patrones)


def _es_test(path: str) -> bool:
    p = path.lower()
    return ("test" in p) or p.startswith("tests/") or p.endswith("_test.py")


def _es_fuente(path: str) -> bool:
    return path.endswith((".py", ".js", ".ts", ".go", ".java", ".rb"))


def review_diff(diff_text: str, config: dict) -> list[Finding]:
    files: list[FileDiff] = parse_diff(diff_text)
    checklist = config.get("checklist", {})
    extra = config.get("contexto", {}).get("lineas_extra", 5)
    patrones = config.get("filtros", {}).get("excluir_patrones", [])

    enabled = {c for c in checks.CATEGORIAS
               if checklist.get(c, {}).get("enabled", True)}

    findings: list[Finding] = []
    toca_test = any(_es_test(f.path) for f in files)

    for f in files:
        if _excluido(f.path, patrones) or f.is_deleted:
            continue
        if not _es_fuente(f.path):
            continue
        en_string, aperturas = regiones_string_multilinea(f.path)
        for hunk in f.hunks:
            for lineno, contenido in hunk.added_lines:
                if not contenido.strip() or contenido.strip().startswith(("#", "//")):
                    continue
                if lineno in en_string:
                    continue  # dentro de docstring/fixture: no es código real
                code = contenido
                if lineno in aperturas:
                    # la línea abre un multilínea: solo vale lo previo a `"""/'''`
                    code = re.split(r'"""|' + "'''", sin_strings(contenido), maxsplit=1)[0]
                    if not code.strip():
                        continue
                func_src, _, _ = expand_context(f.path, lineno, extra)
                base = func_src if func_src else contenido
                match_src = sin_strings(base)  # las guardas dentro de strings no cuentan

                candidatos: list[tuple[str, tuple]] = []
                if "logica" in enabled:
                    for r in checks.check_logica(code, match_src):
                        candidatos.append(("logica", r))
                if "casos_limite" in enabled:
                    for r in checks.check_casos_limite(code, match_src):
                        candidatos.append(("casos_limite", r))
                if "concurrencia" in enabled:
                    for r in checks.check_concurrencia(code, match_src):
                        candidatos.append(("concurrencia", r))
                if "seguridad" in enabled:
                    for r in checks.check_seguridad(code):
                        candidatos.append(("seguridad", r))

                for cat, (titulo, expl, sev, conf) in candidatos:
                    findings.append(Finding(f.path, lineno, cat, sev, conf,
                                            titulo, expl, base[:1500]))
    # Regla de tests: un hallazgo por fichero fuente si no hay tests en el diff
    if "tests" in enabled and not toca_test:
        for f in files:
            if _es_fuente(f.path) and not _es_test(f.path) and f.hunks \
                    and not _excluido(f.path, patrones):
                titulo, expl, sev, conf = checks.check_tests(f.path)  # type: ignore[misc]
                findings.append(Finding(f.path, f.hunks[0].new_start, "tests",
                                        sev, conf, titulo, expl, ""))

    return aplicar_filtro(findings, config)


def aplicar_filtro(findings: list[Finding], config: dict) -> list[Finding]:
    filtros = config.get("filtros", {})
    sev_min = SEV_ORDER.get(filtros.get("severidad_minima", "media"), 1)
    conf_min = float(filtros.get("confianza_minima", 0.6))
    vistos: set[tuple] = set()
    out: list[Finding] = []
    for x in findings:
        if SEV_ORDER.get(x.severidad, 0) < sev_min:
            continue
        if x.confianza < conf_min:
            continue
        key = (x.file, x.line, x.titulo)
        if key in vistos:
            continue
        vistos.add(key)
        out.append(x)
    out.sort(key=lambda x: (x.file, x.line))
    return out


def render_markdown(findings: list[Finding]) -> str:
    if not findings:
        return ("## Revisor: sin hallazgos serios\n\n"
                "No se detectaron problemas de lógica, casos límite, concurrencia, "
                "seguridad ni falta de tests por encima del umbral. "
                "No se reporta estilo (lo cubre el linter).\n")
    lines = [f"## Revisor: {len(findings)} hallazgo(s)\n"]
    for x in findings:
        lines.append(
            f"- **{x.file}:{x.line}** [{x.categoria}/{x.severidad}] "
            f"**{x.titulo}** (conf. {x.confianza:.2f})\n  {x.explicacion}")
    return "\n".join(lines) + "\n"


def render_json(findings: list[Finding]) -> list[dict]:
    return [vars(x) for x in findings]
