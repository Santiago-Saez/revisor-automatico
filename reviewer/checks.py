"""Reglas de la checklist. Cada regla devuelve hallazgos sobre líneas añadidas.

Diseño anti-ruido:
- Solo se inspeccionan líneas AÑADIDAS por el diff (no el fichero entero).
- Cada hallazgo trae severidad + confianza; el filtro descarta lo dudoso.
- Prohibido reportar estilo (longitud de línea, comillas, imports, formato).
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Finding:
    file: str
    line: int
    categoria: str   # logica | casos_limite | concurrencia | seguridad | tests
    severidad: str   # baja | media | alta
    confianza: float
    titulo: str
    explicacion: str
    codigo: str = ""  # fragmento de contexto (función completa)


# ---------- helpers ----------
def _has(pattern: str, code: str) -> bool:
    return re.search(pattern, code) is not None


# ---------- reglas por categoría ----------
def check_logica(line: str, func_src: str) -> list[tuple[str, str, str, float]]:
    """-> [(titulo, explicacion, severidad, confianza)]"""
    out = []
    s = sin_strings(line.strip())
    # `except: pass` en una línea (raro) o partido en dos líneas (lo habitual)
    if re.search(r"except\s*(Exception)?\s*:\s*pass\b", s):
        out.append(("Excepción silenciada",
                    "El `except: pass` oculta errores de lógica y hace el fallo invisible. "
                    "Registra/loguea o relanza, o captura la excepción concreta.",
                    "alta", 0.9))
    elif re.match(r"except\s*(Exception)?\s*:\s*(#.*)?$", s):
        if re.search(r"except\s*(Exception)?\s*:\s*(#.*)?\n\s*pass\b", func_src):
            out.append(("Excepción silenciada",
                        "El bloque `except:` solo hace `pass`: oculta errores de lógica "
                        "y hace el fallo invisible. "
                        "Registra/loguea o relanza, o captura la excepción concreta.",
                        "alta", 0.9))
    if re.match(r".*==\s*True\b|.*==\s*False\b|.*!=\s*True\b|.*!=\s*False\b", s):
        out.append(("Comparación redundante/frágil con booleano",
                    "Usar `== True/False` falla con truthy values (1, 'x', numpy.bool_). "
                    "Preferir `if cond:` / `if not cond:` o `is True` si el tipo importa.",
                    "media", 0.85))
    if re.search(r"def\s+\w+\s*\([^)]*=\s*(\[\]|\{\})", s):
        out.append(("Argumento mutable por defecto",
                    "La lista/dict por defecto se comparte entre llamadas y acumula estado. "
                    "Usar `None` y crear dentro: `def f(x=None): x = x or []`.",
                    "alta", 0.9))
    if re.search(r"\bis\s+\d+\b|\bis\s+'[^']+'|\bis\s+\"[^\"]+\"", s):
        out.append(("`is` usado para comparar valores",
                    "`is` compara identidad, no igualdad; funciona por casualidad por interning. "
                    "Usar `==` para valores.",
                    "media", 0.8))
    if re.search(r"range\s*\(\s*len\s*\(", s):
        out.append(("Posible off-by-one / iteración frágil",
                    "`range(len(x))` invita a errores de índice. Preferir `enumerate(x)` "
                    "y revisar límites si hay `+1/-1` cerca.",
                    "media", 0.65))
    if re.search(r"return\s+None\s+if|if\s+\w+\s+is\s+None", func_src) is None and _has(
            r"\breturn\b", func_src) and s.startswith("return"):
        pass  # sin regla: evitamos inventar
    return out


def check_casos_limite(line: str, func_src: str) -> list[tuple[str, str, str, float]]:
    out = []
    raw = line.strip()
    s = sin_strings(raw)
    # [0] encadenado (job["steps"][0]) o directo: `]`/`"` antes de `[` también vale.
    # Se excluye `.split(...)[0]`: split nunca devuelve lista vacía.
    if re.search(r"\[\s*0\s*\]", s) and not re.search(
            r"\.split\s*\(.*\)\s*\[\s*0\s*\]", s):
        if not re.search(r"if\s+.*:.*|try\s*:| or \[\]| if \w+", func_src.split(s)[0][-200:]):
            if not re.search(r"if\s*\([^)]*len|if\s+\w+\s*:|if\s+len\(|try\s*:|\blen\s*\(\s*\w+\s*\)\s*>\s*0", func_src):
                out.append(("Acceso a [0] sin comprobar vacío",
                            "Si la lista viene vacía lanza `IndexError`. "
                            "Comprobar `if items:` o manejar el caso vacío.",
                            "media", 0.7))
    # división: cualquier `/ expr` sin guarda de cero en la función (ignora URLs
    # y el operador `/` de pathlib: `tmp_path / "f.py"` une rutas, no divide)
    if ("://" not in s and not re.search(r"/\s*['\"]|['\"]\s*/", raw)
            and re.search(r"/\s*(?=[A-Za-z0-9_(\['\"])", s) and not s.strip().startswith("#")):
        if not re.search(r"!=\s*0|>\s*0|ZeroDivision|try\s*:| or 0\b|if\s+\w+", func_src):
            out.append(("División sin guarda de cero",
                        "El divisor podría ser 0 y lanzar `ZeroDivisionError`. "
                        "Validar antes o capturar la excepción.",
                        "media", 0.65))
    if re.search(r"\bint\s*\(\w|float\s*\(\w", s) and not re.search(r"try\s*:|isdigit|isnumeric", func_src):
        out.append(("Conversión numérica sin validar entrada",
                    "`int()/float()` lanza `ValueError` con entrada no numérica/None. "
                    "Validar o envolver en try/except.",
                    "media", 0.65))
    if re.search(r"\.get\(\s*['\"]\w+['\"]\s*\)", s) and re.search(r"\[['\"]", func_src):
        pass
    if re.search(r"\w+\.split\(\)\[|\.strip\(\)", s):
        pass
    # key/index access sin .get / try en dicts
    if re.search(r"\w+\[['\"][^'\"]*['\"]\]", s):
        if not re.search(r"\.get\(|\bin\s+\w+|try\s*:|KeyError", func_src):
            out.append(("Acceso a dict sin `.get` ni guarda",
                        "Acceso directo `d[k]` lanza `KeyError` si falta la clave. "
                        "Usar `.get(k)` con default o comprobar pertenencia.",
                        "media", 0.6))
    return out


def check_concurrencia(line: str, func_src: str) -> list[tuple[str, str, str, float]]:
    out = []
    s = sin_strings(line.strip())
    if re.search(r"global\s+\w+", s):
        out.append(("Estado global mutable",
                    "`global` + escritura desde varias hebras/requests produce carreras. "
                    "Encapsular en clase, usar lock o contexto por request.",
                    "media", 0.7))
    if re.search(r"threading\.Thread\(|ThreadPoolExecutor|multiprocessing", s):
        if not re.search(r"Lock\(|RLock|Semaphore|join\(\)|Queue", func_src):
            out.append(("Hilo/process-pool sin sincronización visible",
                        "Se lanzan hilos/procesos sin lock/join/cola visibles en la función. "
                        "Revisar carreras y terminación.",
                        "media", 0.65))
    if re.search(r"async\s+def", func_src) and re.search(
            r"(requests\.get|time\.sleep\s*\(|open\s*\()", s):
        out.append(("Llamada bloqueante dentro de `async`",
                    "Operación bloqueante en corrutina: bloquea el event loop. "
                    "Usar equivalente async (`httpx/aiohttp`, `await asyncio.sleep`).",
                    "media", 0.75))
    if re.search(r"await\s+\w+", s) is None and re.search(r"async\s+def\s+\w+", s):
        # def async sin await en la línea: posible olvido (solo si la función no tiene ningún await)
        if "await" not in func_src:
            out.append(("Función `async` sin ningún `await`",
                        "Si no hay nada asíncrono, el `async` es engañoso o falta un `await` "
                        "(futura corrutina nunca ejecutada).",
                        "media", 0.7))
    return out


def check_seguridad(line: str) -> list[tuple[str, str, str, float]]:
    out = []
    s = sin_strings(line.strip())
    raw = line.strip()  # secreto y SQL viven dentro de strings: se miran en crudo
    if re.search(r"\beval\s*\(|\bexec\s*\(", s):
        out.append(("`eval/exec` con entrada potencialmente externa",
                    "Ejecución arbitraria de código: RCE si la entrada es controlable. "
                    "Usar `ast.literal_eval` o un parser/dispatch explícito.",
                    "alta", 0.9))
    if re.search(r"pickle\.loads?\(|yaml\.load\s*\(\s*\w+\s*\)", s):
        out.append(("Deserialización insegura",
                    "`pickle/yaml.load` ejecuta código al deserializar. "
                    "Usar `json` o `yaml.safe_load` y validar esquema.",
                    "alta", 0.85))
    if re.search(r"shell\s*=\s*True|os\.system\s*\(|subprocess\.(call|run|Popen)\s*\(.*shell", s):
        out.append(("Comando shell con posible inyección",
                    "`shell=True/os.system` con interpolación permite inyección de comandos. "
                    "Usar lista de args sin shell y validar la entrada.",
                    "alta", 0.85))
    if re.search(r"(password|passwd|secret|api[_-]?key|token)\s*=\s*['\"][^'\"]+['\"]", raw, re.I):
        out.append(("Secreto hardcodeado",
                    "Credencial en el código: queda en git para siempre. "
                    "Mover a variable de entorno/secret manager y rotar.",
                    "alta", 0.9))
    if re.search(r"verify\s*=\s*False", s):
        out.append(("Verificación TLS desactivada",
                    "`verify=False` expone a MITM. Activar verificación o pinnear CA.",
                    "alta", 0.9))
    if re.search(r"f['\"]SELECT|f['\"]INSERT|f['\"]UPDATE|f['\"]DELETE|%s.*%|"
                 r"\.format\(.*\)\s*$", raw, re.I) and re.search(r"SELECT|INSERT|UPDATE|DELETE|execute\s*\(", raw, re.I):
        out.append(("Posible inyección SQL",
                    "SQL construido por interpolación. Usar consultas parametrizadas.",
                    "alta", 0.75))
    if re.search(r"random\.random|random\.choice", s) and re.search(
            r"token|password|secret|otp|session", s, re.I):
        out.append(("Aleatorio no criptográfico para secreto",
                    "`random` es predecible. Usar `secrets` para tokens/passwords.",
                    "media", 0.8))
    return out


def check_tests(path: str) -> tuple[str, str, str, float] | None:
    """Un hallazgo por fichero fuente sin test tocado (se resuelve a nivel de diff)."""
    return ("Falta test para código cambiado",
            f"`{path}` cambia lógica pero el diff no incluye ningún test que lo cubra. "
            "Añadir/actualizar test del comportamiento nuevo y del caso límite.",
            "media", 0.6)


CATEGORIAS = ("logica", "casos_limite", "concurrencia", "seguridad", "tests")


def sin_strings(line: str) -> str:
    """Devuelve la línea con el contenido de literales '...'/"..." vaciado.

    Evita confundir código dentro de strings (p. ej. fixtures de tests como
    `"r = eval(u)"`) con código real. No toca el código fuera de strings.
    """
    out = re.sub(r"'(?:\\.|[^'\\])*'", "''", line)
    out = re.sub(r'"(?:\\.|[^"\\])*"', '""', out)
    return out
