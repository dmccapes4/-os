cmake_minimum_required(VERSION 3.13)
include($ENV{PICO_SDK_PATH}/pico_sdk_init.cmake)
project(nrf24_wiring_check C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()
add_executable(nrf24_wiring_check main.c)
target_link_libraries(nrf24_wiring_check pico_stdlib hardware_spi)
pico_set_binary_type(nrf24_wiring_check no_flash)
pico_enable_stdio_usb(nrf24_wiring_check 1)
pico_enable_stdio_uart(nrf24_wiring_check 0)
target_compile_definitions(nrf24_wiring_check PRIVATE
    USBD_PRODUCT=\"Herrij_nRF24_RAM_check\"
    PICO_STDIO_USB_ENABLE_RESET_VIA_BAUD_RATE=0
    PICO_STDIO_USB_ENABLE_RESET_VIA_VENDOR_INTERFACE=0)
target_compile_options(nrf24_wiring_check PRIVATE -Wall -Wextra -Werror)
