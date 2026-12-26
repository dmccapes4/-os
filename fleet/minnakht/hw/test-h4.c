/* Functional framing and exact compatibility changes; no hardware required. */
#define main bridge_main
#include "stp-hci-bridge.c"
#undef main
#include <assert.h>
int main(void) {
    uint8_t command[] = {1,1,0x20,8,0xd0,0x1f,0x0a,0,0,0,0,0};
    for (size_t i=0; i<4; ++i) assert(packet_size(command,i)==0);
    assert(packet_size(command,4)==12);
    uint8_t before[sizeof(command)]; memcpy(before,command,sizeof(command));
    enable_remote_features_event(command,sizeof(command));
    before[4] |= 8;
    assert(!memcmp(before,command,sizeof(command)));
    uint8_t event[] = {4,0x0e,14,1,4,0x10,0,2,2,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0xff};
    uint8_t copy[sizeof(event)]; memcpy(copy,event,sizeof(event));
    correct_clock_capability(event,sizeof(event)); copy[9]&=(uint8_t)~4;
    assert(!memcmp(copy,event,sizeof(event)));
    event[7]=1; memcpy(copy,event,sizeof(event));
    correct_clock_capability(event,sizeof(event)); assert(!memcmp(copy,event,sizeof(event)));
    uint8_t acl[]={2,0,2,0xfb,0}; assert(packet_size(acl,5)==256);
    uint8_t iso[]={5,0,2,0xff,0xff}; assert(packet_size(iso,5)==16388);
    puts("H4 framing and narrowly scoped controller corrections passed");
}
