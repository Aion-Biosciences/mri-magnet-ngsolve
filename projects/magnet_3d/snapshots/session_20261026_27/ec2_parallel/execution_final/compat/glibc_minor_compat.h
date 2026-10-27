// glibc 2.17 sysroot defines minor(dev), conflicting with C++ matrix identifiers.
#include <sys/types.h>
#include <sys/sysmacros.h>
#ifdef minor
#undef minor
#endif
