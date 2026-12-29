from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP


def suggest_price(cost, shipping, commission, retention, target, rounding):
    """Devuelve precio y ganancia por unidad en la moneda del producto."""
    cost, shipping, commission, retention, target, step = (
        Decimal(str(value)) for value in
        (cost, shipping, commission, retention, target, rounding)
    )
    if cost <= 0:
        return "missing", 0.0, 0.0
    available = 100 - commission - retention
    goal = cost * target / 100
    fixed = cost + shipping + goal
    if available <= 0 or min(commission, retention, shipping, target) < 0:
        return "invalid", 0.0, 0.0

    def money(amount, mode=ROUND_HALF_UP):
        return (amount / step).to_integral_value(rounding=mode) * step

    price = money(fixed * 100 / available, ROUND_CEILING)
    # Los dos cargos se redondean por separado, igual que en la orden.
    for _ in range(2):
        profit = (price - cost - shipping - money(price * commission / 100)
                  - money(price * retention / 100))
        if profit >= goal:
            break
        # Una unidad de redondeo cubre la suma de ambos errores máximos.
        price = money((fixed + step) * 100 / available, ROUND_CEILING)
    return "ok", float(price), float(money(profit))
