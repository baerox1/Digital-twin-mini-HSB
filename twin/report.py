"""Portable HTML route map, planned paths and evidence timeline."""
from html import escape
from pathlib import Path


def table(head, rows):
    def cells(tag, items):
        return "<tr>" + "".join(f"<{tag}>{escape(str(s))}</{tag}>" for s in items) + "</tr>"
    return "<table>" + cells("th", head) + "".join(cells("td", row) for row in rows) + "</table>"


def route_map(layout, twin, rows):
    """Schematic of the test area, ordered by minimum hops from any start."""
    from collections import deque
    starts = {s["start"] for s in twin.specs.values()}
    planned = {rid for paths in twin.paths.values() for p in paths for rid in p}
    seen = {c[0] for row in rows for c in row["candidates"]}
    selected = starts | seen | {layout.routes[r].end for r in planned}
    selected |= {r.end for b in selected for r in layout.outgoing.get(b, ())}
    depth = {b: 0 for b in starts}
    queue = deque(sorted(starts))
    while queue:
        b = queue.popleft()
        for r in layout.outgoing.get(b, ()):
            if r.end in selected and r.end not in depth:
                depth[r.end] = depth[b] + 1
                queue.append(r.end)
    positions = {}
    counts = {}
    for block in sorted(selected):
        col = depth.get(block, 0)
        row = counts.get(col, 0)
        counts[col] = row + 1
        positions[block] = (85 + col * 185, 35 + row * 65)
    width = max(x for x, y in positions.values()) + 85
    height = max(y for x, y in positions.values()) + 35
    parts = [f'<svg role="img" aria-label="Blockschema des Fahrbereichs" '
             f'viewBox="0 0 {width} {height}" style="width:100%;max-height:34rem">']
    for r in layout.routes.values():
        if r.start in positions and r.end in positions:
            x, y = positions[r.start]
            u, v = positions[r.end]
            color = "#3678ad" if r.id in planned else "#a5adb5"
            parts.append(f'<path d="M{x},{y} L{u},{v}" stroke="{color}" stroke-width="3"/>')
    for b, (x, y) in positions.items():
        fill = "#cceddd" if b in seen else "#edf1f4"
        parts.append(f'<rect x="{x-70}" y="{y-15}" width="140" height="30" rx="8" fill="{fill}"/>'
                     f'<text x="{x}" y="{y+5}" text-anchor="middle">{escape(b)}</text>')
    return "".join(parts) + "</svg>"


def write_report(path, layout, twin, rows, count):
    graph = ((r.start + " " + r.departure, r.end + " " + r.arrival, r.id,
              ", ".join(f"{ident} {cmd}" for ident, cmd in r.switches))
             for r in layout.routes.values())
    paths = ((n, " → ".join(p)) for n, alternatives in twin.paths.items() for p in alternatives)
    timeline = ((r["seq"], r["t"] if r["t"] is not None else "unbekannt", r["train"],
                 r["attributes"], ", ".join("/".join(c) for c in r["candidates"]),
                 r["finding"], "Zeitfenster überschritten" if r["overdue"] else "",
                 r["issue"] or "", (r["reaction"] or {}).get("status", "")) for r in rows)
    html = ['<!doctype html><html lang="de"><meta charset="utf-8"><title>Fahrtbericht</title>',
            '<style>body{font:16px system-ui;margin:2rem;color:#173247}table{border-collapse:collapse}'
            'td,th{padding:.45rem;border:1px solid #bbc9d0;text-align:left}th{background:#e8f1f3}</style>',
            f'<h1>Fahrtbericht</h1><p>{count} Ereignisse · {len(layout.blocks)} Blöcke</p>',
            route_map(layout, twin, rows), '<p>Blau: Sollverbindung · Grün: im Verlauf als Kandidat geführt</p>',
            '<h2>Sollwege</h2>', table(["Lok", "Fahrstraßen"], paths), '<h2>Zustandsänderungen</h2>',
            table(["Nr.", "Sekunden", "Lok", "Auslöser", "Block/Seite/Phase/Melder", "Wegprüfung",
                   "Zeitprüfung", "Datenqualität", "Reaktion"], timeline),
            '<details><summary>Gleisverbindungen</summary>',
            table(["Von", "Nach", "Fahrstraße", "Weichen"], graph), '</details></html>']
    Path(path).write_text("\n".join(html), encoding="utf-8")
