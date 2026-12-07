cmake_minimum_required(VERSION 3.20)

set(PICO_BOARD pico2_w)
set(PICO_CXX_DISABLE_ALLOCATION_OVERRIDES 1)
include("$ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake")

project(pico2w_meter C CXX ASM)
add_library(pico_cxx_options INTERFACE)
add_library(pico_cxx_options_headers INTERFACE)
pico_sdk_init()

add_executable(pico2w_meter
    main.c
    meter.c
    rosc_clocks.c
    ble_clock.c
    picolibc_runtime.c
)
set_target_properties(pico2w_meter PROPERTIES LINKER_LANGUAGE C)

pico_btstack_make_gatt_header(pico2w_meter PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/pico_meter_gatt.gatt"
)

target_include_directories(pico2w_meter PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}"
)

target_compile_options(pico2w_meter PRIVATE
    -include "${CMAKE_CURRENT_SOURCE_DIR}/picolibc_compat.h"
)

target_link_options(pico2w_meter PRIVATE
    -nostartfiles
    -Wl,--wrap=__libc_init_array
)

target_link_libraries(pico2w_meter PRIVATE
    hardware_adc
    pico_stdlib
    pico_cyw43_arch_none
    pico_btstack_ble
    pico_btstack_cyw43
)

pico_enable_stdio_usb(pico2w_meter 0)
pico_enable_stdio_uart(pico2w_meter 1)

pico_add_extra_outputs(pico2w_meter)
