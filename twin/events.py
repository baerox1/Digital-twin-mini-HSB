"""Input adapters and replay. Unknown event times remain unknown."""
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from ap1_sensor_delta import XMLH

PREAMBLE = re.compile(br'(?:\s|\x00)*(?:<\?xml[^?]*\?>\s*)?')


@dataclass(frozen=True)
class Event:
    seq: int
    time: float | None
    kind: str
    attrs: dict
    raw: str


def xml_event(seq, stamp, payload):
    element = ET.fromstring(payload)
    return Event(seq, stamp, element.tag, dict(element.attrib), payload)


def log_events(path):
    data = Path(path).read_bytes()
    pos = 0
    seq = 0
    while pos < len(data):
        pos = PREAMBLE.match(data, pos).end()
        if pos == len(data):
            break
        header = XMLH.match(data, pos)
        if not header:
            raise ValueError(f"Unexpected data at byte {pos}")
        start = header.end()
        size = int(header[1])
        for length in (size, size - 1):
            if length <= 0 or start + length > len(data):
                continue
            try:
                payload = data[start:start + length].rstrip(b'\x00').decode("utf-8")
                event = xml_event(seq, None, payload)
                break
            except (UnicodeError, ET.ParseError):
                continue
        else:
            raise ValueError(f"Invalid XML frame {seq} at byte {start}")
        yield event
        pos = start + length
        seq += 1
    if not seq:
        raise ValueError("Empty Rocrail log")


def records(lines):
    """JSONL from a recording or live bridge. t is measured seconds on one clock."""
    previous = None
    for seq, line in enumerate(lines):
        try:
            row = json.loads(line)
            t = row.get("t")
            if t is not None:
                if type(t) not in (int, float) or not math.isfinite(t) or (
                        previous is not None and t < previous):
                    raise ValueError("invalid or decreasing time")
                previous = t
            yield xml_event(seq, t, row["xml"])
        except (KeyError, AttributeError, TypeError, ValueError, ET.ParseError) as exc:
            raise ValueError(f"JSONL line {seq + 1}: {exc}") from exc
