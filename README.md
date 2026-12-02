# Revisor automático sobre git diff

Revisa la rama actual contra `main`: analiza por fichero, expande cada cambio a la
**función completa** (Python vía AST) y aplica una checklist configurable.

## Uso

```bash
pip install -r requirements.txt
python3 -m reviewer.cli --base main                  # rama actual vs main (flujo con ramas)
python3 -m reviewer.cli --last 3                     # últimos 3 commits (todo en main)
python3 -m reviewer.cli --range HEAD~3..HEAD         # rango explícito
python3 -m reviewer.cli --diff-file /tmp/cambio.diff # sin git
python3 -m reviewer.cli --base main --format json --fail-on alta
```

## Checklist (`reviewer/config_default.yaml`)

| Categoría | Qué mira |
|---|---|
| `logica` | `except: pass`, `== True`, mutable por defecto, `is` vs `==`, `range(len())` |
| `casos_limite` | `[0]` sin guarda, división por cero, `int()` sin try, `d[k]` sin `.get` |
| `concurrencia` | `global`, threads sin lock, bloqueantes en `async`, `async` sin `await` |
| `seguridad` | `eval/exec`, `pickle`, `shell=True`, secretos, `verify=False`, SQL, `random` para secretos |
| `tests` | fuente cambiada sin test en el diff |

## Filtro de ruido

- Solo se miran **líneas añadidas**.
- Cada hallazgo tiene `severidad` + `confianza`; se descartan bajo el umbral
  (`severidad_minima`, `confianza_minima`).
- Si no hay nada serio, la salida dice *"sin hallazgos serios"* en vez de inventar.
- Nunca reporta estilo (lo cubre el linter).

## Salida

`fichero:línea [categoría/severidad] título + explicación`. Exit code 1 si hay
hallazgo ≥ `fail_on` (para CI).
