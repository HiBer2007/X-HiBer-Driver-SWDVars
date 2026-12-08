# X-HiBer-Driver-SWDVars

SWD 在线变量注册表库（X-HiBer 库群成员）。

固件侧一行代码把变量登记进一张位于固定符号的注册表；上位机通过调试口
（ST-Link / CMSIS-DAP，经 OpenOCD / ST-Link GDB server / pyOCD 的 GDB 端口）
直接枚举、连续读取、并可写回这些变量——不占用任何通信外设、不打断固件运行、
无需为观测修改业务代码。

```text
include/xh_swd.hpp    固件侧权威接口（C++：XH::SWD::v1::Registry）
include/xh_swd.h      C ABI 兼容层 + ABI 常量/类型/注册宏（转调 C++）
src/xh_swd.cpp        固件侧实现
host/                 上位机 Python 包 xh-swd（GDB RSP 客户端 + 离线 ELF 模式）
docs/quickstart.md    上手指南（固件工程师 / 上位机使用者两部分）
```

## 何时用它

- **在线调参**：PID 增益、目标值等以 `writable` 注册，上位机改写即时生效；
- **曲线记录**：`watch` 按 `--hz` 连续采样输出 CSV，替代临时串口打印；
- **无余量场景**：串口/CAN 带宽已被业务占满，或根本没有引出通信口时，
  只要留调试口就能观测与调参。

本库是纯观测层：不参与任何业务数据通路，不初始化任何外设，对固件时序的
唯一影响是注册瞬间的短临界区（PRIMASK，数百周期级）。

## 工作原理（读表协议）

1. 固件把变量登记为 `g_xh_swd_table` 中的一条 `{name, addr, type, count, flags}`；
2. 上位机从 ELF 符号表找到 `g_xh_swd_table` 的地址，读出 12 字节表头
   `magic/version/count/seq`；
3. 按 `count` 连续读出条目区，再复读一次表头，比对 `seq` 与 `count` 未变，
   即得到一份一致快照（读取期间固件又注册了变量则自动重试）；
4. 此后按每条目的 `addr` 连续读取数值；带 `XH_SWD_FLAG_WRITABLE` 的条目
   允许上位机写回（在线调参）。

表头 `magic` 与类型码等常量是固件与主机工具的内存契约，两边的取值完全一致
且不得改动（`XH_SWD_MAGIC = 0x44525758`，类型码 1..7，见下文 API 表）。

## 固件侧快速开始

```cmake
add_subdirectory(submodules/X-HiBer-OS)            # 必须先加（本库依赖 xh_def.h）
add_subdirectory(submodules/X-HiBer-Driver-SWDVars)
target_link_libraries(app PRIVATE xhiber_swd)       # 别名 XH::swd
```

C++ 权威接口（默认，`include/xh_swd.hpp`）：

```cpp
#include "xh_swd.hpp"

XH::SWD::v1::Registry::RegisterF32("bal.pitch", &bal.pitch, 1, 0);  /* 只读观测 */
XH::SWD::v1::Registry::RegisterF32("bal.kp", &bal.kp, 1, 1);        /* 可写，在线调参 */
XH::SWD::v1::Registry::Register("motor.rpm", motor_rpm, XH_SWD_TYPE_F32, 4, 0);
```

C 兼容层（`include/xh_swd.h`，转调上面的类，登记的是同一张表）：

```c
#include "xh_swd.h"

XH_SWD_REG(bal.pitch);        /* 宏在 C 与 C++ 下均可用 */
XH_SWD_REG_RW(bal.kp);
XH_SWD_REG_ARRAY("motor.rpm", motor_rpm);
XH_SWD_v1_RegisterU32("sys.tick", &g_tick, 1, 0);
```

注册函数在 ISR、任务与调度器启动前的裸机阶段均可调用
（临界区用 `XH_IrqSave`/`XH_IrqRestore`，PRIMASK 原语，ISR 安全）。

## 上位机快速开始

```powershell
pip install -e host
openocd -f interface/stlink.cfg -f target/stm32f4x.cfg -c "gdb_port 3333"  # 或 cmsis-dap.cfg

xh-swd --elf build/Debug/app.elf --gdb 127.0.0.1:3333 list
xh-swd --elf build/Debug/app.elf --gdb 127.0.0.1:3333 watch --filter "bal.*" --hz 50 --csv bal.csv
xh-swd --elf build/Debug/app.elf --gdb 127.0.0.1:3333 set bal.kp 25.0
```

省略 `--gdb` 则进入离线模式：只解析 ELF 镜像（`.bss` 视为 0），可用于
无硬件时核对注册表内容。完整命令与安装细节见 [docs/quickstart.md](docs/quickstart.md)。

## 固件侧 API 参考

分层：`xh_swd.hpp` 的 `XH::SWD::v1::Registry`（静态方法类）是权威实现；
`xh_swd.h` 的 `XH_SWD_v1_*` 是浅封装 C 兼容层，转调这些方法（C ABI 签名稳定，
适合作为跨工具链的二进制边界）。返回值统一为 `XH_Status`（X-HiBer-OS，
`xh_def.h`）：`XH_STATUS_OK = 0` 成功，负值为失败原因。

### C++（权威接口，`xh_swd.hpp`）

| 方法 | 说明 |
| --- | --- |
| `XH::SWD::v1::Registry::Register(name, addr, type, count, flags)` | 登记一个变量。`name` 最长 `XH_SWD_NAME_LEN-1`；`type` 取 `XH_SWD_TYPE_*`；`count` 为数组元素个数；`flags` 可置 `kFlagWritable`。同名可重复注册（追加）。表满返回 `XH_STATUS_FULL`，参数非法返回 `XH_STATUS_ARG_ERR` |
| `Registry::RegisterF32 / RegisterU32 / RegisterI32(name, addr, count, writable)` | 类型便捷注册；`writable` 非 0 即置可写 |
| `Registry::Version()` | 版本字符串，如 `"0.1.0"` |

类型/常量别名：`Entry`/`Table`（即 `xh_swd_entry_t`/`xh_swd_table_t`）、
`kMagic`/`kVersion`/`kMaxEntries`/`kNameLen`/`kFlagWritable`（取值与
`xh_swd.h` 的 ABI 常量一致）。

### C（兼容层，`xh_swd.h`，转调 C++）

| 函数 | 说明 |
| --- | --- |
| `XH_SWD_v1_Register(name, addr, type, count, flags)` | 转调 `Registry::Register`，语义同上 |
| `XH_SWD_v1_RegisterF32 / RegisterU32 / RegisterI32(name, addr, count, writable)` | 转调对应类型便捷方法 |
| `XH_SWD_v1_Version(void)` | 转调 `Registry::Version` |

### 注册宏（两种语言通用）

| 宏 | 展开 |
| --- | --- |
| `XH_SWD_REG(v)` | 用变量名做显示名注册只读 float |
| `XH_SWD_REG_RW(v)` | 同上，但可写 |
| `XH_SWD_REG_NAMED(n, v)` | 自定义显示名注册只读 float |
| `XH_SWD_REG_ARRAY(n, v)` | 数组整体注册（count = 元素个数） |

类型码（**ABI 常量，不得改动**，与 `host/xh_swd/registry.py` 一一对应）：

| 码 | 类型 | 码 | 类型 |
| --- | --- | --- | --- |
| 1 | `f32` | 5 | `u16` |
| 2 | `i32` | 6 | `u8` |
| 3 | `u32` | 7 | `i8` |
| 4 | `i16` | | |

## 主机侧 CLI 用法

以 `host/xh_swd/cli.py` 为准。全局参数：`--elf <固件 ELF 路径>`（必填）、
`--gdb <host:port>`（省略则离线读 ELF 镜像）。

| 子命令 | 选项 | 说明 |
| --- | --- | --- |
| `list` | `--filter <pattern>` | 列出注册变量（fnmatch 通配，逗号分隔多个） |
| `dump` | `--filter`、`--json` | 读一次当前值；`--json` 输出机读格式 |
| `watch` | `--filter`、`--hz`（默认 20）、`--duration`（秒，0 = 一直）、`--csv <file>` | 连续采样输出 CSV |
| `set` | `name value --index <i>` | 写回可写条目（`--index` 选数组元素） |

## CCM 兼容

- **表本体进 CCM**：定义 `XH_SWD_TABLE_SECTION` 为 CCM 数据段属性即可，
  如 `__attribute__((section(".ccmdata")))`。CCM 段不保证零初始化——
  表头 `magic/version` 由本库静态构造器主动写入，兼容该情形；
- **被注册变量本身位于 CCM**（`0x10000000` 地址域）：直接注册即可，
  SWD/DAP 可直接读写该域，无需任何额外处理（该域 DMA 不可达，但 DMA 与
  本工具无关）；
- CMake：工程里存在 `xhiber_ccm`（X-HiBer-CCM）目标时本库自动可选链接。

## 集成与配置

| 项 | 值 | 说明 |
| --- | --- | --- |
| CMake 目标 | `xhiber_swd`（别名 `XH::swd`） | 库类型默认 `STATIC` |
| `XH_SWD_LIB_TYPE` | `STATIC` \| `OBJECT` | 缓存变量，父工程可覆盖 |
| 必需依赖 | `xhiber_os` | X-HiBer-OS；缺失时 CMake 配置阶段直接报错并给出加法顺序 |
| 可选依赖 | `xhiber_ccm` | X-HiBer-CCM；存在时链接，表达 CCM 兼容姿态 |
| 语言标准 | C23 / C++17 | 与 X-HiBer-OS 一致 |

## 性能与资源开销

独立编译（同工具链同 `-Os` 档）：FLASH 394 B / SRAM 3088 B；其中 SRAM 主体是 96 条目注册表（3092 B，含表头），经 `XH_SWD_TABLE_SECTION` 可整体移入 CCM 数据段使普通 SRAM 占用归零。

## 许可证

LGPL-3.0-or-later（见 [LICENSE](LICENSE)；LGPL 引用的 GPLv3 全文见
[COPYING.GPLv3](COPYING.GPLv3)）。
