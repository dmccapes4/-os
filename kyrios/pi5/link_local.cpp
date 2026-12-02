/* IPv4 link-local fallback for a direct Ethernet cable. DHCP keeps running.
 * Probes and announcements follow RFC 3927 sections 2.2 through 2.5. */
#include "link_local.h"
#include <circle/bcmrandom.h>
#include <circle/net/in.h>
#include <circle/net/linklayer.h>
#include <circle/net/netsubsystem.h>
#include <circle/sched/scheduler.h>
#include <circle/util.h>

namespace {
enum class AddressState { Idle, Probing, Claimed };
AddressState state;
const u8 *mac;
u8 candidate[4];
bool conflict;
constexpr u8 zero_ip[4] = {};
constexpr u8 mask[4] = {255, 255, 0, 0};

struct ArpFrame {
    TEthernetHeader ethernet;
    u16 hardware, protocol;
    u8 hardware_size, protocol_size;
    u16 operation;
    u8 sender_mac[6], sender_ip[4], target_mac[6], target_ip[4];
} PACKED;
static_assert(sizeof(ArpFrame) == 42);

void broadcast(CNetSubSystem &net, bool announce) {
    ArpFrame f = {};
    memset(f.ethernet.MACReceiver, 0xff, 6);
    memcpy(f.ethernet.MACSender, mac, 6);
    f.ethernet.nProtocolType = BE(ETH_PROT_ARP);
    f.hardware = BE(1);
    f.protocol = BE(ETH_PROT_IP);
    f.hardware_size = 6;
    f.protocol_size = 4;
    f.operation = BE(1);
    memcpy(f.sender_mac, mac, 6);
    if (announce) memcpy(f.sender_ip, candidate, 4);
    memcpy(f.target_ip, candidate, 4);
    net.GetLinkLayer()->SendRaw(&f, sizeof f);
}

class LinkLocal final : public CTask {
    CNetSubSystem &net;
    CBcmRandomNumberGenerator random;
    bool wait_ms(unsigned ms) {
        for (unsigned t = 0; t < ms; t += 100) {
            CScheduler::Get()->MsSleep(100);
            if (conflict || !net.GetNetDeviceLayer()->IsRunning() || net.IsRunning()) return false;
        }
        return true;
    }
public:
    explicit LinkLocal(CNetSubSystem &network) : net(network) {}
    void Run() override {
        unsigned collisions = 0;
        for (;;) {
            state = AddressState::Idle;
            conflict = false;
            if (!net.GetNetDeviceLayer()->IsRunning() || net.IsRunning()) {
                collisions = 0;
                CScheduler::Get()->MsSleep(250);
                continue;
            }
            if (!wait_ms(collisions >= 10 ? 60000 : 4000)) continue;
            mac = net.GetNetDeviceLayer()->GetMACAddress()->Get();
            (void)random.GetNumber(); /* consume entropy as before */
            candidate[0] = 169;
            candidate[1] = 254;
            candidate[2] = 42;
            candidate[3] = 1;
            state = AddressState::Probing;
            bool ok = wait_ms(random.GetNumber() % 1001);
            for (unsigned i = 0; i < 3 && ok; ++i) {
                broadcast(net, false);
                ok = wait_ms(i == 2 ? 2000 : 1000 + random.GetNumber() % 1001);
            }
            if (ok) {
                auto *cfg = net.GetConfig();
                state = AddressState::Claimed;
                cfg->SetNetMask(mask);
                cfg->SetIPAddress(candidate);
                broadcast(net, true);
                if (wait_ms(2000)) {
                    broadcast(net, true);
                    while (wait_ms(250)) {}
                }
                if (!net.IsRunning() && *cfg->GetIPAddress() == candidate) cfg->Reset();
            }
            if (conflict && collisions < 10) ++collisions;
        }
    }
};
}

void kyrios_observe_arp(const u8 *source_mac, const u8 *source_ip, const u8 *target_ip, bool request) {
    if (state == AddressState::Idle || !memcmp(source_mac, mac, 6)) return;
    if (!memcmp(source_ip, candidate, 4) ||
        (state == AddressState::Probing && request && !memcmp(source_ip, zero_ip, 4) &&
         !memcmp(target_ip, candidate, 4))) conflict = true;
}

bool ethernet_address_ready(CNetSubSystem &net) {
    return net.GetNetDeviceLayer()->IsRunning() && !net.GetConfig()->GetIPAddress()->IsNull();
}
void start_link_local(CNetSubSystem &net) { new LinkLocal(net); }
