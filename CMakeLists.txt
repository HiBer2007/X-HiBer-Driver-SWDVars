# -----------------------------------------------------------------------------
# X-HiBer-Driver-SWDVars
#
# SWD 在线变量注册表：固件把关心的变量登记进符号 g_xh_swd_table，
# 上位机经 SWD 调试器（ST-Link / CMSIS-DAP，OpenOCD / pyOCD 等 GDB server）
# 直接枚举、连续读取、并可写回标记为 writable 的条目（在线调参）。
#
# 模块：
#   xhiber_swd    固件侧注册表（C/C++ 接口，头文件 xh_swd.h）
#   host/         上位机 Python 包 xh-swd（不参与本构建，pip 单独安装）
#
# 依赖：X-HiBer-OS 的 xh_def.h（XH_Status 状态码、XH_IrqSave/XH_IrqRestore
#       PRIMASK 临界区原语）——必须先 add_subdirectory(X-HiBer-OS)。
# 可选：X-HiBer-CCM（xhiber_ccm 目标）。本库不调用其 API，但表本体
#       （XH_SWD_TABLE_SECTION）与被注册变量均可位于 CCM 地址域。
#
# 用法：
#   add_subdirectory(submodules/X-HiBer-OS)               # 先加 OS
#   add_subdirectory(submodules/X-HiBer-Driver-SWDVars)
#   target_link_libraries(app PRIVATE xhiber_swd)         # 别名 XH::swd
# -----------------------------------------------------------------------------
cmake_minimum_required(VERSION 3.20)

project(X-HiBer-Driver-SWDVars VERSION 0.1.0 LANGUAGES C CXX)

# 库类型：STATIC（默认）或 OBJECT；两种方式对使用方代码零差别
set(XH_SWD_LIB_TYPE "STATIC" CACHE STRING "X-HiBer-Driver-SWDVars library type: STATIC or OBJECT")
set_property(CACHE XH_SWD_LIB_TYPE PROPERTY STRINGS STATIC OBJECT)

set(XH_SWD_C_STANDARD 23)
set(XH_SWD_CXX_STANDARD 17)

if(NOT XH_SWD_LIB_TYPE MATCHES "^(STATIC|OBJECT)$")
    message(FATAL_ERROR "X-HiBer-Driver-SWDVars: XH_SWD_LIB_TYPE must be STATIC or OBJECT")
endif()

add_library(xhiber_swd ${XH_SWD_LIB_TYPE}
    ${CMAKE_CURRENT_SOURCE_DIR}/src/xh_swd.cpp
)
add_library(XH::swd ALIAS xhiber_swd)

target_include_directories(xhiber_swd PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
)

set_target_properties(xhiber_swd PROPERTIES
    C_STANDARD ${XH_SWD_C_STANDARD}
    C_STANDARD_REQUIRED ON
    CXX_STANDARD ${XH_SWD_CXX_STANDARD}
    CXX_STANDARD_REQUIRED ON
    POSITION_INDEPENDENT_CODE OFF
)

target_compile_definitions(xhiber_swd PUBLIC
    XH_SWD_VERSION_STRING_VALUE="${PROJECT_VERSION}"
)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(xhiber_swd PRIVATE -Wall -Wextra)
endif()

# 依赖：xh_def.h 来自 X-HiBer-OS（状态码 + 临界区原语），无它则无法编译
if(TARGET xhiber_os)
    target_link_libraries(xhiber_swd PUBLIC xhiber_os)
else()
    message(FATAL_ERROR
        "X-HiBer-Driver-SWDVars: 找不到 CMake 目标 'xhiber_os'。\n"
        "  本库依赖 X-HiBer-OS 的 xh_def.h（XH_Status 状态码与 XH_IrqSave/XH_IrqRestore\n"
        "  临界区原语），必须先把它加进构建，再引入本库：\n"
        "    add_subdirectory(submodules/X-HiBer-OS)\n"
        "    add_subdirectory(submodules/X-HiBer-Driver-SWDVars)\n"
        "  （或用 XH::swd / xhiber_swd 之外的自定义目标名时，先确认 OS 目标已存在。）")
endif()

# 可选 CCM 兼容：工程里有 X-HiBer-CCM 时链接它。
# 说明：本库不使用 CCM 分配 API，链接仅表达兼容姿态——表本体（经
# XH_SWD_TABLE_SECTION 放入 CCM 数据段）与被注册的变量本身都可以位于
# CCM 地址域（0x10000000，仅 CPU 与 SWD/DAP 可达，DMA 不可达），
# SWD/DAP 可直接读取/写回，无需任何额外处理。
if(TARGET xhiber_ccm)
    target_link_libraries(xhiber_swd PUBLIC xhiber_ccm)
    message(STATUS "X-HiBer-Driver-SWDVars: xhiber_ccm detected, linked (CCM placement supported)")
endif()

message(STATUS "X-HiBer-Driver-SWDVars: type = ${XH_SWD_LIB_TYPE}")
