# SPDX-License-Identifier: LGPL-3.0-or-later
"""最小 ELF 解析：符号表 + 可加载内存镜像（不依赖 pyelftools）。

支持 ELF32/ELF64、小端。对本项目的 Cortex-M 固件足够。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Dict, Iterator

SHT_NOBITS = 8
SHT_SYMTAB = 2
SHF_ALLOC = 0x2


@dataclass
class Section:
    name: str
    sh_type: int
    flags: int
    addr: int
    offset: int
    size: int
    link: int
    entsize: int


@dataclass
class Symbol:
    name: str
    value: int
    size: int
    shndx: int


class ElfFile:
    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        if self.data[:4] != b"\x7fELF":
            raise ValueError(f"{path} 不是 ELF 文件")
        self.is64 = self.data[4] == 2
        if self.data[5] != 1:
            raise ValueError("仅支持小端 ELF")
        self._parse_header()
        self._parse_sections()
        self._parse_symbols()

    # ---------------------------------------------------------------- header
    def _parse_header(self) -> None:
        if self.is64:
            (self.e_shoff,) = struct.unpack_from("<Q", self.data, 0x28)
            (self.e_shentsize,) = struct.unpack_from("<H", self.data, 0x3A)
            (self.e_shnum,) = struct.unpack_from("<H", self.data, 0x3C)
            (self.e_shstrndx,) = struct.unpack_from("<H", self.data, 0x3E)
        else:
            (self.e_shoff,) = struct.unpack_from("<I", self.data, 0x20)
            (self.e_shentsize,) = struct.unpack_from("<H", self.data, 0x2E)
            (self.e_shnum,) = struct.unpack_from("<H", self.data, 0x30)
            (self.e_shstrndx,) = struct.unpack_from("<H", self.data, 0x32)

    def _cstr(self, base: int, off: int) -> str:
        end = self.data.index(b"\0", base + off)
        return self.data[base + off : end].decode("utf-8", "replace")

    # -------------------------------------------------------------- sections
    def _parse_sections(self) -> None:
        self.sections: list[Section] = []
        if self.is64:
            fmt = "<IIQQQQIIQQ"
        else:
            fmt = "<IIIIIIIIII"
        raw = []
        for i in range(self.e_shnum):
            off = self.e_shoff + i * self.e_shentsize
            raw.append(struct.unpack_from(fmt, self.data, off))
        if not raw:
            self.shstr = b""
            return
        shstr_off = raw[self.e_shstrndx][4]
        shstr_size = raw[self.e_shstrndx][5]
        self.shstr = self.data[shstr_off : shstr_off + shstr_size]
        for r in raw:
            name_off, sh_type, flags, addr, offset, size, link, _info, _align, entsize = r
            self.sections.append(
                Section(
                    name=self._cstr(0, 0) if False else self._cstr_section_name(name_off),
                    sh_type=sh_type,
                    flags=flags,
                    addr=addr,
                    offset=offset,
                    size=size,
                    link=link,
                    entsize=entsize,
                )
            )

    def _cstr_section_name(self, off: int) -> str:
        end = self.shstr.index(b"\0", off)
        return self.shstr[off:end].decode("utf-8", "replace")

    # --------------------------------------------------------------- symbols
    def _parse_symbols(self) -> None:
        self.symbols: Dict[str, Symbol] = {}
        for sec in self.sections:
            if sec.sh_type != SHT_SYMTAB or sec.link >= len(self.sections):
                continue
            strtab = self.sections[sec.link]
            entsize = sec.entsize or (24 if self.is64 else 16)
            count = sec.size // entsize
            for i in range(1, count):  # 跳过索引 0
                off = sec.offset + i * entsize
                if self.is64:
                    st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from(
                        "<IBBHQQ", self.data, off
                    )
                else:
                    st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from(
                        "<IIIBBH", self.data, off
                    )
                name = self._cstr(strtab.offset, st_name)
                if name:
                    self.symbols[name] = Symbol(name, st_value, st_size, st_shndx)

    def symbol(self, name: str) -> Symbol:
        try:
            return self.symbols[name]
        except KeyError as exc:
            raise KeyError(f"ELF 中找不到符号 {name}") from exc

    def has_symbol(self, name: str) -> bool:
        return name in self.symbols

    # --------------------------------------------------------------- memory
    def iter_alloc(self) -> Iterator[Section]:
        for sec in self.sections:
            if sec.flags & SHF_ALLOC and sec.size:
                yield sec


class ElfMemory:
    """ELF 的初始内存镜像（.bss 视为 0）。用于无硬件时的离线读取。"""

    def __init__(self, elf: ElfFile):
        self.elf = elf
        self._ranges: list[tuple[int, int, bytes]] = []
        for sec in elf.iter_alloc():
            if sec.sh_type == SHT_NOBITS:
                payload = b"\x00" * sec.size
            else:
                payload = elf.data[sec.offset : sec.offset + sec.size]
            self._ranges.append((sec.addr, sec.addr + len(payload), payload))
        self._ranges.sort()

    def read(self, addr: int, size: int) -> bytes:
        out = bytearray()
        cur = addr
        end = addr + size
        while cur < end:
            for start, stop, payload in self._ranges:
                if start <= cur < stop:
                    take = min(stop, end) - cur
                    out += payload[cur - start : cur - start + take]
                    cur += take
                    break
            else:
                raise ValueError(f"地址 0x{cur:08X} 不在 ELF 可加载范围内")
        return bytes(out)

    def write(self, addr: int, data: bytes) -> None:  # 离线模式不可写
        raise NotImplementedError("离线 ELF 模式只读；写参数请连接 GDB server")
