"""CLI: revisa `git diff base...HEAD` (o un rango) con la checklist configurable."""
from __future__ import annotations

import argparse
import json
import sys

from .diff import current_branch, get_diff, get_diff_range
from .reviewer import SEV_ORDER, load_config, render_json, render_markdown, review_diff


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Revisor de código sobre git diff (lógica, bordes, concurrencia, seguridad, tests).")
    ap.add_argument("--base", default="main", help="rama base contra la que comparar")
    ap.add_argument("--range", dest="rev_range", default=None,
                    help="rango explícito a revisar, ej. HEAD~3..HEAD")
    ap.add_argument("--last", type=int, default=None, metavar="N",
                    help="revisar los últimos N commits de la rama actual")
    ap.add_argument("--config", default="reviewer/config_default.yaml")
    ap.add_argument("--diff-file", default=None, help="usar un fichero diff en vez de git")
    ap.add_argument("--format", choices=["markdown", "json"], default=None)
    ap.add_argument("--fail-on", choices=["baja", "media", "alta", "nunca"], default=None)
    args = ap.parse_args(argv)

    try:
        cfg = load_config(args.config)
    except FileNotFoundError:
        cfg = load_config(None)
    fmt = args.format or cfg.get("salida", {}).get("formato", "markdown")
    fail_on = args.fail_on or cfg.get("salida", {}).get("fail_on", "alta")

    if args.diff_file:
        with open(args.diff_file, encoding="utf-8") as f:
            diff_text = f.read()
    elif args.last:
        try:
            diff_text = get_diff_range(f"HEAD~{args.last}..HEAD")
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 2
    elif args.rev_range:
        try:
            diff_text = get_diff_range(args.rev_range)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 2
    else:
        try:
            diff_text = get_diff(args.base)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 2
    if not diff_text.strip():
        rama = current_branch()
        print(f"Sin cambios respecto a '{args.base}' (estás en '{rama}'): nada que revisar.")
        print("Si quieres revisar commits ya integrados en esta rama, usa:")
        print("  python3 -m reviewer.cli --last 3            # últimos 3 commits")
        print("  python3 -m reviewer.cli --range HEAD~3..HEAD  # rango explícito")
        return 0

    findings = review_diff(diff_text, cfg)
    if fmt == "json":
        print(json.dumps(render_json(findings), indent=2, ensure_ascii=False))
    else:
        print(render_markdown(findings), end="")

    if fail_on != "nunca" and any(
            SEV_ORDER.get(x.severidad, 0) >= SEV_ORDER[fail_on] for x in findings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
