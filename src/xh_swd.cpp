/* SPDX-License-Identifier: LGPL-3.0-or-later */
/**
  * @file       xh_swd.cpp
  * @brief      X-HiBer-Driver-SWDVars 固件侧实现。
  *
  * 表本体 g_xh_swd_table 默认位于 RAM（.bss）；经 XH_SWD_TABLE_SECTION 可整体
  * 放进 CCM 数据段（CCM 段不保证零初始化，表头 magic/version 由静态构造器主动
  * 写入，兼容该情形）。
  *
  * 注册过程用 X-HiBer-OS 的 XH_IrqSave / XH_IrqRestore（PRIMASK 原语）保护：
  * ISR 安全，调度器启动前的裸机阶段同样可用。
  *
  * 上位机通过调试器读取 g_xh_swd_table 对应的内存即可枚举全部变量。
  */
#include "xh_swd.h"

#include <cstring>

XH_SWD_TABLE_SECTION volatile xh_swd_table_t g_xh_swd_table;

namespace
{
struct SwdTableInit
{
    SwdTableInit()
    {
        g_xh_swd_table.magic = XH_SWD_MAGIC;
        g_xh_swd_table.version = XH_SWD_VERSION;
        g_xh_swd_table.count = 0U;
        g_xh_swd_table.seq = 0U;
        std::memset(const_cast<xh_swd_entry_t *>(g_xh_swd_table.entries), 0,
                    sizeof(g_xh_swd_table.entries));
    }
};

/// 启动期初始化表头，保证调度器启动前（含表在 CCM、无零初始化时）上位机也能识别这张表
SwdTableInit g_swd_table_init;
}  // namespace

extern "C" XH_Status XH_SWD_v1_Register(const char *name, const volatile void *addr, uint8_t type,
                                        uint8_t count, uint8_t flags)
{
    if ((name == nullptr) || (name[0] == '\0') || (addr == nullptr) || (count == 0U) ||
        (type < XH_SWD_TYPE_F32) || (type > XH_SWD_TYPE_I8))
    {
        return XH_STATUS_ARG_ERR;
    }

    const uint32_t token = XH_IrqSave();
    const uint16_t index = g_xh_swd_table.count;
    if (index >= XH_SWD_MAX_ENTRIES)
    {
        XH_IrqRestore(token);
        return XH_STATUS_FULL;
    }

    xh_swd_entry_t *entry = const_cast<xh_swd_entry_t *>(&g_xh_swd_table.entries[index]);
    std::memset(entry, 0, sizeof(*entry));
    std::strncpy(entry->name, name, XH_SWD_NAME_LEN - 1U);
    entry->addr = const_cast<volatile void *>(addr);
    entry->type = type;
    entry->count = count;
    entry->flags = flags;

    g_xh_swd_table.count = static_cast<uint16_t>(index + 1U);
    g_xh_swd_table.seq++;

    XH_IrqRestore(token);
    return XH_STATUS_OK;
}

extern "C" XH_Status XH_SWD_v1_RegisterF32(const char *name, const volatile float *addr,
                                           uint8_t count, uint8_t writable)
{
    return XH_SWD_v1_Register(name, addr, XH_SWD_TYPE_F32, count,
                              writable ? (uint8_t)XH_SWD_FLAG_WRITABLE : (uint8_t)0U);
}

extern "C" XH_Status XH_SWD_v1_RegisterU32(const char *name, const volatile uint32_t *addr,
                                           uint8_t count, uint8_t writable)
{
    return XH_SWD_v1_Register(name, addr, XH_SWD_TYPE_U32, count,
                              writable ? (uint8_t)XH_SWD_FLAG_WRITABLE : (uint8_t)0U);
}

extern "C" XH_Status XH_SWD_v1_RegisterI32(const char *name, const volatile int32_t *addr,
                                           uint8_t count, uint8_t writable)
{
    return XH_SWD_v1_Register(name, addr, XH_SWD_TYPE_I32, count,
                              writable ? (uint8_t)XH_SWD_FLAG_WRITABLE : (uint8_t)0U);
}

extern "C" const char *XH_SWD_v1_Version(void)
{
    return XH_SWD_VERSION_STRING_VALUE;
}
