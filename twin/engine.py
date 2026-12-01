"""Composition root for both file replay and event-by-event ingestion."""
from dataclasses import asdict
import math
from .diagnosis import assess, overdue
from .localization import Tracker
from .planning import plan_paths
from .reaction import propose, simulate
from .timing import Timings


class Twin:
    def __init__(self, layout, session, timings=None, *, simulated_approval=False):
        self.timings = timings or Timings()
        self.simulated_approval = simulated_approval
        self.specs = session["trains"]
        if not self.specs:
            raise ValueError("Provide the observed starting positions")
        self.paths = {n: plan_paths(layout, n, s, self.timings) for n, s in self.specs.items()}
        self.tracker = Tracker(layout, self.specs, session.get("sensor_levels"))
        self.margin = session.get("margin_s", 0)
        if not math.isfinite(self.margin) or self.margin < 0:
            raise ValueError("Invalid timing margin")
        self.speeds = {n: s.get("speed") for n, s in self.specs.items()}
        self.changed = dict.fromkeys(self.specs)
        self.previous = {}

    def step(self, event):
        tr = self.tracker
        # Check before a late arrival resets the clock for the following edge.
        late = {}
        for i, n in enumerate(tr.names):
            late[n] = overdue({w[i] for w in tr.worlds}, self.paths[n], event.time, n,
                              self.speeds[n], self.timings, self.margin, self.changed[n])
        if event.kind == "lc" and "V" in event.attrs:
            n = event.attrs.get("id")
            if n in self.speeds:
                try:
                    speed = int(event.attrs["V"])
                except ValueError:
                    speed = None
                if speed != self.speeds[n]:
                    self.speeds[n] = speed
                    self.changed[n] = event.time if event.time is not None else math.inf
        tr.update(event)
        rows = []
        for i, n in enumerate(tr.names):
            positions = {w[i] for w in tr.worlds}
            finding = "unknown" if tr.issue else assess(positions, self.paths[n])
            candidates = [] if tr.issue else sorted({(p.block, p.exit_side,
                "enter" if p.entering else "in/start", p.last_sensor or "") for p in positions})
            assignment = "unknown" if tr.issue else ("ambiguous" if len(positions) > 1 else "unique")
            state = (finding, candidates, bool(late[n] and not tr.issue), tr.issue, assignment)
            if self.previous.get(n) == state:
                continue
            first_off = finding == "off_route" and self.previous.get(n, (None,))[0] != finding
            self.previous[n] = state
            request = propose(n, finding) if first_off else None
            if request and self.simulated_approval:
                request = simulate(request, approved=True)
            next_routes = set()
            if not tr.issue:
                for pos in positions:
                    if pos.entering:
                        next_routes.add(pos.path[-1])
                    else:
                        next_routes.update(r.id for r in tr.layout.options(pos.block, pos.exit_side))
            rows.append({"seq": event.seq, "t": event.time, "event": event.kind,
                         "attributes": event.attrs, "train": n, "finding": finding,
                         "candidates": candidates, "possible_routes": sorted(next_routes),
                         "assignment": assignment, "overdue": bool(state[2]),
                         "issue": tr.issue, "reaction": asdict(request) if request else None})
        return rows
