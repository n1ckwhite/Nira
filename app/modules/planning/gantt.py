from datetime import date, timedelta
from itertools import islice

from .domain import InvalidDependency, compute_cpm


def calendar_plan(origin, durations, edges):
    """CPM uses exclusive finish offsets. Display the last occupied workday."""
    cpm = compute_cpm(durations, edges)
    anchor = date.fromisoformat(origin)

    def workday(offset):
        weeks, weekday = divmod(min(anchor.weekday(), 5) + offset, 5)
        return (anchor + timedelta(days=7 * weeks + weekday - anchor.weekday())).isoformat()

    items = {}
    try:
        for i, t in cpm["times"].items():
            items[i] = dict(start=workday(t["es"]), finish=workday(max(t["es"], t["ef"] - 1)),
                            milestone=durations[i] == 0, critical=t["float"] == 0, links=[])
    except OverflowError as exc:
        raise InvalidDependency("Срок выходит за пределы календаря. Проверьте длительности и задержки.") from exc
    for (a, b), lag in edges.items():
        items[b]["links"].append((a, lag, (a, b) in cpm["critical"]))
    return items, list(islice(cpm["paths"], 21))


def timeline(rows):
    """One continuous calendar axis, independent of the number of days in view."""
    spans = [row[k] for row in rows for k in ("plan", "baseline", "actual") if row[k]]
    if not spans:
        return None
    first = min(s["start"] for s in spans)
    last = max(s["finish"] or s["start"] for s in spans)
    origin = date.fromisoformat(first)
    scale = 100 / ((date.fromisoformat(last) - origin).days + 1)
    for span in spans:
        start = date.fromisoformat(span["start"])
        end = date.fromisoformat(span["finish"]) if span["finish"] else start
        span["left"] = round((start - origin).days * scale, 6)
        span["width"] = round(((end - start).days + 1) * scale, 6)
    return first, last
