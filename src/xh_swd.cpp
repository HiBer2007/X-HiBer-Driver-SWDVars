/**
  * @file       xh_swd.cpp
  * @brief      SWD 变量注册表实现（C++）
  *
  * 表本身放在 RAM（g_xh_swd_table，位于 .bss），启动期由静态构造写入 magic/version。
  * 注册过程用 FreeRTOS 临界区保护，允许在任务初始化阶段动态追加。
  * 上位机通过调试器读取该符号对应的内存即可枚举全部变量。
  */
#include "xh_swd.h"

#include <cstring>

#include "FreeRTOS.h"
#include "task.h"

#include "libxr_def.hpp"

volatile xh_swd_table_t g_xh_swd_table;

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
        std::memset(const_cast<xh_swd_entry_t*>(g_xh_swd_table.entries), 0,
                    sizeof(g_xh_swd_table.entries));
    }
};

/// 启动期初始化 magic/version，保证调度器启动前上位机也能识别这张表
SwdTableInit g_swd_table_init;
}  // namespace

extern "C" int xh_swd_register(const char* name, const volatile void* addr, uint8_t type,
                               uint8_t count, uint8_t flags)
{
    if ((name == nullptr) || (name[0] == '\0') || (addr == nullptr) || (count == 0U) ||
        (type < XH_SWD_TYPE_F32) || (type > XH_SWD_TYPE_I8))
    {
        return static_cast<int>(LibXR::ErrorCode::ARG_ERR);
    }

    taskENTER_CRITICAL();
    const uint16_t index = g_xh_swd_table.count;
    if (index >= XH_SWD_MAX_ENTRIES)
    {
        taskEXIT_CRITICAL();
        return static_cast<int>(LibXR::ErrorCode::FULL);
    }

    xh_swd_entry_t* entry = const_cast<xh_swd_entry_t*>(&g_xh_swd_table.entries[index]);
    std::memset(entry, 0, sizeof(*entry));
    std::strncpy(entry->name, name, XH_SWD_NAME_LEN - 1U);
    entry->addr = const_cast<volatile void*>(addr);
    entry->type = type;
    entry->count = count;
    entry->flags = flags;

    g_xh_swd_table.count = static_cast<uint16_t>(index + 1U);
    g_xh_swd_table.seq++;

    taskEXIT_CRITICAL();
    return static_cast<int>(LibXR::ErrorCode::OK);
}

extern "C" int xh_swd_register_f32(const char* name, const volatile float* addr, uint8_t count,
                                   uint8_t writable)
{
    return xh_swd_register(name, addr, XH_SWD_TYPE_F32, count,
                           writable ? (uint8_t)XH_SWD_FLAG_WRITABLE : (uint8_t)0U);
}

extern "C" int xh_swd_register_u32(const char* name, const volatile uint32_t* addr, uint8_t count,
                                   uint8_t writable)
{
    return xh_swd_register(name, addr, XH_SWD_TYPE_U32, count,
                           writable ? (uint8_t)XH_SWD_FLAG_WRITABLE : (uint8_t)0U);
}

extern "C" int xh_swd_register_i32(const char* name, const volatile int32_t* addr, uint8_t count,
                                   uint8_t writable)
{
    return xh_swd_register(name, addr, XH_SWD_TYPE_I32, count,
                           writable ? (uint8_t)XH_SWD_FLAG_WRITABLE : (uint8_t)0U);
}
