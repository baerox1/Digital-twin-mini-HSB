"""Calibrate only from independently labelled IN-to-IN intervals on one clock."""
import json
import math
from collections import defaultdict
from statistics import median, stdev


class Timings:
    def __init__(self, samples=()):
        groups = defaultdict(list)
        for s in samples:
            if s["basis"] != "measured_in_to_in":
                raise ValueError("Calibration requires measured_in_to_in")
            times = [s[k] for k in ("t_start", "t_end")]
            if not all(type(t) in (float, int) and math.isfinite(t) for t in times):
                raise ValueError("Invalid reference timestamps")
            dt = times[1] - times[0]
            if dt <= 0:
                raise ValueError("Nonpositive traversal time")
            groups[s["train"], s["route"], s["speed"]].append(dt)
        self.profiles = {k: {"n": len(v), "median": median(v), "max": max(v),
                             "sigma": stdev(v) if len(v) > 1 else None}
                         for k, v in groups.items()}

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as file:
            return cls(json.load(file))

    def get(self, train, route, speed):
        return self.profiles.get((train, route, speed))
