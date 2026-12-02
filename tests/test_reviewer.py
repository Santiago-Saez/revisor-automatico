"""Regresión: los casos de la evaluación deben seguir detectándose (y sin FPs)."""
from reviewer import checks
from reviewer.diff import parse_diff
from reviewer.reviewer import aplicar_filtro, load_config, review_diff


def titulos(findings):
    return {(f.file, f.line, f.titulo) for f in findings}


def test_except_multilinea():
    func = "def login(u):\n    try:\n        r = eval(u)\n    except:\n        pass\n    return r"
    assert any(t == "Excepción silenciada"
               for t, *_ in checks.check_logica("except:", func))


def test_print_no_es_int():
    # `print(` contiene `int(`: no debe confundirse con conversión numérica
    assert checks.check_casos_limite("    print(event)", "def h(e):\n    print(e)") == []


def test_indice_encadenado():
    func = "def run(j):\n    first = job[\"steps\"][0]\n    return first"
    out = checks.check_casos_limite('    first = job["steps"][0]', func)
    assert any(t == "Acceso a [0] sin comprobar vacío" for t, *_ in out)


def test_division_sin_guarda():
    func = "def r(j):\n    ratio = job[\"done\"] / job[\"total\"]\n    return ratio"
    out = checks.check_casos_limite('    ratio = job["done"] / job["total"]', func)
    assert any(t == "División sin guarda de cero" for t, *_ in out)


def test_url_no_es_division():
    func = "def f(u):\n    r = requests.get(f\"https://x/{u}\", verify=False)\n    return r"
    out = checks.check_casos_limite('    r = requests.get(f"https://x/{u}", verify=False)', func)
    assert all(t != "División sin guarda de cero" for t, *_ in out)


def test_codigo_limpio_sin_hallazgos():
    diff = """diff --git a/demo/clean.py b/demo/clean.py
new file mode 100644
--- /dev/null
+++ b/demo/clean.py
@@ -0,0 +1,3 @@
+def promedio(v):
+    if not v:
+        return None
+    return sum(v) / len(v)
diff --git a/tests/test_clean.py b/tests/test_clean.py
new file mode 100644
--- /dev/null
+++ b/tests/test_clean.py
@@ -0,0 +1,2 @@
+def test_x():
+    assert True
"""
    cfg = load_config("reviewer/config_default.yaml")
    assert review_diff(diff, cfg) == []


def test_parse_diff_lineas_anadidas():
    files = parse_diff(
        "diff --git a/f.py b/f.py\n"
        "@@ -1,2 +1,3 @@\n"
        " ctx\n"
        "-old\n"
        "+new1\n"
        "+new2\n")
    assert files[0].hunks[0].added_lines == [(2, "new1"), (3, "new2")]


def test_string_una_linea_no_es_codigo():
    # `eval(` dentro de un literal no debe contar
    assert checks.check_seguridad('    x = "r = eval(u)"') == []


def test_pathlib_no_es_division():
    # `tmp_path / "f.py"` une rutas, no divide
    func = "def t(p):\n    q = tmp_path / \"f.py\"\n    return q"
    out = checks.check_casos_limite('    q = tmp_path / "f.py"', func)
    assert all(t != "División sin guarda de cero" for t, *_ in out)


def test_split_cero_es_seguro():
    # str.split / re.split nunca devuelven lista vacía: [0] no puede fallar
    func = "def c(s):\n    a = re.split(r'x', s, maxsplit=1)[0]\n    return a"
    out = checks.check_casos_limite(
        "    a = re.split(r'x', s, maxsplit=1)[0]", func)
    assert all(t != "Acceso a [0] sin comprobar vacío" for t, *_ in out)


def test_multilinea_no_es_codigo(tmp_path):
    from reviewer.context import regiones_string_multilinea

    p = tmp_path / "fix.py"
    p.write_text('diff = """\n+ a / b\n+ verify=False\n"""\nreal = a / b\n')
    dentro, aperturas = regiones_string_multilinea(str(p))
    assert dentro == {2, 3, 4} and aperturas == {1}  # la línea con código real queda fuera
