"""Promedio con guardas (commit 3: refactor limpio, con test)."""


def promedio(valores):
    """Media aritmética; devuelve None si no hay datos."""
    if not valores:
        return None
    try:
        nums = [float(v) for v in valores]
    except (TypeError, ValueError):
        return None
    if not nums:
        return None
    return sum(nums) / len(nums)
