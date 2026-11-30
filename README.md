# xr-swd-vars

通过 SWD（ST-Link / CMSIS-DAP）**直接读取和修改固件变量**的一套库：

```
include/xr_swd.h      固件侧注册表 API（C/C++ 可用）
src/xr_swd.cpp        固件侧实现（FreeRTOS 临界区 + libxr 错误码）
host/                 上位机 Python 包 xr-swd（GDB RSP 客户端 + ELF 离线模式）
```

## 工作原理

1. 固件把关心的变量登记到 `g_xr_swd_table`：`{name, addr, type, count, flags}`；
2. 上位机从 ELF 找到该符号，经调试器读回整张表；
3. 之后按条目地址连续读值（`watch` 输出 CSV），`writable` 条目可直接写回（在线调参）。

## 固件侧

```cmake
add_subdirectory(third_party/xr-swd-vars)
target_link_libraries(xr_swd_vars PUBLIC br_includes xr)   # 需要 FreeRTOS 头与 libxr
```

```c
#include "xr_swd.h"
xr_swd_register_f32("bal.pitch", &chassis_balance.pitch, 1, 0);
xr_swd_register_f32("bal.pitch_set", &chassis_balance.pitch_set, 1, 1); /* 可写 */
```

## 上位机

```powershell
pip install -e host
openocd -f interface/stlink.cfg -f target/stm32f4x.cfg    # 或 cmsis-dap.cfg
xr-swd --elf build/Debug/standard_robot.elf --gdb 127.0.0.1:3333 list
xr-swd --elf build/Debug/standard_robot.elf --gdb 127.0.0.1:3333 watch --filter "bal.*" --hz 50 --csv bal.csv
xr-swd --elf build/Debug/standard_robot.elf --gdb 127.0.0.1:3333 set bal.rate 25.0
```

无硬件时加 `--elf` 不加 `--gdb` 即可离线解析符号（数值取 ELF 初始镜像）。

## 测试

```powershell
python -m unittest discover -s host/tests -v
```