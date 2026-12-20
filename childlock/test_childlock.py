#!/usr/bin/env python3
"""Emulator test of the child lock, run on the BUILT firmware file (MN10300, via oly-truepic-harness's pyemu).

usage: python3 -I childlock/test_childlock.py --profile PROFILE.json --harness DIR [--toolchain DIR]
                                              FIRMWARE.BIN [--expect-stock]

  --harness       a clone of https://github.com/Meghnus/oly-truepic-harness (default: $OFH_HARNESS)
  --toolchain     directory holding mn10300-elf-objdump (default: $MN10300_TOOLCHAIN, else PATH)
  --expect-stock  negative control: assert the STOCK behaviour; on the child-lock file every check must flip

It executes the firmware's own call sites (start-up step, main-loop filter call, state-query call) with the
profile's addresses, so it tests the real bytes in the file, then fuzzes the secret-sequence detector against
a reference ("the last five key pushes were MENU MENU OK OK MENU").
"""
import argparse
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import oe                              # noqa: E402
from fwprofile import Profile, num     # noqa: E402

LINE = r"^(?P<addr>[0-9a-f]{8}):\s+(?P<bytes>(?:[0-9a-f]{2} )*[0-9a-f]{2})\s+(?P<mn>\S+)\s*(?P<ops>.*)$"


class World:
    def __init__(self, E, disasm, prof, body, objdump):
        self.E, self.p = E, prof
        t = prof.test
        self.stack = num(t["stack"])
        self.calls = {k: (num(t[k][0]), num(t[k][1])) for k in ("boot_call", "event_call", "query_call")}
        self.services = [num(a) for a in t.get("stock_services", [])]
        E.configure(prof.base, prof.base)
        dis = disasm.ExternalDisassembler(
            [objdump, "-D", "-b", "binary", "-m", "am33-2", "--insn-width=8", "--adjust-vma={base}",
             "--start-address={start}", "--stop-address={end}", "{file}"], LINE)
        self.img = E.Image(body, disasm=dis)
        self.notified = []
        self.mem = {}

    def _cpu(self):
        E = self.E
        c = E.CPU(self.img)
        c.sp = self.stack
        for a, v in self.mem.items():
            c.mem[a] = v
        c.stubs[self.p.notify] = E.stub_ret(lambda c: (self.notified.append((c.d[0], c.d[1])) or 0), ["d2"], 8)
        for svc in self.services:      # services only the STOCK filter calls: stubbed for the negative control
            c.stubs[svc] = E.stub_ret(lambda c: 0, [], 4)
        return c

    def _run(self, which, d0, d3=None):
        c = self._cpu()
        c.d[0] = d0
        if d3 is not None:
            c.d[3] = d3
        start, stop = self.calls[which]
        c.run(start, {stop})
        for a in range(self.p.ovr, self.p.ovr + 4):
            self.mem[a] = c.ld(a, 1)
        if c.sp != self.stack:
            raise AssertionError(f"stack not balanced after {which}")
        return c.d[0] & 0xffff

    def boot(self):
        return self._run("boot_call", 0xdead)

    def event(self, ev):
        return self._run("event_call", ev, 0xffff)

    def query(self, code):
        return self._run("query_call", code)

    def ovr(self):
        return self.mem.get(self.p.ovr, 0) | self.mem.get(self.p.ovr + 1, 0) << 8

    def seq(self):
        return self.mem.get(self.p.seq, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--harness", default=os.environ.get("OFH_HARNESS"))
    ap.add_argument("--toolchain", default=os.environ.get("MN10300_TOOLCHAIN"))
    ap.add_argument("--fuzz", type=int, default=6000, help="random key pushes for the sequence fuzz (0 = off)")
    ap.add_argument("--expect-stock", action="store_true")
    ap.add_argument("firmware")
    a = ap.parse_args()
    if not a.harness:
        sys.exit("pass --harness (a clone of Meghnus/oly-truepic-harness) or set OFH_HARNESS")
    sys.path.insert(0, a.harness)
    from ofh.emu import pyemu as E     # noqa: E402
    from ofh.emu import disasm         # noqa: E402
    objdump = os.path.join(a.toolchain, "mn10300-elf-objdump") if a.toolchain else shutil.which("mn10300-elf-objdump")

    p = Profile(a.profile)
    data = open(a.firmware, "rb").read()
    off, n = next(oe.blocks(data))
    w = World(E, disasm, p, oe.decode(data[off + 32:off + 32 + n]), objdump)
    stock = a.expect_stock
    t, k = p.test, p.keys
    L = 0 if stock else p.locked_mode
    push = lambda code: (p.class_push << 16) | code          # noqa: E731
    release = lambda code: (p.class_release << 16) | code    # noqa: E731
    fails = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    def press(code):
        r = w.event(push(code))
        w.event(release(code))
        return r

    r = w.boot()
    check(r == 0, f"start-up step returns {r:#x}, want 0")
    check(w.ovr() == L, f"after start-up override={w.ovr()}, want {L}")
    check(w.seq() == 0, f"after start-up seq={w.seq()}")

    allowed = {n: c for n, c in k.items() if n not in ("ok", "menu")}
    blocked = dict({"ok": k["ok"], "menu": k["menu"]}, **{n: num(c) for n, c in t["blocked_keys"].items()})
    for name, code in list(allowed.items()) + list(blocked.items()):
        want = 1 if (stock or name in allowed) else 0
        for ev in (push(code), release(code)):
            got = w.event(ev)
            check(got == want, f"locked: {name} {'push' if ev == push(code) else 'release'} -> {got}, want {want}")
    for name, ev in t["blocked_events"].items():
        got = w.event(num(ev))
        check(got == (1 if stock else 0), f"locked: {name} -> {got}")
    for name, ev in t["never_filtered_events"].items():
        got = w.event(num(ev))
        check(got == 1, f"locked: {name} must never be filtered, got {got}")
    for code in list(allowed.values()) + list(blocked.values()) + [num(c) for c in t["state_queries"]]:
        got = w.query(code)
        check(got == 1, f"locked: state query {code:#06x} must stay stock (1), got {got}")
    w.mem[p.seq] = 0
    check(not w.notified, "notify called while just pressing buttons")

    M, O, X = k["menu"], k["ok"], num(t["blocked_keys"]["left"])
    for code in (M, M, O, O):
        press(code)
    last = press(M)
    check(last == (1 if stock else 0), f"final MENU delivered={last}")
    check(w.ovr() == 0, f"after unlock override={w.ovr()}, want 0")
    check(w.notified == ([] if stock else [(p.ev_dial, 0)]), f"unlock notify {w.notified}")
    for name, code in list(allowed.items()) + list(blocked.items()):
        check(w.event(push(code)) == 1, f"unlocked: {name} blocked")
    for name, ev in list(t["blocked_events"].items()) + list(t["never_filtered_events"].items()):
        check(w.event(num(ev)) == 1, f"unlocked: {name} blocked")

    names = {"M": M, "O": O, "X": X, "S": k["shutter_half"], "I": num(t["blocked_keys"]["info"])}

    def run(seq, want_toggle, what):
        before = w.ovr()
        w.notified.clear()
        w.mem[p.seq] = 0
        for ch in seq:
            press(names[ch])
        toggled = w.ovr() != before
        check(toggled == (want_toggle and not stock), f"{what}: toggled={toggled}")
        check(bool(w.notified) == (want_toggle and not stock), f"{what}: notify {w.notified}")

    run("MMMOOM", True, "re-lock with an extra leading MENU")
    check(w.ovr() == L, f"after re-lock override={w.ovr()}, want {L}")
    check(w.event(push(M)) == (1 if stock else 0), "MENU not blocked after re-lock")
    check(w.event(push(k["shutter_half"])) == 1, "shutter blocked after re-lock")
    for seq in ("MMOOOMMOOM", "MMOMMOOM", "MMOOXMMOOM"):
        run(seq, True, "must toggle: " + seq)
    for seq in ("MMOO", "MOOM", "MMOM", "MMOOXM", "OOMMO", "MMOIOM", "MMSOOM"):
        run(seq, False, "must not toggle: " + seq)

    w.notified.clear()
    w.mem[p.seq] = 0
    before = w.ovr()
    for code in (M, M, O, O):
        w.event(push(code))
        w.event(p.ev_dial)
        w.event(release(code))
    w.event(push(M))
    check((w.ovr() != before) == (not stock), "state events between pushes broke the sequence")

    if not stock and a.fuzz:
        rng, hist, toggles, ok = random.Random(1), "", 0, True
        w.mem[p.seq] = 0
        locked = w.ovr() == p.locked_mode
        for i in range(a.fuzz):
            ch = rng.choice("MMMOOOIXS")
            press(names[ch])
            hist += ch
            if hist.endswith("MMOOM"):
                locked, hist, toggles = not locked, "", toggles + 1
            if (w.ovr() == p.locked_mode) != locked:
                check(False, f"fuzz: step {i} lock state differs from the reference")
                ok = False
                break
        if ok:
            print(f"fuzz: {a.fuzz} random pushes, {toggles} toggles, all matching the reference")

    label = "stock (negative control)" if stock else "child lock"
    if fails:
        print(f"{label}: {len(fails)} FAILED")
        for f in fails[:40]:
            print("  -", f)
        sys.exit(1)
    print(f"{label}: all checks passed")


if __name__ == "__main__":
    main()
