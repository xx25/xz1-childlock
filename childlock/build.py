#!/usr/bin/env python3
"""Build the child-lock firmware from YOUR copy of the official firmware and YOUR private profile.

usage: python3 -I childlock/build.py --profile PROFILE.json [--toolchain DIR] STOCK.BIN OUTDIR

  PROFILE.json  firmware-specific addresses and codes (not in this repository; see profile.example.json)
  --toolchain   directory holding mn10300-elf-as / -ld / -objcopy (GNU binutils built with --target=mn10300-elf);
                default: $MN10300_TOOLCHAIN, else the tools on PATH
  STOCK.BIN     the unmodified official firmware file (its sha256 must match the profile)

Writes OUTDIR/DCOLYMP/<sd_name> (child lock) and OUTDIR/RESTORE/DCOLYMP/<sd_name> (stock, for going back).
Refuses to build unless the stock file and the original bytes at every patch site are exactly as the profile
expects, and proves the output differs from stock only inside the patch sites and block 0's checksum.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import oe                              # noqa: E402
from fwprofile import Profile          # noqa: E402

NOP = 0xCB          # MN10300 nop
LOOP_PATCH = bytes([NOP, NOP])         # main loop: pass the full event (class + key) to the filter


def tool(toolchain, name):
    exe = f"mn10300-elf-{name}"
    path = os.path.join(toolchain, exe) if toolchain else shutil.which(exe)
    if not path or not os.access(path, os.X_OK):
        sys.exit(f"{exe} not found: build GNU binutils with --target=mn10300-elf (see README) and pass --toolchain")
    return path


def assemble(prof, toolchain, builddir):
    os.makedirs(builddir, exist_ok=True)
    open(os.path.join(builddir, "profile.inc"), "w").write(prof.asm_include())
    out = {}
    for name, entry, site in (("filter", "input_enabled", "filter"), ("boot", "boot_lock", "boot")):
        obj, elf, binf = (os.path.join(builddir, f"{name}.{e}") for e in ("o", "elf", "bin"))
        subprocess.run([tool(toolchain, "as"), "-I", builddir, "-o", obj, os.path.join(HERE, f"{name}.S")], check=True)
        subprocess.run([tool(toolchain, "ld"), "--no-relax", f"-Ttext={prof.patch[site]['addr']:#x}",
                        f"--defsym=notify={prof.notify:#x}", "-e", entry, "-o", elf, obj], check=True)
        subprocess.run([tool(toolchain, "objcopy"), "-O", "binary", "-j", ".text", elf, binf], check=True)
        out[site] = open(binf, "rb").read()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--profile", required=True)
    ap.add_argument("--toolchain", default=os.environ.get("MN10300_TOOLCHAIN"))
    ap.add_argument("--builddir", help="where to keep intermediate files (default: a temporary directory outside "
                    "the repository; they contain your profile's values)")
    ap.add_argument("stock")
    ap.add_argument("outdir")
    a = ap.parse_args()
    prof = Profile(a.profile)

    stock = open(a.stock, "rb").read()
    if hashlib.sha256(stock).hexdigest() != prof.sha256:
        sys.exit(f"{a.stock} is not {prof.model} firmware {prof.file} (sha256 mismatch)")

    if a.builddir:
        code = assemble(prof, a.toolchain, a.builddir)
    else:
        with tempfile.TemporaryDirectory(prefix="xz1-childlock-") as tmp:
            code = assemble(prof, a.toolchain, tmp)
    code["loop"] = LOOP_PATCH
    print(f"assembled: filter {len(code['filter'])} bytes, boot {len(code['boot'])} bytes")

    b0_off, b0_len = next(oe.blocks(stock))
    header, raw, trailer = oe.parts(stock, b0_off, b0_len)
    stock_body = oe.decode(raw)
    assert oe.checksum_ok(header, stock_body, trailer), "stock block 0 checksum"
    body = bytearray(stock_body)

    allowed = set()
    for name, site in prof.patch.items():
        o, size = site["addr"] - prof.base, site["size"]
        old = stock_body[o:o + size]
        if "expect" in site and old.hex() != site["expect"].lower():
            sys.exit(f"{name}: unexpected stock bytes at {site['addr']:#x}")
        if "expect_sha256" in site and hashlib.sha256(old).hexdigest() != site["expect_sha256"].lower():
            sys.exit(f"{name}: unexpected stock bytes at {site['addr']:#x}")
        new = code[name]
        if len(new) > size:
            sys.exit(f"{name}: {len(new)} bytes of code, only {size} available")
        body[o:o + size] = new + bytes([NOP]) * (size - len(new))
        allowed.update(range(o, o + size))
        print(f"patched {name:6s} {len(new):3d}/{size:3d} bytes")

    body = bytes(body)
    new_trailer = oe.fix_checksum(header, body, trailer)
    out = bytearray(stock)
    out[b0_off + 32:b0_off + 32 + b0_len] = oe.encode(body)
    out[b0_off + 32 + b0_len:b0_off + 64 + b0_len] = new_trailer
    out = bytes(out)

    # proofs: every block checksums and round-trips; differences only where intended
    for off, n in oe.blocks(out):
        h, r, t = oe.parts(out, off, n)
        d = oe.decode(r)
        assert oe.checksum_ok(h, d, t) and oe.encode(d) == r, f"block at {off:#x} does not verify"
    dec_out = oe.decode(out[b0_off + 32:b0_off + 32 + b0_len])
    diff = [i for i in range(b0_len) if dec_out[i] != stock_body[i]]
    assert diff and all(i in allowed for i in diff), "decoded block 0 differs outside the patch sites"
    ok_raw = set(range(b0_off + 32, b0_off + 32 + b0_len)) | set(range(b0_off + 60 + b0_len, b0_off + 64 + b0_len))
    raw_diff = [i for i in range(len(out)) if out[i] != stock[i]]
    assert all(i in ok_raw for i in raw_diff), "file differs outside block 0 body / checksum"
    print(f"decoded bytes changed: {len(diff)} (all inside patch sites); file bytes changed: {len(raw_diff)}")

    for sub, data in (("DCOLYMP", out), (os.path.join("RESTORE", "DCOLYMP"), stock)):
        d = os.path.join(a.outdir, sub)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, prof.sd_name), "wb").write(data)
    sha = hashlib.sha256(out).hexdigest()
    print(f"child-lock sha256 {sha}")
    want = prof.test.get("expect_patched_sha256")
    if want:
        print("matches the profile's reference build" if sha == want else "WARNING: differs from the profile's reference build")
    print(f"wrote {a.outdir}/DCOLYMP/{prof.sd_name} and {a.outdir}/RESTORE/DCOLYMP/{prof.sd_name}")


if __name__ == "__main__":
    main()
