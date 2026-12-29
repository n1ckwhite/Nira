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
