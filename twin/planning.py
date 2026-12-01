"""Deterministic route selection with explicit units and stable route-ID ties."""
from heapq import heappop, heappush
from .topology import opposite


def plan_paths(layout, train, spec, timings):
    start, departure = spec["start"], spec.get("exit_side", "?")
    if start not in layout.blocks or departure not in ("+", "-", "?"):
        raise ValueError(f"Invalid start for {train}")
    if "paths" in spec:
        paths = spec["paths"]
        if not paths or any(not isinstance(p, list) for p in paths):
            raise ValueError("paths must contain route-ID lists")
        for path in paths:
            block, side = start, departure
            for rid in path:
                r = layout.routes[rid]
                if not r.operational or r not in layout.options(block, side):
                    raise ValueError(f"Disconnected route {rid} for {train}")
                block, side = r.end, opposite(r.arrival)
            if "goal" in spec and block != spec["goal"]:
                raise ValueError("Path misses specified goal")
        return tuple(tuple(p) for p in paths)
    metric = spec.get("metric", "hops")
    if metric not in ("hops", "seconds"):
        raise ValueError(f"Unknown metric {metric}")
    todo = [(0, (), start, departure)]
    visited = set()
    while todo:
        cost, path, block, side = heappop(todo)
        if block == spec["goal"]:
            return (path,)
        if (block, side) in visited:
            continue
        visited.add((block, side))
        for r in layout.options(block, side):
            if not r.operational:
                continue
            weight = 1
            if metric == "seconds":
                profile = timings.get(train, r.id, spec.get("speed"))
                if not profile:
                    continue
                weight = profile["median"]
            heappush(todo, (cost + weight, path + (r.id,), r.end, opposite(r.arrival)))
    raise ValueError(f"No {metric} path for {train} to {spec['goal']}")
