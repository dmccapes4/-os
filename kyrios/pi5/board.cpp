#include <circle/actled.h>
#include <circle/bcmpropertytags.h>
#include <circle/bcmrandom.h>
#include <circle/cputhrottle.h>
#include <circle/devicenameservice.h>
#include <circle/exceptionhandler.h>
#include <circle/gpiopin.h>
#include <circle/input/keyboardbuffer.h>
#include <circle/interrupt.h>
#include <circle/koptions.h>
#include <circle/logger.h>
#include <circle/net/in.h>
#include <circle/net/mdnspublisher.h>
#include <circle/net/mdnsdaemon.h>
#include <circle/net/netsubsystem.h>
#include <circle/net/socket.h>
#include <circle/sched/scheduler.h>
#include <circle/screen.h>
#include <circle/serial.h>
#include <circle/startup.h>
#include <circle/timer.h>
#include <circle/usb/usbhcidevice.h>
#include <circle/usb/usbkeyboard.h>
#include <SDCard/emmc.h>
#include <fatfs/ff.h>
#include <nvme/nvme.h>
#ifdef KYRIOS_WIFI
#include <wlan/bcm4343.h>
#include <wlan/hostap/wpa_supplicant/wpasupplicant.h>
#endif
#include "ssh_console.h"
#include "link_local.h"
extern "C" {
#include "../system/kyrios.h"
#include "../kernel/diag.h"
}

namespace {
static_assert(KYRIOS_SSH_RX_FRAME >= FRAME_BUFFER_SIZE, "TCP receive buffer must hold a Circle frame");
constexpr unsigned GraphBytes = 32 * 1024 * 1024;
constexpr unsigned MaxSessions = 6;
unsigned sessions;
CKeyboardBuffer *keys;
CScreenDevice *display;
CSerialDevice *serial;
CUSBHCIDevice *usb;
CCPUThrottle *thermal;
u8 *graph;
bool usb_ready;
bool serial_ready;
bool listening;
#ifdef KYRIOS_WIFI
constexpr char network_name[] = "Wi-Fi";
#else
constexpr char network_name[] = "Ethernet";
#endif
const CmDNSDaemon *responder;

enum class NvmeState { Idle, Probing, Ready, Failed };
NvmeState nvme_state = NvmeState::Idle;
CNVMeDevice *nvme;

// A probe can wait for the controller. Keep it outside graph command
// execution, which captures replies without yielding to another session.
class NvmeProbe final : public CTask {
    void Run() override {
        nvme = new CNVMeDevice(CInterruptSystem::Get());
        nvme_state = nvme && nvme->Initialize() ? NvmeState::Ready : NvmeState::Failed;
    }
};


unsigned read_file(const char *name, u8 *buf, unsigned capacity) {
    FIL file;
    if (f_open(&file, name, FA_READ) != FR_OK) return 0;
    unsigned size = 0;
    if (f_size(&file) < capacity && f_read(&file, buf, capacity - 1, &size) != FR_OK)
        size = 0;
    f_close(&file);
    buf[size] = 0;
    return size;
}

int socket_read(void *ctx, void *buf, unsigned n) {
    return static_cast<CSocket *>(ctx)->Receive(buf, n, 0);
}
int socket_write(void *ctx, const void *buf, unsigned n) {
    return static_cast<CSocket *>(ctx)->Send(buf, n, 0);
}

class Session final : public CTask {
    CSocket *socket;
public:
    explicit Session(CSocket *client) : CTask(128 * 1024), socket(client) { ++sessions; }
    void Run() override {
        ssh_transport transport = {socket, socket_read, socket_write};
        kyrios_ssh_session(&transport);
        delete socket;
        --sessions;
    }
};

class Discovery final : public CTask {
    CNetSubSystem &net;
public:
    explicit Discovery(CNetSubSystem &network) : net(network) {}
    void Run() override {
        auto *publisher = new CmDNSPublisher(&net);
        responder = CmDNSDaemon::Get();
        CIPAddress last;
        for (;;) {
            if (ethernet_address_ready(net)) {
                const auto &ip = *net.GetConfig()->GetIPAddress();
                if (!last.IsSet() || last != ip) {
                    if (last.IsSet()) publisher->UnpublishService("kyrios");
                    if (publisher->PublishService("kyrios", "_ssh._tcp", 22)) {
                        last.Set(ip);
                        board_eth_report();
                        kyrios_redraw_prompt();
                    }
                }
            }
            CScheduler::Get()->MsSleep(500);
        }
    }
};

class SshListener final : public CTask {
    CNetSubSystem &net;
    CEMMCDevice &sd;
public:
    SshListener(CNetSubSystem &network, CEMMCDevice &card) : CTask(128 * 1024), net(network), sd(card) {}
    void Run() override {
        static FATFS fs;
        if (!sd.Initialize() || f_mount(&fs, "SD:", 1) != FR_OK) {
            con_puts("\nSSH: could not read the SD boot partition.\n");
            return;
        }
        u8 host[2048], bench[1024];
        unsigned hs = read_file("SD:/kyrios-ssh/host.der", host, sizeof host);
        unsigned bs = read_file("SD:/kyrios-ssh/bench.pub", bench, sizeof bench);
        bool ready = hs && kyrios_ssh_init(host, hs, bench, bs);
        for (volatile u8 *p = host; p < host + sizeof host; ++p) *p = 0;
#ifndef KYRIOS_WIFI
        f_mount(nullptr, "SD:", 0);
#endif
        if (!ready) { con_puts("\nSSH: could not load the staged SSH keys.\n"); return; }
#ifdef KYRIOS_WIFI
        static CBcm4343Device radio("SD:/firmware/");
        static CWPASupplicant supplicant("SD:/wpa_supplicant.conf");
        if (!radio.Initialize()) { con_puts("\nWi-Fi radio initialization failed.\n"); return; }
        if (!net.Initialize(FALSE)) { con_puts("\nWi-Fi network initialization failed.\n"); return; }
        if (!supplicant.Initialize()) { con_puts("\nWi-Fi supplicant initialization failed.\n"); return; }
        con_puts("\nWi-Fi waiting for association and DHCP.\n");
#else
        if (!net.Initialize(FALSE)) { con_puts("\nSSH: Ethernet initialization failed.\n"); return; }
        start_link_local(net);
        con_puts("\nEthernet waiting for link. DHCP or direct cable supported.\n");
#endif
        kyrios_redraw_prompt();
        while (!ethernet_address_ready(net)) CScheduler::Get()->MsSleep(100);
        CSocket listener(&net, IPPROTO_TCP);
        if (listener.Bind(22) != 0 || listener.Listen() != 0) {
            con_puts("\nSSH: TCP port 22 failed to open.\n");
            return;
        }
        listening = true;
        board_eth_report();
        kyrios_redraw_prompt();
        new Discovery(net);
        for (;;) {
            CIPAddress peer;
            u16 port;
            CSocket *client = listener.Accept(&peer, &port);
            if (!client) { CScheduler::Get()->MsSleep(20); continue; }
            if (sessions >= MaxSessions) {
                delete client;
                continue;
            }
            new Session(client);
        }
    }
};

void keyboard_removed(CDevice *, void *) {
    delete keys;
    keys = nullptr;
}
void poll_keyboard() {
    if (!usb_ready) return;
    usb->UpdatePlugAndPlay();
    if (!keys) {
        auto *device = static_cast<CUSBKeyboardDevice *>(CDeviceNameService::Get()->GetDevice("ukbd1", FALSE));
        if (device) {
            device->RegisterRemovedHandler(keyboard_removed);
            keys = new CKeyboardBuffer(device);
            con_puts("\nUSB keyboard ready.\n");
            kyrios_redraw_prompt();
        }
    }
}
} // namespace

extern "C" void kyrios_display_write(const char *p, size_t n) {
    if (display) display->Write(p, n);
    if (serial_ready) serial->Write(p, n);
}
extern "C" int kyrios_random_seed(unsigned char *p, unsigned n) {
    CBcmRandomNumberGenerator hardware;
    while (n) {
        u32 value = hardware.GetNumber();
        for (unsigned i = 0; i < sizeof value && n; ++i, --n) {
            *p++ = static_cast<u8>(value);
            value >>= 8;
        }
    }
    return 0;
}
extern "C" int con_getc() {
    u8 c;
    poll_keyboard();
    if (keys && keys->Read(&c, 1) == 1) return c;
    if (serial_ready && serial->Read(&c, 1) == 1) return c;
    return -1;
}
extern "C" u64 board_counter() { return CTimer::GetClockTicks64(); }
extern "C" u64 board_counter_hz() { return CLOCKHZ; }
extern "C" u8 *board_memory(u64 *n) { *n = graph ? GraphBytes : 0; return graph; }
extern "C" void board_pin_write(int pin, int value) {
    CGPIOPin output(pin, GPIOModeOutput);
    output.Write(value != 0);
}
extern "C" void board_eth_report() {
    auto *net = CNetSubSystem::Get();
    if (!listening || !ethernet_address_ready(*net)) {
        con_puts(network_name);
        con_puts(" waiting for an address or SSH startup.\n");
        return;
    }
    CString ip;
    net->GetConfig()->GetIPAddress()->Format(&ip);
    con_putc('\n');
    con_puts(network_name);
    con_puts(" connected\nSSH: ssh ");
    con_puts(ip.c_str());
    if (responder && responder->IsRunning()) {
        con_puts("  or ssh ");
        con_puts(responder->GetHostname().c_str());
        con_puts(".local");
    }
    con_putc('\n');
}
extern "C" void board_eth_poll() { CScheduler::Get()->Yield(); }
extern "C" const char *board_nvme_probe(const char **model, u64 *bytes) {
    if (nvme_state == NvmeState::Idle) {
        nvme_state = NvmeState::Probing;
        new NvmeProbe;
    }
    if (nvme_state == NvmeState::Probing)
        return "NVMe probe in progress. Repeat 7038 nvme for the result.";
    if (nvme_state == NvmeState::Failed)
        return "NVMe initialization failed. See the local controller log.";
    *model = nvme->GetProperty(CDevice::PropertyProduct);
    *bytes = nvme->GetSize();
    return nullptr;
}
extern "C" s64 board_temperature_mC() {
    CBcmPropertyTags tags;
    TPropertyTagTemperature reading = {};
    reading.nTemperatureId = TEMPERATURE_ID;
    if (!tags.GetTag(PROPTAG_GET_TEMPERATURE, &reading, sizeof reading, 4) ||
        !reading.nValue) return -1;
    return reading.nValue;
}
extern "C" void board_idle() {
    if (thermal) thermal->Update();
    CScheduler::Get()->MsSleep(1);
}
extern "C" void board_hdmi_terminal() {}
extern "C" void board_stop() { halt(); }
extern "C" void diag_sink_write(unsigned sinks, const char *s, u64 n) {
    if (sinks & DIAG_SINK_HDMI && display) display->Write(s, n);
    if (sinks & DIAG_SINK_UART_DEBUG && serial_ready) serial->Write(s, n);
}
extern "C" void diag_sink_putc(unsigned sinks, char c) { diag_sink_write(sinks, &c, 1); }
extern "C" void diag_hdmi_clear() { if (display) display->Write("\033[H\033[J", 6); }

int main() {
    CActLED led;
    CKernelOptions options;
    CDeviceNameService devices;
    CScreenDevice screen(options.GetWidth(), options.GetHeight());
    CSerialDevice uart;
    CExceptionHandler exceptions;
    CInterruptSystem interrupts;
    CTimer timer(&interrupts);
    CLogger logger(LogNotice, &timer);
    CUSBHCIDevice controller(&interrupts, &timer, TRUE);
    CScheduler scheduler;
#ifdef KYRIOS_WIFI
    CNetSubSystem net(nullptr, nullptr, nullptr, nullptr, "kyrios", NetDeviceTypeWLAN);
#else
    CNetSubSystem net(nullptr, nullptr, nullptr, nullptr, "kyrios");
#endif
    CEMMCDevice sd(&interrupts, &timer, &led);
    if (screen.Initialize()) display = &screen;
    serial = &uart;
    serial_ready = uart.Initialize(115200);
    logger.Initialize(display ? static_cast<CDevice *>(display) : static_cast<CDevice *>(&uart));
    con_puts("\nkyrios standalone | Raspberry Pi 5\n");
    if (!interrupts.Initialize() || !timer.Initialize()) {
        con_puts("Interrupt or timer initialization failed.\n");
        halt();
    }
    CCPUThrottle cooling(CPUSpeedLow);
    thermal = &cooling;
    usb = &controller;
    usb_ready = controller.Initialize();
    if (!usb_ready) con_puts("USB host initialization failed.\n");
    graph = new u8[GraphBytes];
    if (!kyrios_init()) { con_puts("Graph initialization failed.\n"); halt(); }
    kyrios_open_console();
    new SshListener(net, sd);
    for (;;) kyrios_turn();
}
