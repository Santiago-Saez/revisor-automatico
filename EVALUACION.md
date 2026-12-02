# Evaluación: 3 commits reales vs revisor

Metodología: `git diff <commit>~1 <commit> > cN.diff` + `python3 -m reviewer.cli
--diff-file cN.diff`. Cada hallazgo se juzga manualmente como **útil** (lo
corregiría en una review real) o **ruido**.

## C1 `143802f` feat(auth) — 6 hallazgos, 6 útiles (100%)

| Hallazgo | Útil |
|---|---|
| Secreto hardcodeado (alta) | ✅ sí — hay que rotar esa key |
| `eval()` de input (alta) | ✅ sí — RCE |
| `except: pass` multilínea (alta) | ✅ sí — solo detectado tras corregir el bug del revisor |
| `verify=False` (alta) | ✅ sí — MITM |
| `== True` (media) | ✅ sí |
| Falta test | ✅ sí |

## C2 `0726009` feat(worker) — 13 hallazgos, 12 útiles (~92%)

Detecta: mutable por defecto, `range(len())`, thread sin lock/join,
`global` con carreras, `[0]` sin guarda, `d[k]` sin `.get` (×2),
división por cero, `requests`+`sleep` bloqueantes en `async`, `async` sin
`await` en `poll_status`, falta test. **Ruido (1)**: `async sin await` en
`noop_handler`, un handler trivial donde el `async` puede ser por interfaz.

Bugs del revisor encontrados y corregidos gracias a esta evaluación:
`except:` multilínea no detectado, `[0]` encadenado (`job["steps"][0]`),
división con patrón demasiado estrecho, FP `print(` confundido con `int(`,
URL confundida con división.

## C3 `bf54574` refactor(stats) — 0 hallazgos ✅

Código limpio con guardas + tests: el revisor calla en vez de inventar.
El filtro de ruido funciona.

## Total: 18/19 útiles (~95%), 0 comentarios de estilo.
