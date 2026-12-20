#!/usr/bin/env python3
"""Guess the run-time load address of a decoded firmware block.

usage: python3 -I tools/find_base.py DECODED_BLOCK.bin [--lo 0x60000000] [--hi 0x80000000]

Code refers to its own strings by absolute address. For every 32-bit little-endian word that looks like a
pointer (between --lo and --hi) and every NUL-preceded printable string, the difference "pointer - string
offset" is a candidate base; the true base collects far more votes than any other.
"""
import argparse
import re

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("block")
ap.add_argument("--lo", type=lambda s: int(s, 0), default=0x60000000)
ap.add_argument("--hi", type=lambda s: int(s, 0), default=0x80000000)
ap.add_argument("--top", type=int, default=8)
a = ap.parse_args()

d = open(a.block, "rb").read()
n = len(d) - len(d) % 4
ptr = np.unique(np.frombuffer(d[:n], "<u4"))
ptr = ptr[(ptr >= a.lo) & (ptr < a.hi)].astype(np.int64)
strs = np.array([m.start() for m in re.finditer(rb"(?<=\x00)[A-Za-z%][ -~]{7,}\x00", d)], dtype=np.int64)
print(f"{len(ptr)} distinct candidate pointers, {len(strs)} strings")
votes = {}
for chunk in np.array_split(strs, max(1, len(strs) // 500)):
    diff = (ptr[None, :] - chunk[:, None]).ravel()
    diff = diff[diff % 4 == 0]
    u, c = np.unique(diff, return_counts=True)
    for b, k in zip(u[c > 1], c[c > 1]):
        votes[int(b)] = votes.get(int(b), 0) + int(k)
for b, k in sorted(votes.items(), key=lambda x: -x[1])[:a.top]:
    print(f"base {b:#010x}: {k} string references")
