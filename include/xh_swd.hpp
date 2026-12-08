/* SPDX-License-Identifier: LGPL-3.0-or-later */
/**
  * @file    xh_swd.hpp
  * @brief   X-HiBer-Driver-SWDVars 的权威接口（C++）。
  *
  * 这是**默认接口**：C++ 用户与其余 X-HiBer 库直接用 XH::SWD::v1::Registry
  * 的静态方法注册变量；`xh_swd.h` 里的 `XH_SWD_v1_*` 是浅封装 C 兼容层
  * （C ABI 签名不变），转调这些方法。`XH_SWD_REG*` 系列宏两侧通用。
  *
  * 约定：无虚函数、无异常、无 RTTI、无动态分配；注册表是全局单表
  * （ELF 符号 g_xh_swd_table），Registry 为无状态的静态方法集合，不持实例。
  *
  * 用法：
  * @code
  *   XH::SWD::v1::Registry::RegisterF32("bal.pitch", &pitch, 1, 0);
  *   XH::SWD::v1::Registry::RegisterF32("bal.kp", &kp, 1, 1);   // 可写，在线调参
  * @endcode
  *
  * 注册可在 ISR、任务与调度器启动前的裸机阶段调用（PRIMASK 临界区）。
  */
#ifndef XH_SWD_HPP
#define XH_SWD_HPP

#include "xh_swd.h"

namespace XH {
namespace SWD {
/** @brief 当前默认 API 版本；将来加 v2 时把 inline 从 v1 换成 v2 即可切换默认版本。 */
inline namespace v1 {

/* 类型别名（布局与 xh_swd.h 完全一致，属于固件/主机内存契约） */
using Entry = xh_swd_entry_t;
using Table = xh_swd_table_t;

/* 常量别名（取值与 xh_swd.h 的 ABI 常量一致，不得改动） */
constexpr uint32_t kMagic = XH_SWD_MAGIC;                ///< 'XWRD'
constexpr uint32_t kVersion = XH_SWD_VERSION;            ///< 表协议版本
constexpr uint32_t kMaxEntries = XH_SWD_MAX_ENTRIES;    ///< 表容量（条）
constexpr uint32_t kNameLen = XH_SWD_NAME_LEN;          ///< 显示名缓冲长度
constexpr uint8_t kFlagWritable = XH_SWD_FLAG_WRITABLE;  ///< 可写标志位

/**
 * @brief 全局注册表（静态方法集合）。
 *
 * 注册的变量记录为一条 {name, addr, type, count, flags}；同名可重复注册
 * （追加）。表满返回 XH_STATUS_FULL，参数非法返回 XH_STATUS_ARG_ERR。
 * 被注册变量的地址可位于 CCM（0x10000000 域，SWD/DAP 直达）。
 */
class Registry {
 public:
  /** @brief 登记一个变量（type 取 XH_SWD_TYPE_*，flags 可置 kFlagWritable）。 */
  static XH_Status Register(const char *name, const volatile void *addr, uint8_t type,
                            uint8_t count, uint8_t flags);

  /** @brief float 便捷注册；writable 非 0 即置可写。 */
  static XH_Status RegisterF32(const char *name, const volatile float *addr, uint8_t count,
                               uint8_t writable);

  /** @brief uint32_t 便捷注册；writable 非 0 即置可写。 */
  static XH_Status RegisterU32(const char *name, const volatile uint32_t *addr, uint8_t count,
                               uint8_t writable);

  /** @brief int32_t 便捷注册；writable 非 0 即置可写。 */
  static XH_Status RegisterI32(const char *name, const volatile int32_t *addr, uint8_t count,
                               uint8_t writable);

  /** @brief 版本字符串（如 "0.1.0"），不依赖外设，可用于启动日志。 */
  static const char *Version();
};

}  // namespace v1
}  // namespace SWD
}  // namespace XH

#endif /* XH_SWD_HPP */
