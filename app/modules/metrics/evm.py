"""EVM v1. Money in kopecks, 0/100 credit on the report date."""


def calculate(bac, pv, ev, ac):
    # BAC / CPI without rounding CPI or converting any money to float.
    eac = (2 * bac * ac + ev) // (2 * ev) if ac and ev else None
    return dict(bac=bac, pv=pv, ev=ev, ac=ac, cv=ev-ac, sv=ev-pv,
                cpi=ev/ac if ac else None, spi=ev/pv if pv else None, eac=eac)


def evaluate(items, day, actual):
    bac = pv = ev = 0
    rows = []
    for item in items:
        amount = item["amount"]
        planned = amount if item["finish"] <= day else 0
        earned = amount if item["status"] == "done" else 0
        bac += amount
        pv += planned
        ev += earned
        rows.append(dict(item, pv=planned, ev=earned))
    return dict(metrics=calculate(bac, pv, ev, actual), rows=rows)
