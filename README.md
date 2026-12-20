# xz1-childlock

A **child lock** for the Olympus XZ-1 compact camera, and tools to **update its firmware from Linux**.

Small children love turning the mode dial and pressing every button. With the child lock, the camera starts in
iAUTO every time. Only the shutter, zoom, power and Movie buttons work, and the mode dial and menus are ignored
until you enter a secret button sequence. See the [user guide](docs/child-lock.md).

> Unofficial. Not affiliated with OM Digital Solutions or Olympus. No warranty: modified firmware can, in the
> worst case, make a camera unusable, and modifying it is against the firmware's licence (see
> [legal.md](docs/legal.md)). **This repository contains no firmware, and no code, tables, addresses, codes or
> bytes taken from it.** You build the child lock yourself from your own official download.

## Contents

| | |
|---|---|
| [docs/firmware-update-linux.md](docs/firmware-update-linux.md) | Download official firmware and update the camera from Linux, with no Windows or Mac |
| [docs/child-lock.md](docs/child-lock.md) | Child lock: behaviour, secret sequence, install, going back to stock |
| [docs/how-it-works.md](docs/how-it-works.md) | Design, and how to find the firmware-specific values for your own profile |
| [docs/legal.md](docs/legal.md) | Why there is no firmware here, and the leak check for contributors |
| `tools/get-firmware.sh` | Download firmware from the manufacturer's update server |
| `tools/oe.py` | Decode, verify and unpack the Olympus "OE" firmware container |
| `tools/find_base.py` | Find the run-time load address of a decoded block |
| `tools/leakcheck.py` | Fail if anything firmware-derived is about to be committed |
| `childlock/` | The child lock: `filter.S`, `boot.S` (MN10300 assembly), `build.py`, `test_childlock.py` |

## Firmware update only

```sh
tools/get-firmware.sh E071 ~/xz1-firmware        # XZ-1, firmware 1.5
```

Then follow [docs/firmware-update-linux.md](docs/firmware-update-linux.md).

## Building the child lock

You need:

- **Python 3** (plus numpy for `tools/find_base.py`)
- **The official firmware 1.5 file**, from `tools/get-firmware.sh`.
- **GNU binutils for MN10300.** Distribution packages usually leave this target out, so build it yourself
  (about five minutes):

  ```sh
  wget https://ftp.gnu.org/gnu/binutils/binutils-2.44.tar.xz     # verify the .sig as usual
  tar xf binutils-2.44.tar.xz && cd binutils-2.44
  ./configure --target=mn10300-elf --prefix=$HOME/mn10300 --disable-nls --disable-werror
  make -j"$(nproc)" && make install                              # tools in $HOME/mn10300/bin
  ```

- **A `profile.json`** with the firmware-specific addresses and codes. It is not published here, by design.
  Create your own from [`profile.example.json`](profile.example.json) by following
  [docs/how-it-works.md](docs/how-it-works.md), and keep it outside this repository.

Build:

```sh
python3 -I childlock/build.py --profile ~/private/profile.json --toolchain $HOME/mn10300/bin \
    ~/xz1-firmware/OLY_E_071_1502_0000_0000.BIN ~/xz1-childlock-out
```

The build checks the stock file's SHA-256 and every original byte it replaces. It proves that the output
differs from stock only at the patch sites and the checksum. It writes:

- `~/xz1-childlock-out/DCOLYMP/E0719999.BIN`: the child lock
- `~/xz1-childlock-out/RESTORE/DCOLYMP/E0719999.BIN`: stock, for going back

Test in the emulator (needs a clone of [oly-truepic-harness](https://github.com/Meghnus/oly-truepic-harness)):

```sh
python3 -I childlock/test_childlock.py --profile ~/private/profile.json --harness ~/src/oly-truepic-harness \
    --toolchain $HOME/mn10300/bin ~/xz1-childlock-out/DCOLYMP/E0719999.BIN
python3 -I childlock/test_childlock.py ... ~/xz1-childlock-out/RESTORE/DCOLYMP/E0719999.BIN --expect-stock
```

The first run should print `child lock: all checks passed`, the second
`stock (negative control): all checks passed`. Run them crossed (stock file without `--expect-stock`, and the
other way round) and dozens of checks fail, which shows the tests can tell the two apart.

Install as described in the [user guide](docs/child-lock.md#installing).

## Status

- Firmware update from Linux: tested on one XZ-1, 1.4 → 1.5.
- Child lock: tested in the emulator on the built file, then installed on one XZ-1, where it works.
- Going back from the child lock to stock firmware: not yet tried on a camera.

## Credits

- [fishcu/oly_fw_analysis](https://github.com/fishcu/oly_fw_analysis): published facts about the Olympus firmware
  container, and the practice of keeping firmware out of repositories.
- [Meghnus/oly-truepic-harness](https://github.com/Meghnus/oly-truepic-harness): the MN10300 emulator used by
  the tests (an external dependency; nothing copied).
- [nsud-dev/ghidra-mn103](https://github.com/nsud-dev/ghidra-mn103): MN10300 support for Ghidra.
- [Ilia/pen-ep-mods](https://github.com/Ilia/pen-ep-mods): SD-card firmware installation on related PEN models.
- GNU binutils (MN10300 assembler and disassembler).

## Contributing

Run `tools/leakcheck.py` before every commit (see [legal.md](docs/legal.md)), and never paste disassembly,
decompiler output or firmware bytes into issues or pull requests: they are public at once.

## Licence

Copyright 2026 the xz1-childlock authors. [Apache License 2.0](LICENSE). Olympus, XZ-1 and OM System are trademarks of their owners.
