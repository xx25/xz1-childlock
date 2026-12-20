# What is in this repository, and what is not

**This repository contains no firmware**, and no code, tables, addresses, codes or byte sequences taken from
it: no firmware files, no decoded blocks, no disassembly or decompiler output. The code here is written from
scratch. The documents describe design ideas, not the firmware's code.

## Why

Olympus / OM Digital Solutions firmware comes with a licence agreement, shown by the official updater and by
`tools/get-firmware.sh` before any download. Among other things, the agreement forbids distributing or
uploading the software "whether in whole or in part". So:

- you download the firmware yourself, from the manufacturer, and accept its licence yourself;
- you build the child lock on your own computer, from your own copy, with your own `profile.json`;
- nobody publishes firmware files, patched or not, or anything extracted from them.

The agreement also prohibits changing, modifying, reverse engineering, decompiling or disassembling the
software, and allows using it only with the products it was made for. In some countries, the law overrides some
of these terms. In the UK, the Copyright, Designs and Patents Act 1988 s.296A makes contract terms void where
they prohibit decompiling for interoperability under the conditions of s.50B, or observing, studying and testing
how a program works (s.50BA).

The law does not clearly excuse **modifying** the firmware, though. Building the child lock makes a changed copy
of it, the licence forbids that, and neither s.296A nor s.50C clearly overrides that term. So building and
installing the child lock is very likely a breach of the licence. In practice that is a matter between you and
the manufacturer. You do it at your own risk, and it may affect manufacturer support for the camera. Whether any
of this applies to you depends on where you live. **This is not legal advice.**

## Rules for contributors

- Never commit `profile.json`, firmware files, decoded blocks, disassembly listings, decompiler output, dumps,
  or excerpts from any of them. `.gitignore` covers the usual names.
- Run the leak check before every commit and push:

  ```sh
  python3 -I tools/leakcheck.py --profile /path/to/your/profile.json --stock /path/to/stock.BIN
  ```

  It catches the usual mistakes: forbidden file types, firmware files, long hex or base64 blobs, unlisted
  addresses, profile values (written as hex, bare hex, or decimal), original bytes from your profile, and
  runs of bytes shared with the firmware, including when they are written out as a hex listing. It cannot
  prove a file clean, so read what you commit.

  To run it automatically on every commit, with your private paths in the environment:

  ```sh
  git config core.hooksPath tools/hooks
  export XZ1_PROFILE=/path/to/your/profile.json XZ1_STOCK=/path/to/stock.BIN
  ```

## Trademarks and warranty

Olympus, XZ-1 and OM System are trademarks of their owners. They are used here only to say which camera this
works with. This is an unofficial project, not affiliated with or endorsed by OM Digital Solutions or Olympus.

The software is provided under the Apache License 2.0, **without warranty**. Installing modified firmware can,
in the worst case, make a camera unusable, and may affect its manufacturer support.
