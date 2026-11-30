/**
  * @file       xh_swd.h
  * @brief      SWD 在线变量注册表：上位机（ST-Link / DAP / OpenOCD / pyOCD）
  *             通过调试器直接读写内存即可枚举并连续抓取这些变量。
  *
  * 原理：
  *   - 固件里每个被注册的变量记录为一条 {name, addr, type, count, flags}；
  *   - 整张表位于固定符号 g_xh_swd_table，开头有 magic/version/count/seq；
  *   - 上位机先读表（一遍），再按 addr 连续读取数值；writable 的条目允许写回。
  *
  * 该头文件同时可用于 C 与 C++。
  */
#ifndef XH_SWD_H
#define XH_SWD_H

#include <stdint.h>

#ifdef __cplusplus
extern "C"
{
#endif

#define XH_SWD_MAGIC        0x44525758u /* 'XWRD' */
#define XH_SWD_VERSION      1u
#define XH_SWD_MAX_ENTRIES  96u
#define XH_SWD_NAME_LEN     24u

/* 数据类型（与上位机 xh_swd 工具一一对应） */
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

/* 上位机通过 ELF 符号 g_xh_swd_table 定位这张表 */
extern volatile xh_swd_table_t g_xh_swd_table;

/**
  * @brief          注册一个变量（可重复注册同名变量，后者追加）
  * @param[in]      name   显示名，最长 XH_SWD_NAME_LEN-1
  * @param[in]      addr   变量地址
  * @param[in]      type   XH_SWD_TYPE_*
  * @param[in]      count  元素个数（数组时 > 1）
  * @param[in]      flags  XH_SWD_FLAG_*
  * @retval         0 = 成功，负值 = 失败（表满 / 参数非法）
  */
int xh_swd_register(const char *name, const volatile void *addr, uint8_t type, uint8_t count,
                    uint8_t flags);

/* 便捷函数 */
int xh_swd_register_f32(const char *name, const volatile float *addr, uint8_t count,
                        uint8_t writable);
int xh_swd_register_u32(const char *name, const volatile uint32_t *addr, uint8_t count,
                        uint8_t writable);
int xh_swd_register_i32(const char *name, const volatile int32_t *addr, uint8_t count,
                        uint8_t writable);

/* 注册宏：用变量名做显示名 */
#define XH_SWD_REG(v)            xh_swd_register_f32(#v, (const volatile float *)&(v), 1, 0)
#define XH_SWD_REG_RW(v)         xh_swd_register_f32(#v, (const volatile float *)&(v), 1, 1)
#define XH_SWD_REG_NAMED(n, v)   xh_swd_register_f32((n), (const volatile float *)&(v), 1, 0)
#define XH_SWD_REG_ARRAY(n, v)                                                       \
    xh_swd_register_f32((n), (const volatile float *)(v),                             \
                        (uint8_t)(sizeof(v) / sizeof((v)[0])), 0)

#ifdef __cplusplus
}
#endif

#endif
