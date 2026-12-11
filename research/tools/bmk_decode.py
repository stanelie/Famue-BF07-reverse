#!/usr/bin/env python3
"""Decode the reader's bookmark file, naming each slot by its book.

    bmk_decode.py <mountpoint> [label]

<mountpoint> is where the BF07's drive is mounted: /Volumes/BF07 on macOS,
usually /media/$USER/BF07 or /run/media/$USER/BF07 on Linux.

bf07read.pos holds 8 slots of {u32 sig, i32 pos}. sig is FNV-1a over the
book's first 64 bytes -- exactly what prepare_body computes -- so every .txt on
the drive can be matched back to its slot. This is how the book-switch bug was
caught: read the file before and after a switch and compare (see
docs/reader-architecture.md, "Resume lost after a book switch").
"""
import glob
import os
import struct
import sys


def fnv1a(data):
    h = 2166136261
    for c in data:
        h = ((h ^ c) * 16777619) & 0xffffffff
    return h


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    vol = sys.argv[1]
    label = sys.argv[2] if len(sys.argv) > 2 else ""

    books = {}
    for p in glob.glob(os.path.join(vol, "*.txt")) + glob.glob(os.path.join(vol, "*.TXT")):
        if os.path.basename(p).startswith("._"):     # macOS resource forks
            continue
        with open(p, "rb") as f:
            books[fnv1a(f.read(64))] = (os.path.basename(p), os.path.getsize(p))

    path = os.path.join(vol, "bf07read.pos")
    if not os.path.exists(path):
        raise SystemExit(f"no bf07read.pos in {vol} -- nothing saved yet, or wrong mountpoint")
    raw = open(path, "rb").read()
    print(f"== bf07read.pos {label} ({len(raw)} bytes)")
    for i in range(len(raw) // 8):
        sig, pos = struct.unpack_from("<Ii", raw, i * 8)
        if sig == 0 and pos == 0:
            print(f"  [{i}] (empty)")
            continue
        name, size = books.get(sig, ("<book not on drive>", 0))
        pct = f"{100 * pos / size:5.1f}%" if size else "    ?"
        print(f"  [{i}] sig={sig:08x} pos={pos:<8} {pct}  {name}")


if __name__ == "__main__":
    main()
