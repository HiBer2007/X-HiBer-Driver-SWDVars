# SPDX-License-Identifier: LGPL-3.0-or-later
"""xh_swd —— 通过 SWD 调试器枚举/读取/写入固件里注册的变量。

固件侧见本仓库 include/xh_swd.h：整张注册表位于符号 ``g_xh_swd_table``，
上位机先读表，再按条目里的地址连续读取数值。

两种数据源：
  * ``GdbClient``   —— 连接 OpenOCD / ST-Link GDB server / pyOCD 的 GDB 端口
                        （ST-Link 与 CMSIS-DAP 都可用）
  * ``ElfMemory``   —— 离线读取 ELF 的初始内存镜像（无硬件时自检/预览）
"""

from .registry import Entry, Registry, TYPE_NAMES, decode_value, encode_value
from .gdb import GdbClient
from .elf import ElfFile, ElfMemory
from .cli import main

__all__ = [
    "Entry",
    "Registry",
    "TYPE_NAMES",
    "decode_value",
    "encode_value",
    "GdbClient",
    "ElfFile",
    "ElfMemory",
    "main",
]
