"""Joint sensor association. No planned route or Rocrail occupancy is an input."""
from dataclasses import dataclass, replace
from .topology import opposite


@dataclass(frozen=True)
class Position:
    block: str
    exit_side: str
    path: tuple = ()
    entering: bool = False
    last_sensor: str | None = None
    in_time: float | None = None


class Tracker:
    def __init__(self, layout, trains, initial_levels=None, limit=512):
        self.layout = layout
        self.names = tuple(sorted(trains))
        self.worlds = {tuple(Position(trains[n]["start"], trains[n].get("exit_side", "?"),
                                      in_time=trains[n].get("start_in_time"))
                             for n in self.names)}
        self.levels = dict(initial_levels or {})
        self.limit = limit
        self.issue = None
        self.falling = {sensor for _, sensor, level in layout.rules if not level}

    def moves(self, p, sensor, level, t):
        if p.entering:
            rid = p.path[-1]
            roles = self.layout.rules.get((rid, sensor, level), ())
            if "in" in roles:
                yield replace(p, entering=False, last_sensor=sensor, in_time=t)
            if "enter" in roles:
                yield p
            return
        if level and sensor in self.layout.block_sensors.get(p.block, ()):
            # An axle can activate the current block's sensor again.
            yield replace(p, last_sensor=sensor)
        for r in self.layout.options(p.block, p.exit_side):
            roles = self.layout.rules.get((r.id, sensor, level), ())
            if "enter" in roles:
                yield Position(r.end, opposite(r.arrival), p.path + (r.id,), True,
                               sensor, p.in_time)
            if "in" in roles:
                # A plan can have only an IN rule, or an ENTER pulse can be absent.
                yield Position(r.end, opposite(r.arrival), p.path + (r.id,), False, sensor, t)

    def update(self, event):
        if event.kind == "gap":
            self.issue = "recording_gap"
        if event.kind != "fb" or self.issue:
            return
        sensor = self.layout.sensor(event.attrs)
        raw = event.attrs.get("state")
        if raw not in ("true", "false"):
            self.issue = "invalid_sensor_state"
            return
        level = raw == "true"
        if sensor is None:
            if level or self.falling:
                self.issue = "unresolved_sensor_address"
            return
        old = self.levels.get(sensor)
        self.levels[sensor] = level
        if old == level or (not level and sensor not in self.falling):
            return
        worlds = set()
        for world in self.worlds:
            for i, current in enumerate(world):
                for moved in self.moves(current, sensor, level, event.time):
                    worlds.add(world[:i] + (moved,) + world[i+1:])
                    if len(worlds) > self.limit:
                        self.issue = "hypothesis_limit"
                        return
        if worlds:
            self.worlds = worlds
        else:
            self.issue = f"unexplained_sensor:{sensor}"
