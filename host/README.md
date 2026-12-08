# SPDX-License-Identifier: LGPL-3.0-or-later
<!-- 本文件是 Python 包 xh-swd 的自述（pyproject.toml 的 readme 指向这里）。 -->

# xh-swd —— SWD 在线变量读取工具

通过 SWD 调试器（ST-Link / CMSIS-DAP，经 OpenOCD / ST-Link GDB server / pyOCD 的
GDB 端口）枚举、连续读取、在线写回固件里注册的变量。

固件侧注册表见本仓库 `include/xh_swd.h`（X-HiBer-Driver-SWDVars）；
完整用法见仓库根目录 `README.md` 与 `docs/quickstart.md`。

```powershell
pip install -e host
xh-swd --elf build/Debug/app.elf --gdb 127.0.0.1:3333 list
xh-swd --elf build/Debug/app.elf --gdb 127.0.0.1:3333 watch --filter "bal.*" --csv bal.csv
xh-swd --elf build/Debug/app.elf --gdb 127.0.0.1:3333 set bal.kp 25.0
```

许可证：LGPL-3.0-or-later（见仓库根目录 `LICENSE`）。
