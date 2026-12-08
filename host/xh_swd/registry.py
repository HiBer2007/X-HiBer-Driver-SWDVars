# SPDX-License-Identifier: LGPL-3.0-or-later
"""注册表解码：读取 g_xh_swd_table 并解码条目。"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any, List

MAGIC = 0x44525758  # 'XWRD'，与 xh_swd.h 保持一致
VERSION = 1
ENTRY_SIZE = 32
NAME_LEN = 24
MAX_ENTRIES = 96
TABLE_SYMBOL = "g_xh_swd_table"

TYPE_NAMES = {
    1: "f32",
    2: "i32",
    3: "u32",
    4: "i16",
    5: "u16",
    6: "u8",
    7: "i8",
}

_FORMATS = {
    1: ("f", 4),
    2: ("i", 4),
    3: ("I", 4),
    4: ("h", 2),
    5: ("H", 2),
    6: ("B", 1),
    7: ("b", 1),
}

FLAG_WRITABLE = 0x01


@dataclass
class Entry:
    name: str
    addr: int
    type_id: int
    count: int
    flags: int

    @property
    def type_name(self) -> str:
        return TYPE_NAMES.get(self.type_id, f"?{self.type_id}")

    @property
    def writable(self) -> bool:
        return bool(self.flags & FLAG_WRITABLE)

    @property
    def element_size(self) -> int:
        return _FORMATS[self.type_id][1]

    @property
    def size(self) -> int:
        return self.element_size * self.count


@dataclass
class Sample:
    entry: Entry
    values: List[Any]

    def as_dict(self) -> dict:
        return {
            "name": self.entry.name,
            "type": self.entry.type_name,
            "writable": self.entry.writable,
            "values": self.values,
        }


def decode_value(type_id: int, raw: bytes) -> Any:
    fmt, _size = _FORMATS[type_id]
    return struct.unpack("<" + fmt, raw)[0]


def encode_value(type_id: int, value: float) -> bytes:
    fmt, size = _FORMATS[type_id]
    if fmt in ("f",):
        return struct.pack("<f", float(value))
    return struct.pack("<" + fmt, int(value))


class Registry:
    """从任意内存读取器（GDB 或 ELF 镜像）枚举注册变量。"""

    def __init__(self, mem, table_addr: int):
        self.mem = mem
        self.table_addr = table_addr

    @classmethod
    def from_elf(cls, elf, mem) -> "Registry":
        return cls(mem, elf.symbol(TABLE_SYMBOL).value)

    def _read_header(self) -> tuple[int, int, int]:
        raw = self.mem.read(self.table_addr, 12)
        magic, version, count, seq = struct.unpack("<IHHI", raw)
        return (magic, count, seq) if version == VERSION else (magic, 0, seq)

    def load(self, retries: int = 3) -> List[Entry]:
        for _ in range(retries):
            magic, count, seq = self._read_header()
            if magic != MAGIC:
                raise RuntimeError(
                    f"注册表 magic 不匹配（读到 0x{magic:08X}，期望 0x{MAGIC:08X}）；"
                    "确认固件已启动且 ELF 与目标一致"
                )
            if count > MAX_ENTRIES:
                raise RuntimeError(f"注册表条目数异常：{count}")
            raw = self.mem.read(self.table_addr + 12, count * ENTRY_SIZE)
            _magic2, count2, seq2 = self._read_header()
            if (seq2, count2) == (seq, count):
                return self._parse_entries(raw, count)
        raise RuntimeError("注册表在读取过程中发生变化，请重试")

    def _parse_entries(self, raw: bytes, count: int) -> List[Entry]:
        entries: List[Entry] = []
        for i in range(count):
            off = i * ENTRY_SIZE
            name_raw = raw[off : off + NAME_LEN]
            name = name_raw.split(b"\0", 1)[0].decode("utf-8", "replace")
            (addr,) = struct.unpack_from("<I", raw, off + NAME_LEN)
            type_id, count_elems, flags, _reserved = struct.unpack_from("<BBBB", raw, off + NAME_LEN + 4)
            if addr == 0 or type_id not in _FORMATS:
                continue
            entries.append(Entry(name, addr, type_id, count_elems or 1, flags))
        return entries

    def sample(self, entry: Entry) -> Sample:
        raw = self.mem.read(entry.addr, entry.size)
        step = entry.element_size
        values = [decode_value(entry.type_id, raw[i * step : (i + 1) * step]) for i in range(entry.count)]
        return Sample(entry, values)

    def write(self, entry: Entry, value: float, index: int = 0) -> None:
        if not entry.writable:
            raise PermissionError(f"{entry.name} 未标记为可写")
        if not 0 <= index < entry.count:
            raise IndexError("索引越界")
        self.mem.write(entry.addr + index * entry.element_size, encode_value(entry.type_id, value))
