# SPDX-License-Identifier: LGPL-3.0-or-later
"""离线单测：不依赖硬件，用合成内存验证注册表解码与读写逻辑。"""

import struct
import unittest

from xh_swd.cli import _select
from xh_swd.registry import (
    ENTRY_SIZE,
    MAGIC,
    MAX_ENTRIES,
    VERSION,
    Entry,
    Registry,
    Sample,
    decode_value,
    encode_value,
)


class FakeMem:
    def __init__(self, size: int = 0x4000, base: int = 0x20000000):
        self.base = base
        self.buf = bytearray(size)

    def read(self, addr: int, size: int) -> bytes:
        off = addr - self.base
        if off < 0 or off + size > len(self.buf):
            raise ValueError(f"越界读取 0x{addr:08X}+{size}")
        return bytes(self.buf[off : off + size])

    def write(self, addr: int, data: bytes) -> None:
        off = addr - self.base
        if off < 0 or off + len(data) > len(self.buf):
            raise ValueError("越界写入")
        self.buf[off : off + len(data)] = data


def build_registry() -> tuple[FakeMem, int, Registry]:
    mem = FakeMem()
    table_addr = 0x20000100
    var_float = 0x20001000
    var_i32 = 0x20001010
    var_u8 = 0x20001020

    struct.pack_into("<IHHI", mem.buf, table_addr - mem.base, MAGIC, VERSION, 3, 7)
    entries = [
        (b"bal.pitch", var_float, 1, 1, 0x01),
        (b"joint.pos_deg", var_i32, 2, 4, 0x00),
        (b"bal.rc_sw", var_u8, 6, 2, 0x00),
    ]
    for i, (name, addr, typ, count, flags) in enumerate(entries):
        off = table_addr - mem.base + 12 + i * ENTRY_SIZE
        mem.buf[off : off + 24] = name.ljust(24, b"\0")
        struct.pack_into("<I", mem.buf, off + 24, addr)
        struct.pack_into("<BBBB", mem.buf, off + 28, typ, count, flags, 0)

    struct.pack_into("<f", mem.buf, var_float - mem.base, 1.25)
    struct.pack_into("<ii", mem.buf, var_i32 - mem.base, 300, -150)
    struct.pack_into("<BB", mem.buf, var_u8 - mem.base, 3, 1)

    return mem, table_addr, Registry(mem, table_addr)


class RegistryTest(unittest.TestCase):
    def test_decode_entries(self):
        _mem, _addr, reg = build_registry()
        entries = reg.load()
        self.assertEqual([e.name for e in entries], ["bal.pitch", "joint.pos_deg", "bal.rc_sw"])
        self.assertEqual(entries[0].type_name, "f32")
        self.assertTrue(entries[0].writable)
        self.assertEqual(entries[1].count, 4)
        self.assertEqual(entries[1].element_size, 4)

    def test_sample_values(self):
        _mem, _addr, reg = build_registry()
        entries = reg.load()
        f = reg.sample(entries[0])
        self.assertAlmostEqual(f.values[0], 1.25)
        n = reg.sample(entries[1])
        self.assertEqual(n.values, [300, -150, 0, 0])
        u = reg.sample(entries[2])
        self.assertEqual(u.values, [3, 1])

    def test_write_and_guard(self):
        mem, _addr, reg = build_registry()
        entries = reg.load()
        reg.write(entries[0], 2.5)
        self.assertAlmostEqual(reg.sample(entries[0]).values[0], 2.5)
        with self.assertRaises(PermissionError):
            reg.write(entries[1], 1)

    def test_bad_magic(self):
        mem, table_addr, reg = build_registry()
        mem.buf[table_addr - mem.base] = 0
        with self.assertRaises(RuntimeError):
            reg.load()

    def test_encode_decode_roundtrip(self):
        for type_id in (1, 2, 3, 4, 5, 6, 7):
            raw = encode_value(type_id, 3)
            self.assertEqual(decode_value(type_id, raw), 3)

    def test_filter(self):
        entries = [
            Entry("bal.pitch", 0x20000000, 1, 1, 0),
            Entry("leg0.L0", 0x20000004, 1, 1, 0),
            Entry("joint.pos_deg", 0x20000008, 3, 4, 0),
        ]
        self.assertEqual([e.name for e in _select(entries, "bal.*")], ["bal.pitch"])
        self.assertEqual([e.name for e in _select(entries, "leg*,joint*")], ["leg0.L0", "joint.pos_deg"])

    def test_sample_dict(self):
        entry = Entry("x", 0x20000000, 1, 1, 0)
        self.assertEqual(Sample(entry, [1.0]).as_dict()["name"], "x")


if __name__ == "__main__":
    unittest.main()
