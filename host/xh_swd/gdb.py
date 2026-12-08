# SPDX-License-Identifier: LGPL-3.0-or-later
"""GDB Remote Serial Protocol 客户端（只实现本工具需要的最小子集）。

兼容 OpenOCD、ST-Link GDB server、pyOCD gdb server 等：
  * ST-Link:  openocd -f interface/stlink.cfg -f target/stm32f4x.cfg -c "gdb_port 3333"
  * CMSIS-DAP: openocd -f interface/cmsis-dap.cfg -f target/stm32f4x.cfg
连接后即可用 $m/$M 读写目标内存，无需暂停也可以（由调试器决定）。
"""

from __future__ import annotations

import socket
import time


class GdbError(RuntimeError):
    pass


class GdbClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 3333, timeout: float = 5.0):
        self.addr = (host, port)
        self.sock = socket.create_connection(self.addr, timeout=timeout)
        self.sock.settimeout(timeout)
        self._buf = b""
        self._handshake()

    # ------------------------------------------------------------- protocol
    def _handshake(self) -> None:
        self.sock.sendall(b"+")
        pkt = self._recv_packet(timeout=2.0)
        if pkt is not None:
            # 调试器有时会先发 stop reply，直接忽略
            pass

    def _recv_byte(self, timeout: float) -> bytes:
        self.sock.settimeout(timeout)
        return self.sock.recv(1)

    def _recv_packet(self, timeout: float = 5.0) -> bytes | None:
        deadline = time.time() + timeout
        buf = bytearray()
        started = False
        while time.time() < deadline:
            chunk = self._recv_byte(max(0.01, deadline - time.time()))
            if not chunk:
                continue
            for b in chunk:
                if b == ord("+"):
                    continue
                if b == ord("$"):
                    started = True
                    buf.clear()
                    continue
                if started:
                    if b == ord("#"):
                        # 校验和两字节
                        self._recv_exact(2, deadline)
                        self.sock.sendall(b"+")
                        return bytes(buf)
                    buf.append(b)
        return None

    def _recv_exact(self, n: int, deadline: float) -> bytes:
        out = bytearray()
        while len(out) < n and time.time() < deadline:
            out += self._recv_byte(max(0.01, deadline - time.time()))
        return bytes(out)

    def _command(self, payload: bytes, timeout: float = 5.0) -> bytes:
        checksum = sum(payload) & 0xFF
        self.sock.sendall(b"$" + payload + b"#" + f"{checksum:02x}".encode())
        reply = self._recv_packet(timeout)
        if reply is None:
            raise GdbError(f"GDB 无响应: {payload[:32]!r}")
        if reply.startswith(b"E"):
            raise GdbError(f"GDB 返回错误 {reply!r}: {payload[:64]!r}")
        return reply

    # ---------------------------------------------------------------- memory
    def read(self, addr: int, size: int, chunk: int = 512) -> bytes:
        out = bytearray()
        remaining = size
        cur = addr
        while remaining > 0:
            n = min(chunk, remaining)
            reply = self._command(f"m{cur:x},{n:x}".encode())
            if len(reply) != n * 2:
                raise GdbError(f"读取 0x{cur:X} 长度不符: {len(reply) // 2} != {n}")
            out += bytes.fromhex(reply.decode())
            cur += n
            remaining -= n
        return bytes(out)

    def write(self, addr: int, data: bytes) -> None:
        reply = self._command(f"M{addr:x},{len(data):x}:{data.hex()}".encode())
        if reply not in (b"OK", b""):
            raise GdbError(f"写入失败: {reply!r}")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
