from calendar import monthrange
from datetime import date, timedelta


class CapacityError(ValueError):
    pass


def default_minutes(day):
    return 480 if day.weekday() < 5 else 0


def period(day, view):
    if view == "week":
        first = day - timedelta(days=day.weekday())
        last = min(first.toordinal() + 6, date.max.toordinal())
    else:
        first = day.replace(day=1)
        last = first.toordinal() + monthrange(day.year, day.month)[1] - 1
    return [date.fromordinal(n) for n in range(first.toordinal(), last + 1)]


def capacity(workday, entries):
    totals = dict(vacation=0, sick=0, meeting=0, other=0, overtime=0, allocation=0)
    end = 0
    for entry in sorted(entries, key=lambda e: e["start_minute"]):
        kind = entry["kind"]
        totals[kind] += entry["minutes"]
        if kind == "meeting":
            if entry["start_minute"] < end:
                raise CapacityError("Встречи пересекаются. Проверьте расписание во всех проектах.")
            end = entry["start_minute"] + entry["minutes"]
    absence = totals["vacation"] + totals["sick"]
    if workday + totals["overtime"] > 1440 or absence > 1440:
        raise CapacityError("В сутках не более 1440 минут.")
    regular = max(0, workday - absence) - totals["meeting"] - totals["other"]
    available = max(0, regular) + totals["overtime"]
    free = available - totals["allocation"]
    # Overtime can cover allocations, but cannot cover excess regular commitments.
    deficit = max(0, -regular) + max(0, -free)
    if deficit > 0:
        raise CapacityError(f"Перегрузка на {deficit} мин. Сократите распределение или занятость.")
    return dict(totals, workday=workday, available=available, free=free)
