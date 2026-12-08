/* SPDX-License-Identifier: LGPL-3.0-or-later */
/**
  * @file       xh_swd.h
  * @brief      X-HiBer-Driver-SWDVars —— SWD 在线变量注册表（C ABI 接口）。
  *
  * 定位：上位机（ST-Link / CMSIS-DAP，经 OpenOCD / pyOCD 等 GDB server）通过调试器
  * 直接读写内存，即可枚举并连续抓取固件里注册的变量：
  *   - 每个被注册的变量记录为一条 {name, addr, type, count, flags}；
  *   - 整张表位于固定符号 g_xh_swd_table，开头是 magic/version/count/seq；
  *   - 上位机先读表（一遍），再按 addr 连续读取数值；writable 条目允许写回。
  *
  * 分层（家族标准）：xh_swd.hpp 的 XH::SWD::v1::Registry 是 C++ 权威接口；
  * 本文件的 XH_SWD_v1_* 是浅封装 C 兼容层（转调上述类，C ABI 签名稳定），
  * 并承载两类读者共享的 ABI 常量、类型定义与 XH_SWD_REG 系列注册宏。
  *
  * 接口依赖（X-HiBer-OS，xh_def.h）：
  *   - 状态码 XH_Status（0 = 成功，负值 = 失败原因）；
  *   - 临界区用 XH_IrqSave / XH_IrqRestore（PRIMASK 原语）：ISR 安全，
  *     调度器启动前的裸机阶段同样可用，因此注册可以发生在任何阶段。
  *
  * CCM 兼容：
  *   - 表本体经 XH_SWD_TABLE_SECTION 可整体放进 CCM 数据段；
  *   - 被注册的变量本身也可以位于 CCM（0x10000000 地址域，CPU 与 SWD/DAP
  *     均可直接访问；DMA 不可达）。
  *
  * 该头文件同时可用于 C（C23）与 C++。
  */
#ifndef XH_SWD_H
#define XH_SWD_H

#include "xh_def.h"

#include <stdint.h>

#ifdef __cplusplus
extern "C"
{
#endif

/* ------------------------------------------------------------------------- */
/* ABI 常量：固件与 host/xh_swd（上位机 Python 工具）的内存契约。             */
/* 这些值与结构体布局共同决定主机工具能否解码，一律不得改动。                 */
/* ------------------------------------------------------------------------- */
#define XH_SWD_MAGIC        0x44525758u /* 'XWRD' */
#define XH_SWD_VERSION      1u
#define XH_SWD_MAX_ENTRIES  96u
#define XH_SWD_NAME_LEN     24u

/* 数据类型码（与上位机 xh_swd 工具一一对应，取值不得改动） */
enum
{
    XH_SWD_TYPE_F32 = 1,
    XH_SWD_TYPE_I32 = 2,
    XH_SWD_TYPE_U32 = 3,
    XH_SWD_TYPE_I16 = 4,
    XH_SWD_TYPE_U16 = 5,
    XH_SWD_TYPE_U8 = 6,
    XH_SWD_TYPE_I8 = 7
};

/* 条目属性 */
#define XH_SWD_FLAG_WRITABLE 0x01u /* 上位机允许写回（Debug 调参） */

typedef struct
{
    char name[XH_SWD_NAME_LEN];
    volatile void *addr;
    uint8_t type;
    uint8_t count;
    uint8_t flags;
    uint8_t reserved;
} xh_swd_entry_t;

typedef struct
{
    uint32_t magic;
    uint16_t version;
    uint16_t count;
    uint32_t seq; /* 每次注册自增，上位机用它做一致性检查 */
    xh_swd_entry_t entries[XH_SWD_MAX_ENTRIES];
} xh_swd_table_t;

/* 上位机通过 ELF 符号 g_xh_swd_table 定位这张表（符号名不得改动） */
extern volatile xh_swd_table_t g_xh_swd_table;

/**
  * @brief          表本体的段属性宏。
  *
  * 默认空（表位于普通 .bss）。工程可将其定义为 CCM 数据段，把整张表放进
  * 零等待内存，例如在 CMake 中：
  *   target_compile_definitions(app PRIVATE
  *       XH_SWD_TABLE_SECTION='__attribute__((section(".ccmdata")))')
  *
  * @note CCM 段不保证零初始化。表头由本库的静态构造器主动写入
  *       magic/version，因此放在无零初始化保证的段也能被上位机识别。
  */
#ifndef XH_SWD_TABLE_SECTION
#define XH_SWD_TABLE_SECTION
#endif

/* 版本字符串：CMake 注入 XH_SWD_VERSION_STRING_VALUE；非 CMake 工程用兜底值 */
#ifndef XH_SWD_VERSION_STRING_VALUE
#define XH_SWD_VERSION_STRING_VALUE "0.1.0"
#endif

/**
  * @brief          注册一个变量（可重复注册同名变量，后者追加）。
  * @param[in]      name   显示名，最长 XH_SWD_NAME_LEN-1
  * @param[in]      addr   变量地址（可位于 CCM）
  * @param[in]      type   XH_SWD_TYPE_*
  * @param[in]      count  元素个数（数组时 > 1）
  * @param[in]      flags  XH_SWD_FLAG_*
  * @retval         XH_STATUS_OK        成功
  * @retval         XH_STATUS_ARG_ERR   参数非法（空名/空地址/count==0/类型越界）
  * @retval         XH_STATUS_FULL      表已满（XH_SWD_MAX_ENTRIES 条）
  * @note           ISR 与任务上下文、调度器启动前均可调用（PRIMASK 临界区）。
  */
XH_Status XH_SWD_v1_Register(const char *name, const volatile void *addr, uint8_t type,
                             uint8_t count, uint8_t flags);

/* 便捷函数：类型已定，writable 非 0 时置 XH_SWD_FLAG_WRITABLE */
XH_Status XH_SWD_v1_RegisterF32(const char *name, const volatile float *addr, uint8_t count,
                                uint8_t writable);
XH_Status XH_SWD_v1_RegisterU32(const char *name, const volatile uint32_t *addr, uint8_t count,
                                uint8_t writable);
XH_Status XH_SWD_v1_RegisterI32(const char *name, const volatile int32_t *addr, uint8_t count,
                                uint8_t writable);

/** @brief 版本字符串（形如 "0.1.0"，来自 CMake 注入的 XH_SWD_VERSION_STRING_VALUE）。 */
const char *XH_SWD_v1_Version(void);

/* 注册宏：用变量名做显示名 */
#define XH_SWD_REG(v)          XH_SWD_v1_RegisterF32(#v, (const volatile float *)&(v), 1, 0)
#define XH_SWD_REG_RW(v)       XH_SWD_v1_RegisterF32(#v, (const volatile float *)&(v), 1, 1)
#define XH_SWD_REG_NAMED(n, v) XH_SWD_v1_RegisterF32((n), (const volatile float *)&(v), 1, 0)
#define XH_SWD_REG_ARRAY(n, v)                                                       \
    XH_SWD_v1_RegisterF32((n), (const volatile float *)(v),                          \
                          (uint8_t)(sizeof(v) / sizeof((v)[0])), 0)

#ifdef __cplusplus
}
#endif

#endif /* XH_SWD_H */
