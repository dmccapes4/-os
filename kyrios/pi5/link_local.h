#ifndef KYRIOS_LINK_LOCAL_H
#define KYRIOS_LINK_LOCAL_H
class CNetSubSystem;
void start_link_local(CNetSubSystem &net);
bool ethernet_address_ready(CNetSubSystem &net);
#endif
