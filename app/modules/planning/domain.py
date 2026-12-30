from heapq import heapify, heappop, heappush
from collections import defaultdict


class InvalidPackage(ValueError):
    pass


def estimate(method, inputs):
    if method == "expert":
        return inputs["minutes"]
    if method == "analog":
        result = (inputs["minutes"] * inputs["percent"] + 50) // 100
        if result > 2**63 - 1:
            raise InvalidPackage("Оценка превышает допустимое число минут.")
        return result
    low, mode, high = inputs["optimistic"], inputs["likely"], inputs["pessimistic"]
    if not low <= mode <= high:
        raise InvalidPackage("Соблюдайте порядок оценок от оптимистичной до пессимистичной.")
    return (low + 4 * mode + high + 3) // 6


def tree(nodes):
    """Preorder for display, reversed for bottom-up totals. No recursion limit."""
    children = defaultdict(list)
    for node in nodes.values():
        children[node["parent_id"]].append(node)
    ordered = []
    stack = [(None, "")]
    while stack:
        parent, prefix = stack.pop()
        if parent is not None:
            ordered.append(nodes[parent])
        siblings = children[parent]
        for index in range(len(siblings), 0, -1):
            child = siblings[index - 1]
            child["code"] = f"{prefix}{index}"
            stack.append((child["id"], child["code"] + "."))
    if len(ordered) != len(nodes):
        raise InvalidPackage("Нельзя переместить пакет в себя, его потомка или другой проект.")
    for node in reversed(ordered):
        parts = children[node["id"]]
        node["leaf"] = not parts
        if parts:
            node["total"] = sum(part["total"] for part in parts)
            node["missing"] = sum(part["missing"] for part in parts)
        else:
            node["total"] = node["result_minutes"] or 0
            node["missing"] = int(node["result_minutes"] is None)
    return {"ordered": ordered, "total": sum(n["total"] for n in children[None]),
            "missing": sum(n["missing"] for n in children[None])}


class InvalidDependency(ValueError):
    pass


def _paths(roots, tight):
    """Iterate paths without recursion or materializing exponential branch combinations."""
    stack = [iter(roots)]
    path = []
    while stack:
        for node in stack[-1]:
            path.append(node)
            if tight[node]:
                stack.append(iter(tight[node]))
                break
            yield path.copy()
            path.pop()
        else:
            stack.pop()
            if path:
                path.pop()


def compute_cpm(durations, edges):
    """Working-day offsets from zero. Edges map (predecessor, successor) to FS lag."""
    incoming = {n: 0 for n in durations}
    outgoing = {n: {} for n in durations}
    for days in durations.values():
        if type(days) is not int or days < 0:
            raise InvalidDependency("Укажите целую неотрицательную длительность.")
    for (a, b), lag in edges.items():
        if a not in durations or b not in durations:
            raise InvalidDependency("Обе задачи должны входить в план проекта.")
        if type(lag) is not int or lag < 0:
            raise InvalidDependency("Задержка должна быть целой и неотрицательной.")
        outgoing[a][b] = lag
        incoming[b] += 1

    roots = sorted(n for n in durations if not incoming[n])
    ready = roots.copy()
    heapify(ready)
    starts = dict.fromkeys(durations, 0)
    times = {}
    while ready:
        n = heappop(ready)
        finish = starts[n] + durations[n]
        times[n] = dict(es=starts[n], ef=finish)
        for child, lag in outgoing[n].items():
            starts[child] = max(starts[child], finish + lag)
            incoming[child] -= 1
            if not incoming[child]:
                heappush(ready, child)
    if len(times) != len(durations):
        raise InvalidDependency("Зависимость создаёт цикл. Проверьте порядок задач.")

    horizon = max((t["ef"] for t in times.values()), default=0)
    for n in reversed(times):
        lf = min((times[b]["ls"] - lag for b, lag in outgoing[n].items()), default=horizon)
        ls = lf - durations[n]
        times[n].update(lf=lf, ls=ls, float=ls - times[n]["es"])

    critical = {(a, b) for (a, b), lag in edges.items()
                if times[a]["float"] == times[b]["float"] == 0
                and times[a]["ef"] + lag == times[b]["es"]}
    tight = defaultdict(list)
    for a, b in sorted(critical):
        tight[a].append(b)
    paths = _paths((n for n in roots if times[n]["float"] == 0), tight)
    return dict(times=times, horizon=horizon, critical=critical, paths=paths)
