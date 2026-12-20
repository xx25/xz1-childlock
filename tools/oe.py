#!/usr/bin/env python3
"""Olympus "OE" firmware container: decode, encode, verify, unpack.

usage:
  python3 -I tools/oe.py info   FIRMWARE.BIN           list blocks, verify checksums and encode/decode round trip
  python3 -I tools/oe.py unpack FIRMWARE.BIN OUTDIR    write each decoded block to OUTDIR/blockN_kindXXXX.bin

Format (same family as other Olympus cameras of the era; see fishcu/oly_fw_analysis):
  the file is a sequence of blocks; each block = 32-byte header + body + 32-byte trailer.
  header: 0x00 magic (2 bytes), 0x02 model id (2 bytes), 0x08 load address (u32 LE), 0x0C body length (u32 LE),
          0x14 kind (u16 LE). The trailer repeats the first 28 header bytes and holds the checksum at 0x1C.
  body:   scrambled per 16-byte group: decoded[o] = ~raw[ORDER[o]].
  check:  sum of all little-endian u32 words of header + DECODED body + trailer == 0 (mod 2^32).
"""
import array
import os
import struct
import sys

ORDER = (1, 3, 0, 2, 6, 4, 7, 5, 11, 10, 9, 8, 13, 14, 12, 15)
_INVERT = bytes(i ^ 0xFF for i in range(256))


def decode(raw):
    out = bytearray(len(raw))
    for o, i in enumerate(ORDER):
        out[o::16] = raw[i::16].translate(_INVERT)
    return bytes(out)


def encode(dec):
    out = bytearray(len(dec))
    for o, i in enumerate(ORDER):
        out[i::16] = dec[o::16].translate(_INVERT)
    return bytes(out)


def sum32(b):
    a = array.array("I")
    a.frombytes(b)
    if sys.byteorder != "little":
        a.byteswap()
    return sum(a) & 0xFFFFFFFF


def blocks(data):
    """Yield (offset, body_length) for every block; the file must end exactly on a block boundary."""
    off = 0
    while off < len(data):
        n = struct.unpack_from("<I", data, off + 12)[0]
        if off + 64 + n > len(data):
            raise ValueError(f"block at {off:#x} overruns the file")
        yield off, n
        off += 64 + n


def parts(data, off, n):
    """(header, raw body, trailer) of the block at off."""
    return data[off:off + 32], data[off + 32:off + 32 + n], data[off + 32 + n:off + 64 + n]


def checksum_ok(header, decoded, trailer):
    return (sum32(header) + sum32(decoded) + sum32(trailer)) & 0xFFFFFFFF == 0


def fix_checksum(header, decoded, trailer):
    """Return a trailer whose checksum field makes the block sum to zero."""
    t = bytearray(trailer)
    t[28:32] = bytes(4)
    struct.pack_into("<I", t, 28, -(sum32(header) + sum32(decoded) + sum32(bytes(t))) & 0xFFFFFFFF)
    return bytes(t)


def main(argv):
    if len(argv) < 2 or argv[0] not in ("info", "unpack"):
        sys.exit(__doc__)
    data = open(argv[1], "rb").read()
    ok = True
    for k, (off, n) in enumerate(blocks(data)):
        h, raw, t = parts(data, off, n)
        dec = decode(raw)
        good = checksum_ok(h, dec, t)
        rt = encode(dec) == raw
        ok &= good and rt
        addr, kind = struct.unpack_from("<I", h, 8)[0], struct.unpack_from("<H", h, 0x14)[0]
        print(f"block {k}: magic {h[:2].decode('latin-1')!r} model {h[2:4].hex()} load {addr:#010x} "
              f"length {n:#x} kind {kind:#06x}  checksum {'OK' if good else 'BAD'}  round-trip {'OK' if rt else 'BAD'}")
        if argv[0] == "unpack":
            os.makedirs(argv[2], exist_ok=True)
            open(os.path.join(argv[2], f"block{k}_kind{kind:04x}.bin"), "wb").write(dec)
    print("all blocks OK" if ok else "ERRORS FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
