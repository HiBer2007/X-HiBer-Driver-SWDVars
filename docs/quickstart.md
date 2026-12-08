# 快速上手：X-HiBer-Driver-SWDVars

本文面向两类读者，分别独立成章，各取所需：

- **固件工程师**（第一章）：把变量登记进注册表、CCM 放置、CMake 集成；
- **上位机使用者**（第二章）：安装 `xh-swd` 工具、连接调试器、读表协议原理与
  全部 CLI 命令。

---

## 第一章 固件工程师

### 1.1 CMake 集成

本库依赖 X-HiBer-OS 的接口头 `xh_def.h`（`XH_Status` 状态码、
`XH_IrqSave`/`XH_IrqRestore` 临界区原语），必须**先**把 X-HiBer-OS 加进构建：

```cmake
add_subdirectory(submodules/X-HiBer-OS)              # ① 先加 OS（必需）
add_subdirectory(submodules/X-HiBer-Driver-SWDVars)   # ② 再加本库
target_link_libraries(app PRIVATE xhiber_swd)        # ③ 链接（别名 XH::swd）
```

配置项：

| 项 | 默认 | 说明 |
| --- | --- | --- |
| `XH_SWD_LIB_TYPE` | `STATIC` | 可设 `OBJECT`；两种方式对使用方代码零差别 |
| `xhiber_os` 目标 | 必需 | 缺失时 CMake 在配置阶段报错，并提示先 `add_subdirectory(X-HiBer-OS)` |
| `xhiber_ccm` 目标 | 可选 | 工程里有 X-HiBer-CCM 时自动链接（见 1.3 CCM） |

### 1.2 注册变量

C++ 权威接口（默认，`include/xh_swd.hpp`）：

```cpp
#include "xh_swd.hpp"
using XH::SWD::v1::Registry;

Registry::RegisterF32("bal.pitch", &bal.pitch, 1, 0);   /* 只读观测 */
Registry::RegisterF32("bal.kp", &bal.kp, 1, 1);        /* 可写：上位机 set 即改 */
Registry::Register("motor.rpm", motor_rpm, XH_SWD_TYPE_F32, 4, 0);  /* 数组 */
Registry::RegisterU32("sys.tick", &g_tick, 1, 0);
Registry::RegisterI32("enc.raw", &encoder_raw, 1, 0);
```

C 兼容层（`include/xh_swd.h`，转调上面的类；两种语言登记的是同一张表）：

```c
#include "xh_swd.h"

/* 宏（一行一条，C 与 C++ 均可用） */
XH_SWD_REG(bal.pitch);          /* 只读观测，显示名 = "bal.pitch" */
XH_SWD_REG_RW(bal.kp);          /* 可写：上位机 set 即改，用于在线调参 */
XH_SWD_REG_NAMED("yaw.target", imu.yaw_target);   /* 显示名与变量名不同时 */
XH_SWD_REG_ARRAY("motor.rpm", motor_rpm);        /* 数组整体注册 */

/* 函数（需要非 float 类型时） */
XH_SWD_v1_RegisterU32("sys.tick", &g_tick, 1, 0);
XH_SWD_v1_RegisterI32("enc.raw", &encoder_raw, 1, 0);
```

要点：

- **注册时机不限**：任务初始化、`main()` 裸机阶段、甚至 ISR 里都可以。
  临界区用 PRIMASK 原语（`XH_IrqSave`/`XH_IrqRestore`），ISR 安全，
  调度器启动前也能用；
- **同名可重复注册**：后者追加为新条目（不做去重）；
- **表容量** `XH_SWD_MAX_ENTRIES = 96` 条，写满后注册返回 `XH_STATUS_FULL`；
- **写回安全**：只有显式以 writable（`XH_SWD_FLAG_WRITABLE`）注册的条目
  上位机才能写。给"观测用"变量留出写通路前请确认该变量是否真的允许被改。

### 1.3 CCM 放置

两种 CCM 用法都支持（`0x10000000` 地址域，仅 CPU 与 SWD/DAP 可达，DMA 不可达）：

**(a) 表本体放进 CCM**：定义段宏 `XH_SWD_TABLE_SECTION`。在工程 CMake 中：

```cmake
target_compile_definitions(app PRIVATE
    XH_SWD_TABLE_SECTION='__attribute__((section(".ccmdata")))')
```

注意：CCM 段不保证零初始化。本库的静态构造器会主动写入表头
`magic/version/count/seq` 并清零条目区，因此放进无零初始化保证的段也能被
上位机正确识别——不需要手工处理。

**(b) 被注册的变量本身在 CCM**：变量用 X-HiBer-CCM 分配或静态放入 CCM 后，
照常用 `XH::SWD::v1::Registry::Register*`（或 C 层 `XH_SWD_v1_Register*`）
登记即可。SWD/DAP 直接按条目里的 `addr` 访问，CCM 地址域与主 SRAM 对
调试器没有区别。

工程里有 `xhiber_ccm` 目标时，本库 CMake 自动把它链接进来
（`if(TARGET xhiber_ccm)`），便于统一的依赖视图；本库自身不调用 CCM 的任何 API。

### 1.4 固件侧 API 逐函数说明

分层：`xh_swd.hpp` 的 `XH::SWD::v1::Registry`（静态方法类）是权威实现；
`xh_swd.h` 的 `XH_SWD_v1_*` 转调这些方法，仅 `extern "C"` 链接不同
（C ABI 签名稳定，可作跨工具链二进制边界）。返回值均为 `XH_Status`
（`xh_def.h`）：`XH_STATUS_OK(0)` 成功，负值失败。

#### C++：`XH::SWD::v1::Registry::Register`

```cpp
static XH_Status Registry::Register(const char *name, const volatile void *addr,
                                     uint8_t type, uint8_t count, uint8_t flags);
```

登记一个变量。

- `name`：显示名，最长 `XH_SWD_NAME_LEN-1`（超长截断），不得为空；
- `addr`：变量地址（可位于 CCM）；
- `type`：`XH_SWD_TYPE_*`（见下表）；
- `count`：元素个数，数组整体注册时 > 1；
- `flags`：`kFlagWritable`（允许上位机写回）或 0。

| 返回值 | 含义 |
| --- | --- |
| `XH_STATUS_OK` | 登记成功，`seq` 自增 |
| `XH_STATUS_ARG_ERR` | 空名/空地址/`count == 0`/类型码越界 |
| `XH_STATUS_FULL` | 表已满（96 条） |

#### `Registry::RegisterF32` / `RegisterU32` / `RegisterI32`

```cpp
static XH_Status Registry::RegisterF32(const char *name, const volatile float *addr,
                                        uint8_t count, uint8_t writable);
```

便捷注册：类型固定，`writable` 非 0 即置可写标志。语义与
`Registry::Register` 完全一致。

#### `Registry::Version`

```cpp
static const char *Registry::Version();
```

返回版本字符串（CMake 注入，如 `"0.1.0"`），不依赖任何外设，可用于启动日志。

#### C++ 侧类型/常量别名

`Entry`/`Table`（即 `xh_swd_entry_t`/`xh_swd_table_t`），常量 `kMagic`、
`kVersion`、`kMaxEntries`、`kNameLen`、`kFlagWritable`——取值与 `xh_swd.h`
的 ABI 常量一致，只是 C++ 拼写。

#### C 兼容层：`XH_SWD_v1_*`（`xh_swd.h`）

| C 函数 | 转调 |
| --- | --- |
| `XH_SWD_v1_Register(name, addr, type, count, flags)` | `Registry::Register` |
| `XH_SWD_v1_RegisterF32 / RegisterU32 / RegisterI32(name, addr, count, writable)` | 对应类型便捷方法 |
| `XH_SWD_v1_Version(void)` | `Registry::Version` |

签名与语义与上面的类方法逐项一致，仅链接方式不同（`extern "C"`）。

#### 注册宏

| 宏 | 等价调用 |
| --- | --- |
| `XH_SWD_REG(v)` | `XH_SWD_v1_RegisterF32(#v, &v, 1, 0)` |
| `XH_SWD_REG_RW(v)` | `XH_SWD_v1_RegisterF32(#v, &v, 1, 1)` |
| `XH_SWD_REG_NAMED(n, v)` | `XH_SWD_v1_RegisterF32(n, &v, 1, 0)` |
| `XH_SWD_REG_ARRAY(n, v)` | `XH_SWD_v1_RegisterF32(n, v, sizeof(v)/sizeof(v[0]), 0)` |

#### 类型码（ABI 常量，不得改动）

| 码 | 宏 | 主机侧名称 | 字节 |
| --- | --- | --- | --- |
| 1 | `XH_SWD_TYPE_F32` | `f32` | 4 |
| 2 | `XH_SWD_TYPE_I32` | `i32` | 4 |
| 3 | `XH_SWD_TYPE_U32` | `u32` | 4 |
| 4 | `XH_SWD_TYPE_I16` | `i16` | 2 |
| 5 | `XH_SWD_TYPE_U16` | `u16` | 2 |
| 6 | `XH_SWD_TYPE_U8` | `u8` | 1 |
| 7 | `XH_SWD_TYPE_I8` | `i8` | 1 |

> 类型码、`XH_SWD_MAGIC`、`XH_SWD_VERSION`、条目/表结构布局以及符号名
> `g_xh_swd_table` 共同构成与 `host/xh_swd` 的内存契约，**改动任何一项都会
> 破坏上位机工具**。库版本演进请通过命名空间/函数名中的 `_v1_` 段表达。

---

## 第二章 上位机使用者

### 2.1 安装

要求 Python ≥ 3.9，无第三方依赖（ELF 解析与 GDB RSP 客户端均为自带实现）：

```powershell
pip install -e host        # 在仓库根目录执行
xh-swd --help
```

### 2.2 准备调试器

任选一种 GDB server，保持其运行：

```powershell
# ST-Link：
openocd -f interface/stlink.cfg -f target/stm32f4x.cfg -c "gdb_port 3333"
# CMSIS-DAP：
openocd -f interface/cmsis-dap.cfg -f target/stm32f4x.cfg -c "gdb_port 3333"
```

ST-Link GDB server（STM32CubeIDE 自带）或 `pyocd gdbserver` 同样可用，
本工具只连 GDB 端口（默认 `127.0.0.1:3333`）。

### 2.3 命令一览

全局参数：`--elf <固件 ELF>`（必填，用于定位符号 `g_xh_swd_table`）；
`--gdb <host:port>`（省略则离线读 ELF 初始镜像，无硬件时可用）。

#### `list` —— 枚举注册变量

```powershell
xh-swd --elf app.elf --gdb 127.0.0.1:3333 list
xh-swd --elf app.elf --gdb 127.0.0.1:3333 list --filter "bal.*,motor.*"
```

输出示例：

```text
name                 type  count w   addr
bal.pitch            f32   1     -   0x20001040
bal.kp               f32   1     R   0x20001044
motor.rpm            f32   4     -   0x20001060
```

`R` 表示带 `XH_SWD_FLAG_WRITABLE`、可被 `set` 写回。

#### `dump` —— 读一次当前值

```powershell
xh-swd --elf app.elf --gdb 127.0.0.1:3333 dump --filter "bal.*"
xh-swd --elf app.elf --gdb 127.0.0.1:3333 dump --json      # 机读 JSON
```

#### `watch` —— 连续采样输出 CSV

```powershell
xh-swd --elf app.elf --gdb 127.0.0.1:3333 watch --filter "bal.*" --hz 50 --csv bal.csv
xh-swd --elf app.elf --gdb 127.0.0.1:3333 watch --duration 30          # 30 秒后自动停止
```

- 首列为 `t`（秒，从启动起算），随后每列一个 `name[index]`；
- `--hz` 默认 20；`--duration 0`（默认）表示一直采样，`Ctrl+C` 停止；
- `--csv <file>` 写文件，省略则打印到 stdout。

#### `set` —— 在线写回可写条目

```powershell
xh-swd --elf app.elf --gdb 127.0.0.1:3333 set bal.kp 25.0
xh-swd --elf app.elf --gdb 127.0.0.1:3333 set motor.rpm 1200 --index 2
```

- `name` 先按精确名匹配，匹配不到再按 fnmatch 模式；
- 未标记可写的条目拒绝写回（`PermissionError`）；
- 离线模式（无 `--gdb`）只读，写入不会落到目标。

### 2.4 读表协议与一致性检查

内存布局（小端）：

```text
g_xh_swd_table:
  offset 0   uint32  magic   = 0x44525758 ('XWRD')
  offset 4   uint16  version = 1
  offset 6   uint16  count   条目数（≤ 96）
  offset 8   uint32  seq     每次注册自增
  offset 12  条目[count]，每条 32 字节：
             name[24] + addr(4) + type(1) + count(1) + flags(1) + reserved(1)
```

主机工具的读取流程（`Registry.load`）：

1. 读 12 字节表头，校验 `magic`，`version` 不符则按空表处理；
2. 按 `count` 连续读出条目区；
3. 复读表头，比对 `seq` 与 `count`：一致说明快照有效；不一致（读取期间
   固件又注册了条目）则自动重试，最多 3 次；
4. 枚举结果过滤掉 `addr == 0` 或类型码未知的条目。

之后每个条目按 `addr` 与 `type` 决定的大小连续读取；写回则直接写
`addr + index * element_size`。

### 2.5 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `注册表 magic 不匹配` | 固件还没跑到静态初始化（表头未写 magic），或 ELF 与板上固件不是同一版本。复位后重试 / 换正确 ELF |
| `注册表在读取过程中发生变化` | 固件正在持续注册，读取期间 `seq` 一直变；稍后重试，或等注册阶段结束 |
| `找不到变量 xxx` | 名字不对，或该变量没有被注册。先用 `list` 查看全部条目 |
| `set` 报 `未标记为可写` | 该条目注册时没有 writable 标志；确需写回，固件侧改用 `XH_SWD_REG_RW` / writable=1 |
| 离线模式数值全为 0 | 离线读的是 ELF 初始镜像，`.bss` 视为 0；要读实时值必须连 `--gdb` |

### 2.6 测试

host 单元测试为离线合成内存测试，无需硬件：

```powershell
cd host
python -m unittest discover -s tests -v
```
