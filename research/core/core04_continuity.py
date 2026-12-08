#!/usr/bin/env python3
"""CORE-04: continuity checks for clear, locally generated MPEG-TS fixtures."""
import unittest
import argparse
import json
from pathlib import Path

def inspect_continuity(data):
    if not data or len(data) % 188:
        raise ValueError("incomplete transport packets")
    last = {}
    counts = {}
    for offset in range(0, len(data), 188):
        p = data[offset:offset+188]
        if p[0] != 0x47 or p[1] & 0x80:
            raise ValueError(f"invalid packet at {offset}")
        pid = ((p[1] & 31) << 8) | p[2]
        afc = (p[3] >> 4) & 3
        if not afc or p[3] & 0xc0:
            raise ValueError(f"reserved control or non-clear packet at {offset}")
        discontinuity = False
        if afc & 2:
            n = p[4]
            if (afc == 2 and n != 183) or (afc == 3 and n > 182):
                raise ValueError(f"invalid adaptation length at {offset}")
            discontinuity = bool(n and p[5] & 0x80)
        if pid == 8191:
            continue
        cc = p[3] & 15
        if pid in last and not discontinuity:
            expected = (last[pid] + bool(afc & 1)) % 16
            if cc != expected:
                raise ValueError(f"continuity PID {pid}: expected {expected}, got {cc} at {offset}")
        last[pid] = cc
        counts[pid] = counts.get(pid, 0) + 1
    return {"packets": len(data)//188, "pid_counts": counts,
            "scope": "strict clear synthetic fixtures; duplicate packets rejected; no decoding or authorization claim"}

def packet(cc, pid=256, afc=1, discontinuity=False):
    header = bytes([0x47, pid >> 8, pid & 255, afc << 4 | cc])
    if afc == 2:
        return header + bytes([183, 128 if discontinuity else 0]) + bytes(182)
    if afc == 3:
        return header + bytes([1, 128 if discontinuity else 0]) + bytes(182)
    return header + bytes(184)

class Tests(unittest.TestCase):
    def test_wrap(self):
        self.assertEqual(inspect_continuity(packet(15)+packet(0))["packets"], 2)
    def test_interleaved(self):
        inspect_continuity(packet(3)+packet(9,257)+packet(4)+packet(10,257))
    def test_adaptation_only(self):
        inspect_continuity(packet(3)+packet(3,afc=2)+packet(4))
    def test_discontinuity(self):
        inspect_continuity(packet(3)+packet(9,afc=3,discontinuity=True)+packet(10))
    def test_gap(self):
        with self.assertRaisesRegex(ValueError, "continuity"):
            inspect_continuity(packet(3)+packet(5))
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            inspect_continuity(packet(3)*2)
    def test_bad_adaptation(self):
        with self.assertRaisesRegex(ValueError, "adaptation"):
            inspect_continuity(packet(3,afc=3)[:4]+bytes([183])+bytes(183))
    def test_truncated(self):
        with self.assertRaises(ValueError):
            inspect_continuity(packet(0)[:-1])

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        unittest.main(argv=["core04"], verbosity=2)
    elif args.capture:
        print(json.dumps(inspect_continuity(args.capture.read_bytes()), indent=2))
    else:
        parser.error("provide a local fixture or --self-test")
