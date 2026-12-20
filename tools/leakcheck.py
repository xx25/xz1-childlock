#!/usr/bin/env python3
"""Check that this repository contains nothing taken from the camera firmware. Run before every commit and push.

usage: python3 -I tools/leakcheck.py [--profile PROFILE.json] [--stock FIRMWARE.BIN] [--staged] [--file F ...] [REPO]

Always:     forbidden file types, firmware-container files, files over 1 MB, long hex / base64 blobs, and every
            0x-literal of 5+ hex digits, which must be listed in tools/leak_allow.txt with a reason
            ("d:N" lines there allow a decimal number that is a common constant, e.g. 256).
--profile:  no number or byte string of your private profile may appear in any file: as 0x-hex, bare hex
            (for values >= 0x1000), decimal (for values >= 32), or as bytes in a hex listing ("fc 83 18", "\\xfc").
--stock:    no file may share 32+ bytes with the firmware file or any decoded block; hex listings and \\x-escaped
            bytes in text are decoded first and checked down to 12 bytes.
--staged:   check the files as staged in the git index (what the next commit will contain), not the working tree.
--file:     also check these files (e.g. a commit message); paths are reported as given.
Exit status 1 if anything is found. Passing is not proof that a file is clean: read what you commit.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oe  # noqa: E402

BAD_EXT = {".bin", ".elf", ".o", ".dis", ".dmp", ".dump", ".hex", ".srec", ".zip", ".7z", ".gz", ".xz", ".pkl",
           ".gzf", ".gpr", ".rep", ".inc", ".lst", ".c", ".h", ".i64", ".idb"}
TEXT_LIMIT = 1 << 20
HEX_LISTING = re.compile(r"(?:(?:\\x|0x)?[0-9a-fA-F]{2}(?:[ \t,:]+|(?=\\x)|$)){8,}", re.M)
HEX_RUN = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{24,}(?![0-9a-fA-F])")


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, check=True).stdout


def load(root, staged):
    """{relative path: bytes} of the working tree (tracked + untracked, not ignored) or of the git index."""
    out = {}
    if staged:
        for rel in git(root, "ls-files", "-z").decode().split("\0"):
            if rel:
                out[rel] = git(root, "show", f":{rel}")
        return out
    try:
        names = [n for n in git(root, "ls-files", "-co", "--exclude-standard", "-z").decode().split("\0") if n]
    except (subprocess.CalledProcessError, FileNotFoundError):
        names = []
        for d, dirs, fs in os.walk(root):
            dirs[:] = [x for x in dirs if x != ".git"]
            names += [os.path.relpath(os.path.join(d, f), root) for f in fs]
    for rel in names:
        p = os.path.join(root, rel)
        if os.path.isfile(p):
            out[rel] = open(p, "rb").read()
    return out


def profile_values(path):
    nums, blobs = set(), set()

    def walk(v, key=""):
        if isinstance(v, dict):
            for k, x in v.items():
                if not k.startswith("_"):
                    walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        elif isinstance(v, bool):
            pass
        elif isinstance(v, int):
            if key != "size":
                nums.add(v)
        elif isinstance(v, str):
            if re.fullmatch(r"0x[0-9a-fA-F]+", v):
                nums.add(int(v, 16))
            elif key in ("expect", "expect_sha256", "expect_patched_sha256") and re.fullmatch(r"[0-9a-fA-F]{4,}", v):
                blobs.add(v.lower())
    walk(json.load(open(path)))
    return nums, blobs


def hex_bytes(text):
    """Byte strings written out as text: hex listings ("f8 c6 10", "\\xfc\\x83", "0x18, 0x8b") and long hex runs."""
    res = []
    for m in HEX_LISTING.finditer(text):
        toks = re.findall(r"[0-9a-fA-F]{2}", re.sub(r"\\x|0x", " ", m.group()))
        res.append(bytes.fromhex("".join(toks)))
    for m in HEX_RUN.finditer(text):
        h = m.group()
        res.append(bytes.fromhex(h[:len(h) // 2 * 2]))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile")
    ap.add_argument("--stock")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--file", nargs="*", default=[])
    ap.add_argument("root", nargs="?", default=os.path.join(HERE, ".."))
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    allow = {}
    for ln in (open(os.path.join(HERE, "leak_allow.txt")) if os.path.exists(os.path.join(HERE, "leak_allow.txt")) else []):
        parts = ln.split("#", 1)
        if parts[0].strip():
            allow[parts[0].strip().lower()] = parts[1].strip() if len(parts) > 1 else ""

    contents = load(root, a.staged)
    for f in a.file:
        contents[f] = open(f, "rb").read()
    problems = []
    texts = {}
    for rel, data in contents.items():
        if os.path.splitext(rel)[1].lower() in BAD_EXT:
            problems.append(f"{rel}: forbidden file type")
        if len(data) > TEXT_LIMIT and os.path.basename(rel) != "LICENSE":
            problems.append(f"{rel}: larger than 1 MB")
        if data[:2] in (b"OE", b"OM") and len(data) > 64:
            problems.append(f"{rel}: looks like a firmware container")
        text = data.decode("utf-8", "replace")
        if os.path.basename(rel) != "LICENSE":
            texts[rel] = text
        for m in re.finditer(r"[0-9a-fA-F]{65,}", text):
            problems.append(f"{rel}: hex blob of {len(m.group())} digits")
        for m in re.finditer(r"[A-Za-z0-9+/]{200,}={0,2}", text):
            problems.append(f"{rel}: base64-like blob of {len(m.group())} characters")
        for m in re.finditer(r"\b0[xX]([0-9a-fA-F]{5,})\b", text):
            if "0x" + m.group(1).lower().lstrip("0") not in allow:
                problems.append(f"{rel}: address-like literal {m.group()} not in tools/leak_allow.txt")
    decoded = {rel: hex_bytes(t) for rel, t in texts.items()}

    if a.profile:
        nums, blobs = profile_values(a.profile)
        needles = set()
        for v in nums:
            if v >= 0x10000:
                needles.add(v.to_bytes(4, "little"))
                needles.add(v.to_bytes(4, "big"))
        for b in blobs:
            if len(b) <= 40:                       # original bytes (not a hash)
                needles.add(bytes.fromhex(b))
        for rel, text in texts.items():
            low = text.lower()
            for v in nums:
                if v >= 0x10 and re.search(rf"0x0*{v:x}(?![0-9a-f])", low):
                    problems.append(f"{rel}: contains profile value {v:#x}")
                elif v >= 0x1000 and re.search(rf"(?<![0-9a-fx])0*{v:x}(?![0-9a-f])", low):
                    problems.append(f"{rel}: contains profile value {v:#x} as bare hex")
                if v >= 32 and f"d:{v}" not in allow and re.search(rf"(?<![0-9a-z.]){v}(?![0-9])", low):
                    problems.append(f"{rel}: contains profile value {v} in decimal (check it is unrelated)")
            for b in blobs:
                if b in low:
                    problems.append(f"{rel}: contains profile byte string {b[:12]}...")
            for bs in decoded[rel]:
                for n in needles:
                    if n in bs:
                        problems.append(f"{rel}: hex listing contains profile bytes {n.hex()[:8]}...")

    if a.stock:
        raw = open(a.stock, "rb").read()
        sources = [("firmware file", raw)] + [(f"decoded block {k}", oe.decode(raw[o + 32:o + 32 + n]))
                                              for k, (o, n) in enumerate(oe.blocks(raw))]
        windows = {}
        for rel, data in contents.items():
            for blob in [data] + decoded.get(rel, []):
                for i in range(len(blob) - 15):
                    w = blob[i:i + 16]
                    if len(set(w)) > 4:          # ignore padding-like and repetitive windows
                        windows.setdefault(w, rel)
        for name, src in sources:
            hit = set()
            for i in range(0, len(src) - 15, 16):
                rel = windows.get(src[i:i + 16])
                if rel and (rel, name) not in hit:
                    hit.add((rel, name))
                    problems.append(f"{rel}: shares bytes with the {name} near offset {i:#x}")
            for rel, blobs_ in decoded.items():    # short hex listings: every 12-byte window, exact search
                for bs in blobs_:
                    for i in range(0, max(0, len(bs) - 11)):
                        w = bs[i:i + 12]
                        if len(set(w)) > 4 and w in src and (rel, name) not in hit:
                            hit.add((rel, name))
                            problems.append(f"{rel}: hex listing matches the {name}")
                            break

    for p in sorted(set(problems)):
        print("LEAK?", p)
    where = "staged files" if a.staged else "files"
    print(f"checked {len(contents)} {where}: " + ("OK, nothing found" if not problems else f"{len(set(problems))} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
