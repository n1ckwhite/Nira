from bisect import bisect_right
from datetime import date
from itertools import islice

from .domain import InvalidDependency, compute_cpm


def calendar_plan(origin, durations, edges, overrides=None):
    """CPM uses exclusive finish offsets. Display the last occupied workday."""
    cpm = compute_cpm(durations, edges)
    # Ordinal 1 is Monday. Count working days through each exception, then
    # jump whole weeks from the last exception preceding the requested day.
    def weekdays(n):
        weeks, remainder = divmod(n, 7)
        return weeks * 5 + min(remainder, 5)

    before = date.fromisoformat(origin).toordinal() - 1
    counts, ends = [0], [before]
    for key, minutes in sorted((overrides or {}).items()):
        n = date.fromisoformat(key).toordinal()
        if n <= before:
            continue
        counts.append(counts[-1] + weekdays(n - 1) - weekdays(ends[-1]) + int(minutes > 0))
        ends.append(n)

    def workday(offset):
        i = bisect_right(counts, offset) - 1
        weeks, weekday = divmod(weekdays(ends[i]) + offset - counts[i], 5)
        n = weeks * 7 + weekday + 1
        if i + 1 < len(ends):
            n = min(n, ends[i + 1])  # A working weekend can precede Monday.
        if n > date.max.toordinal():
            raise OverflowError
        return date.fromordinal(n).isoformat()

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
