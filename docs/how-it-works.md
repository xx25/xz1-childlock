# How the child lock works, and how to find the values yourself

This repository contains no firmware, and no code, tables, addresses, codes or bytes taken from it (see
[legal.md](legal.md)). This page describes design ideas only.
The child lock is generic code that reads every firmware-specific number from a private `profile.json`. This
page explains what those numbers are and how to find them in your own copy of the firmware.

## Tools

- **The container:** `tools/oe.py unpack` decodes the firmware into blocks. Block 0 is the main program, for a
  Panasonic **MN10300 / AM33** CPU.
- **Disassembler:** GNU binutils built with `--target=mn10300-elf`. Use `objdump -D -b binary -m am33-2
  --adjust-vma=BASE`.
- **Decompiler:** Ghidra with the [ghidra-mn103](https://github.com/nsud-dev/ghidra-mn103) extension
  (processor `MN103:LE:32:AM33-2`), loaded as a raw binary at the base address.
- **Base address:** `tools/find_base.py` finds where block 0 runs. Code points at its own strings, so one base
  collects thousands of votes and every other candidate only a few hundred.
- **Emulator:** [oly-truepic-harness](https://github.com/Meghnus/oly-truepic-harness), which runs firmware
  functions for the tests.

## The design

The patch changes three places in block 0. All three are no longer needed by the stock firmware, so no extra
space is required.

1. **The input filter.** The application's main event loop receives input events from a queue. Before it
   handles an event of the "input" kind, it calls a small function that answers "is this input enabled?". When
   the answer is 0, the event is dropped. Some firmware also asks this function about the state of a key or
   switch (a bare 16-bit code). On the XZ-1 that function has no effect in normal use, so
   `childlock/filter.S` replaces it, in the same space, with the child lock.
2. **The main loop.** It masks the event to 16 bits before calling the filter. The child lock needs the whole
   event, to tell a key push from a release, a jog-dial turn or a state change. Two NOPs replace the masking
   instruction.
3. **The start-up step.** It clears the firmware's **mode-dial override**: a 16-bit value which, when not zero,
   replaces what the real mode dial reports. `childlock/boot.S` writes the
   dial value of iAUTO there instead. From power-on, the camera believes the dial is on iAUTO. The same store
   also clears the secret-sequence counter.

The filter:

- **Unlocking:** it counts the secret sequence on key push events. When the sequence completes, it toggles the
  override between iAUTO and 0. Then it posts a "mode dial changed" event, the same event the dial itself
  sends, so the camera re-reads the dial and switches mode at once.
- **While locked:** it drops key pushes, key releases and jog/ring events, except the allowed keys.
- **Never dropped:** state events and other event classes. Power-down and sleep requests, the card door, HDMI
  and the viewfinder must never be filtered; the first test version made exactly that mistake.

## Finding the values (fields of `profile.example.json`)

| Field | How to find it |
|---|---|
| `block0_base` | `tools/find_base.py` on the decoded block 0. |
| `dial_override` | The function that reads the mode dial returns this value instead of the hardware when it isn't 0. |
| `locked_mode` | The firmware converts raw dial values into modes through a small table. Look for the value that maps to iAUTO. |
| `filter` addr | The function the main event loop calls before dispatching input events. Make sure replacing it loses nothing on your camera. |
| `seq_counter` | A byte next to the dial override that nothing else needs. |
| `boot` addr | The start-up step that clears the override. |
| `loop` addr | The instruction that masks the event to 16 bits right before the filter call. |
| `notify` | The function the dial's own driver uses to post its event (d0 = event, d1 = value). |
| `keys`, `values` | The firmware's table that maps hardware input ids to application events (the event names are in the strings). Push and release share a key code and differ in the class, the upper 16 bits. |
| `expect`, `expect_sha256` | The original bytes at each site. `build.py` refuses to patch anything else. |
| `test` | The call instructions that reach each patched function, for the emulator test. |

`build.py` also checks the layout assumptions the compact code relies on. For example, it checks that zoom up,
zoom down and power have consecutive codes. If your profile does not fit, it stops instead of building.
