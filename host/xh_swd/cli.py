# SPDX-License-Identifier: LGPL-3.0-or-later
"""命令行入口：xh-swd list / dump / watch / set。"""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
import time
from typing import List, Optional

from .elf import ElfFile, ElfMemory
from .gdb import GdbClient
from .registry import Entry, Registry


def _parse_addr(text: str) -> int:
    return int(text, 0)


def _open(elf_path: str, gdb_addr: Optional[str]):
    elf = ElfFile(elf_path)
    if gdb_addr:
        host, _, port = gdb_addr.partition(":")
        client = GdbClient(host or "127.0.0.1", int(port or 3333))
        return elf, client, Registry.from_elf(elf, client)
    mem = ElfMemory(elf)
    return elf, mem, Registry.from_elf(elf, mem)


def _select(entries: List[Entry], pattern: Optional[str]) -> List[Entry]:
    if not pattern:
        return entries
    return [e for e in entries if any(fnmatch.fnmatch(e.name, p) for p in pattern.split(","))]


def cmd_list(args: argparse.Namespace) -> int:
    _elf, _mem, reg = _open(args.elf, args.gdb)
    entries = _select(reg.load(), args.filter)
    if not entries:
        print("没有匹配的注册项")
        return 1
    print(f"{'name':<20} {'type':<5} {'count':<5} {'w':<2} {'addr':<10}")
    for e in entries:
        print(f"{e.name:<20} {e.type_name:<5} {e.count:<5} {'R' if e.writable else '-':<2} 0x{e.addr:08X}")
    return 0


def cmd_dump(args: argparse.Namespace) -> int:
    _elf, _mem, reg = _open(args.elf, args.gdb)
    entries = _select(reg.load(), args.filter)
    samples = [reg.sample(e) for e in entries]
    payload = {"time": time.time(), "values": [s.as_dict() for s in samples]}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for s in samples:
            vals = ", ".join(f"{v:.6g}" if isinstance(v, float) else str(v) for v in s.values)
            print(f"{s.entry.name:<20} {s.entry.type_name:<5} {vals}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    _elf, _mem, reg = _open(args.elf, args.gdb)
    entries = _select(reg.load(), args.filter)
    if not entries:
        print("没有匹配的注册项")
        return 1
    header = ["t"] + [f"{e.name}[{i}]" for e in entries for i in range(e.count)]
    out = open(args.csv, "w", encoding="utf-8") if args.csv else sys.stdout
    try:
        out.write(",".join(header) + "\n")
        start = time.time()
        period = 1.0 / args.hz if args.hz > 0 else 0.05
        while True:
            t0 = time.time()
            row = [f"{time.time() - start:.3f}"]
            for e in entries:
                s = reg.sample(e)
                row += [f"{v:.6g}" if isinstance(v, float) else str(v) for v in s.values]
            out.write(",".join(row) + "\n")
            if args.csv:
                # 只看文件时降低刷新频率，避免刷屏
                pass
            else:
                out.flush()
            if args.duration > 0 and (time.time() - start) >= args.duration:
                break
            sleep = period - (time.time() - t0)
            if sleep > 0:
                time.sleep(sleep)
    except KeyboardInterrupt:
        pass
    finally:
        if args.csv:
            out.close()
            print(f"已保存 {args.csv}")
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    _elf, mem, reg = _open(args.elf, args.gdb)
    entries = reg.load()
    matches = [e for e in entries if e.name == args.name]
    if not matches:
        matches = _select(entries, args.name)
    if not matches:
        print(f"找不到变量 {args.name}")
        return 1
    entry = matches[0]
    value = float(args.value)
    reg.write(entry, value, args.index)
    print(f"{entry.name}[{args.index}] = {value:g}  (0x{entry.addr:08X})")
    if isinstance(mem, ElfMemory):
        print("（离线模式只读，以上不会写入目标）")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="xh-swd",
        description="通过 SWD 调试器读取固件里注册的变量（ST-Link / CMSIS-DAP 均可）",
    )
    p.add_argument("--elf", required=True, help="固件 ELF 路径")
    p.add_argument("--gdb", help="GDB server 地址，如 127.0.0.1:3333；省略则离线读 ELF 镜像")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="列出注册变量")
    pl.add_argument("--filter", help="名字过滤，支持 fnmatch 与逗号分隔")
    pl.set_defaults(func=cmd_list)

    pd = sub.add_parser("dump", help="读取一次当前值")
    pd.add_argument("--filter")
    pd.add_argument("--json", action="store_true")
    pd.set_defaults(func=cmd_dump)

    pw = sub.add_parser("watch", help="连续采样（CSV 输出）")
    pw.add_argument("--filter")
    pw.add_argument("--hz", type=float, default=20.0)
    pw.add_argument("--duration", type=float, default=0.0, help="秒；0 表示一直采样")
    pw.add_argument("--csv", help="写入 csv 文件；省略则打印到 stdout")
    pw.set_defaults(func=cmd_watch)

    ps = sub.add_parser("set", help="写入可写变量（Debug 调参）")
    ps.add_argument("name")
    ps.add_argument("value")
    ps.add_argument("--index", type=int, default=0)
    ps.set_defaults(func=cmd_set)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
