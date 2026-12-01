import json
from pathlib import Path
import tempfile
import unittest

from twin.capture import frames
from twin.diagnosis import assess
from twin.engine import Twin
from twin.events import records, xml_event, log_events
from twin.planning import plan_paths
from twin.timing import Timings
from twin.topology import Layout

EX = Path(__file__).resolve().parents[1] / "examples/fork"


def read(name):
    return json.loads((EX / name).read_text())


class TwinTest(unittest.TestCase):
    def setUp(self):
        self.map = Layout(EX / "plan.xml")
        self.session = read("session.json")

    def replay(self, goal):
        self.session["trains"]["Demo"]["goal"] = goal
        twin = Twin(self.map, self.session)
        with (EX / "fahrt_b.jsonl").open() as f:
            return [r for e in records(f) for r in twin.step(e)]

    def test_same_observations_two_orders(self):
        wrong, correct = self.replay("A"), self.replay("B")
        self.assertEqual(wrong[0]["possible_routes"], ["nach_A", "nach_B"])
        self.assertEqual(wrong[-1]["candidates"], correct[-1]["candidates"])
        self.assertEqual(correct[-1]["finding"], "arrived")
        self.assertEqual(wrong[-1]["finding"], "off_route")
        self.assertEqual([r["seq"] for r in wrong if r["reaction"]], [3])

    def test_prefix_independence(self):
        with (EX / "fahrt_b.jsonl").open() as f:
            events = list(records(f))
        def execute(events):
            twin = Twin(self.map, self.session)
            return [r for e in events for r in twin.step(e)]
        self.assertEqual(execute(events[:4]), [r for r in execute(events) if r["seq"] < 4])

    def test_joint_association(self):
        self.session["trains"]["Other"] = dict(self.session["trains"]["Demo"])
        twin = Twin(self.map, self.session)
        rows = twin.step(xml_event(0, None, '<fb id="b1" state="true"/>'))
        self.assertEqual({r["assignment"] for r in rows}, {"ambiguous"})
        self.assertEqual({r["finding"] for r in rows}, {"ambiguous"})
        self.assertTrue(all(sum(p.block == "B" for p in w) == 1 for w in twin.tracker.worlds))

    def test_alarm_before_late_arrival_and_gap(self):
        twin = Twin(self.map, self.session, Timings.load(EX / "samples.json"))
        for seq,t,xml in [(0,0,'<tick/>'), (1,4,'<fb id="a1" state="true"/>'),
                          (2,9,'<tick/>'), (3,10,'<fb id="a2" state="true"/>')]:
            row = twin.step(xml_event(seq,t,xml))[-1]
            self.assertEqual(row["overdue"], seq >= 2)
        self.assertEqual(row["finding"], "arrived")
        self.assertEqual(twin.step(xml_event(4,11,'<gap/>'))[-1]["finding"], "unknown")

    def test_real_weights_and_observation_only_route(self):
        self.map.add_physical_route(dict(id="bypass",start="Start",end="A",departure="+",
                                         arrival="-",enter="x",**{"in":"y"}))
        spec = dict(start="Start",goal="A",metric="seconds",speed=50)
        self.assertEqual(plan_paths(self.map, "Demo", spec, Timings.load(EX / "samples.json")),
                         (("nach_A",),))
        with self.assertRaises(ValueError):
            plan_paths(self.map, "Demo", dict(spec, goal="B"), Timings.load(EX / "samples.json"))
        twin = Twin(self.map, self.session)
        self.assertEqual(twin.step(xml_event(0,None,'<fb id="x" state="true"/>'))[0]["finding"],
                         "off_route")

    def test_file_framing_and_order_only(self):
        xml = '<fb id="a1" state="true"/>'
        msg = f'<xmlh><xml size="{len(xml)+2}"/></xmlh>{xml}\n'.encode()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"one.log"
            p.write_bytes(msg+msg)
            self.assertEqual([e.time for e in log_events(p)], [None, None])
            p.write_bytes(msg[:-8])
            with self.assertRaises(ValueError):
                list(log_events(p))

    def test_wire_fragmentation_and_batching(self):
        xml = b'<fb id="m" state="true"/>'
        packet = f'<xmlh><xml size="{len(xml)}"/></xmlh>'.encode()+xml+b'\0'
        chunks = iter((packet[:10],packet[10:]+packet,b''))
        class Receiver:
            def recv(self, size):
                return next(chunks)
        received = list(frames(Receiver()))
        self.assertEqual([r["xml"].encode() for r in received], [xml,xml])
        self.assertEqual(received[0]["t"], received[1]["t"])

    def test_invalid_sensor_does_not_confirm_wrong_route(self):
        twin = Twin(self.map, self.session)
        row = twin.step(xml_event(0,None,'<fb addr="700" state="true"/>'))[0]
        self.assertEqual((row["finding"],row["reaction"]), ("unknown", None))
