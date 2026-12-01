"""Directed routes keep their identity, switch requirements and block sides."""
from collections import defaultdict
from dataclasses import dataclass
from xml.etree import ElementTree as ET


@dataclass(frozen=True)
class Route:
    id: str
    start: str
    end: str
    departure: str
    arrival: str
    switches: tuple
    operational: bool = True


def side(value):
    return {"true": "+", "false": "-", None: "?"}[value]


def opposite(value):
    return {"+": "-", "-": "+", "?": "?"}[value]


class Layout:
    def __init__(self, path):
        plan = ET.parse(path)
        self.blocks = {b.attrib["id"] for b in plan.findall("./bklist/bk")}
        self.routes = {}
        self.outgoing = defaultdict(list)
        self.rules = defaultdict(set)
        self.block_sensors = defaultdict(set)
        self.addresses = defaultdict(set)
        self.warnings = []
        for fb in plan.findall("./fblist/fb"):
            self.addresses[fb.get("bus", "0"), fb.get("addr")].add(
                (fb.get("iid", ""), fb.attrib["id"]))
        for st in plan.findall("./stlist/st"):
            r = Route(st.attrib["id"], st.attrib["bka"], st.attrib["bkb"],
                      side(st.get("bkaside")), side(st.get("bkbside")),
                      tuple((cmd.get("id"), cmd.get("cmd")) for cmd in st.findall("swcmd")))
            if r.id in self.routes or {r.start, r.end} - self.blocks:
                raise ValueError(f"Invalid route {r.id}")
            self.routes[r.id] = r
            self.outgoing[r.start].append(r)
        for block in plan.findall("./bklist/bk"):
            bid = block.attrib["id"]
            for fb in block.findall("fbevent"):
                rid, sensor, action = (fb.get(k) for k in ("byroute", "id", "action"))
                route = self.routes.get(rid)
                if not route or route.end != bid or action not in ("enter", "in") or not sensor:
                    self.warnings.append(f"Unsupported sensor rule: {bid}/{rid}/{sensor}/{action}")
                    continue
                level = fb.get("endpuls") != "true"
                self.rules[rid, sensor, level].add(action)
                self.block_sensors[bid].add(sensor)

    def add_physical_route(self, row):
        """Locally verified extra connection, available only to observation."""
        r = Route(row["id"], row["start"], row["end"], row["departure"],
                  row["arrival"], (), False)
        if r.id in self.routes or {r.start, r.end} - self.blocks:
            raise ValueError(f"Invalid extra connection {r.id}")
        if r.departure not in ("+", "-", "?") or r.arrival not in ("+", "-", "?"):
            raise ValueError("Invalid block side")
        for action in ("enter", "in"):
            sensor = row[action]
            self.rules[r.id, sensor, True].add(action)
            self.block_sensors[r.end].add(sensor)
        self.routes[r.id] = r
        self.outgoing[r.start].append(r)

    def options(self, block, departure):
        return [r for r in self.outgoing[block]
                if departure == "?" or r.departure in (departure, "?")]

    def sensor(self, attrs):
        if attrs.get("id"):
            return attrs["id"]
        iid = attrs.get("iid", "")
        names = {name for interface, name in self.addresses.get(
            (attrs.get("bus", "0"), attrs.get("addr")), ())
                 if not interface or not iid or interface == iid}
        return next(iter(names)) if len(names) == 1 else None
