def add_tax(subtotal: float, rate: float) -> float:
    return round(subtotal * (1 + rate), 2)
