cmake_minimum_required(VERSION 3.22)
project(xr_swd_vars LANGUAGES C CXX)

# 固件侧：SWD 变量注册表（依赖上层提供 FreeRTOS 头文件与 libxr）
add_library(xr_swd_vars STATIC src/xr_swd.cpp)
target_include_directories(xr_swd_vars PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

# 上层可额外链接：
#   target_link_libraries(xr_swd_vars PUBLIC br_includes xr)