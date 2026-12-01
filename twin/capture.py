"""Receive-only recorder for the NUL-delimited Rocrail connection used in the lab."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import time
from xml.etree import ElementTree as ET

from .events import PREAMBLE, XMLH


def frames(sock):
    pending = bytearray()
    while True:
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            yield {"t": time.monotonic(), "xml": "<tick/>", "source": "recorder_clock"}
            continue
        if not chunk:
            if pending:
                raise ValueError("Connection closed inside a frame")
            return
        stamp = time.monotonic()
        utc = datetime.now(timezone.utc).isoformat()
        pending.extend(chunk)
        packets = pending.split(b'\0')
        pending = packets.pop()
        for packet in packets:
            if not packet.strip():
                continue
            start = PREAMBLE.match(packet).end()
            header = XMLH.match(packet, start)
            if not header:
                raise ValueError("Missing Rocrail header")
            payload = packet[header.end():]
            # Some stream writers count the trailing NUL in size.
            if int(header[1]) not in (len(payload), len(payload) + 1):
                raise ValueError("Unexpected Rocrail payload size")
            xml = payload.decode("utf-8")
            ET.fromstring(xml)
            yield {"t": stamp, "utc": utc, "xml": xml, "source": "rocrail_tcp_rx"}
        if len(pending) > 16 * 1024 * 1024:
            raise ValueError("No complete NUL-delimited frame within 16 MiB")


def main():
    parser = argparse.ArgumentParser(description="Passiver Rocrail-Empfänger")
    parser.add_argument("host")
    parser.add_argument("output", type=Path)
    parser.add_argument("--port", type=int, default=8051)
    args = parser.parse_args()
    try:
        # Exclusive creation protects earlier sessions.
        with socket.create_connection((args.host, args.port), timeout=5) as sock:
            sock.settimeout(1.0)
            with args.output.open("x", encoding="utf-8") as file:
                try:
                    for record in frames(sock):
                        print(json.dumps(record, ensure_ascii=False), file=file, flush=True)
                except KeyboardInterrupt:
                    return
                except (OSError, ValueError, ET.ParseError):
                    print(json.dumps({"t": time.monotonic(), "xml": "<gap/>",
                                      "source": "capture_error"}), file=file, flush=True)
                    raise
                else:
                    print(json.dumps({"t": time.monotonic(), "xml": "<gap/>",
                                      "source": "capture_end"}), file=file, flush=True)
    except (OSError, ValueError, ET.ParseError) as exc:
        parser.exit(2, f"Aufnahme: {exc}\n")


if __name__ == "__main__":
    main()
