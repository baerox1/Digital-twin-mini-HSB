import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from xml.etree import ElementTree as ET

from .engine import Twin
from .events import Event, log_events, records
from .report import write_report
from .timing import Timings
from .topology import Layout


def main():
    parser = argparse.ArgumentParser(description="Beobachtender Rocrail-Zwilling")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--input", required=True, help=".log, .jsonl oder - für JSONL via stdin")
    parser.add_argument("--samples", type=Path, help="Referenzintervalle zur Kalibrierung")
    parser.add_argument("--html", type=Path, help="Optionaler Fahrtbericht nach Ende des Replays")
    parser.add_argument("--simulate-approval", action="store_true", help="Freigabe am simulierten Empfänger testen")
    args = parser.parse_args()
    try:
        if args.html and args.html.resolve() in {Path(p).resolve() for p in
                    (args.plan, args.session, args.input, args.samples) if p}:
            raise ValueError("Report path aliases an input")
        layout = Layout(args.plan)
        session = json.loads(args.session.read_text(encoding="utf-8"))
        for route in session.get("physical_routes", []):
            layout.add_physical_route(route)
        timings = Timings.load(args.samples) if args.samples else Timings()
        twin = Twin(layout, session, timings, simulated_approval=args.simulate_approval)
        file_input = args.input != "-" and not args.input.endswith(".jsonl")
        stream = nullcontext(sys.stdin) if file_input or args.input == "-" else open(
            args.input, encoding="utf-8")
        history = []
        count = 0
        with stream as lines:
            events = log_events(args.input) if file_input else records(lines)
            def output(event):
                for row in twin.step(event):
                    print(json.dumps(row, ensure_ascii=False), flush=True)
                    if args.html:
                        history.append(row)
            output(Event(-1, None, "start", {}, ""))
            for event in events:
                output(event)
                count += 1
        if not count:
            raise ValueError("Empty event source")
        if args.html:
            write_report(args.html, layout, twin, history, count)
        print(f"{count} Ereignisse, {len(layout.routes)} Fahrstraßen, "
              f"{len(layout.warnings)} nicht unterstützte Melderregeln", file=sys.stderr)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError) as exc:
        parser.exit(2, f"Replay: {exc}\n")


if __name__ == "__main__":
    main()
