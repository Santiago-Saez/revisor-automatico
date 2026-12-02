from demo.clean import promedio


def test_promedio_basico():
    assert promedio([2, 4]) == 3.0


def test_promedio_vacio():
    assert promedio([]) is None


def test_promedio_invalido():
    assert promedio(["x", None]) is None
