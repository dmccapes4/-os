#pragma once

#if !defined(__ASSEMBLER__) && !defined(__printflike)
#define __printflike(fmtarg, firstvararg) __attribute__((__format__(__printf__, fmtarg, firstvararg)))
#endif
