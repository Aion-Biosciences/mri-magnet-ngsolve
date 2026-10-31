// Exact-symbol forwarding interposer for the installed NGSolve 6.2.2608 wheel.
// It does not read or alter NGSolve objects; original methods do all numerical work.
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <dlfcn.h>
#include <fcntl.h>
#include <sstream>
#include <string>
#include <unistd.h>

namespace {
enum Event { ORDER, ALLOCATE, FACTOR_NEW, FACTOR_SPD, FACTOR_SPD1, FACTOR, COUNT };
const char* names[COUNT] = {"ordering", "symbolic_allocate", "factor_new_inclusive", "factor_spd_inclusive", "factor_spd1_inclusive", "factor_legacy_inclusive"};
struct Counter { std::atomic<int64_t> ns{0}; std::atomic<uint64_t> calls{0},entries{0}; } counters[COUNT];
std::atomic<bool> enabled{true};
std::atomic<uint64_t> marker_files{0},marker_errors{0};
int64_t now_ns() { timespec t; clock_gettime(CLOCK_REALTIME, &t); return int64_t(t.tv_sec)*1000000000LL+t.tv_nsec; }
void marker(const std::string& base,const char* suffix) {
  if(base.empty()) return;
  auto path=base+suffix;
  int fd=open(path.c_str(),O_WRONLY|O_CREAT|O_TRUNC,0666);
  if(fd<0) { marker_errors.fetch_add(1,std::memory_order_relaxed); return; }
  const char data[]="marker\n";
  auto n=write(fd,data,sizeof(data)-1);
  int close_result=close(fd);
  if(n!=sizeof(data)-1 || close_result) marker_errors.fetch_add(1,std::memory_order_relaxed);
  else marker_files.fetch_add(1,std::memory_order_relaxed);
}
struct Scope {
  Event id; bool active; int64_t started=0; std::string marker_base;
  Scope(Event event) : id(event), active(enabled.load(std::memory_order_relaxed)) {
    if(active) {
      auto call=counters[id].entries.fetch_add(1,std::memory_order_relaxed)+1;
      const char* prefix=getenv("PROFILE_CHOLESKY_MARKER_PREFIX");
      if(prefix && *prefix) marker_base=std::string(prefix)+"_"+names[id]+"_"+std::to_string(call);
      marker(marker_base,".begin"); started=now_ns();
    }
  }
  ~Scope() {
    if(active) {
      auto elapsed=now_ns()-started;
      marker(marker_base,".end");
      counters[id].ns.fetch_add(elapsed,std::memory_order_relaxed);
      counters[id].calls.fetch_add(1,std::memory_order_relaxed);
    }
  }
};
void* resolve(const char* symbol) {
  void* address=dlsym(RTLD_NEXT,symbol);
  if (!address) {
    // Python can load extension dependencies into an RTLD_LOCAL group.
    void* handle=dlopen("libngla.so",RTLD_NOW|RTLD_NOLOAD);
    if (handle) address=dlsym(handle,symbol);
  }
  if (!address) { std::fprintf(stderr,"profile_cholesky: cannot resolve original %s: %s\n",symbol,dlerror()); std::abort(); }
  return address;
}
}

extern "C" void hook_order(void*) asm("_ZN4ngla21MinimumDegreeOrdering5OrderEv");
extern "C" void hook_order(void* self) {
  static auto original=reinterpret_cast<void(*)(void*)>(resolve("_ZN4ngla21MinimumDegreeOrdering5OrderEv"));
  Scope timer(ORDER); original(self);
}
extern "C" void hook_allocate(void*,const void*,const void*,const int*) asm("_ZN4ngla16SparseCholeskyTMIdE8AllocateERKN6ngcore5ArrayIimEERKNS3_INS_9MDOVertexEmEEPKi");
extern "C" void hook_allocate(void* self,const void* order,const void* vertices,const int* blocks) {
  static auto original=reinterpret_cast<void(*)(void*,const void*,const void*,const int*)>(resolve("_ZN4ngla16SparseCholeskyTMIdE8AllocateERKN6ngcore5ArrayIimEERKNS3_INS_9MDOVertexEmEEPKi"));
  Scope timer(ALLOCATE); original(self,order,vertices,blocks);
}
extern "C" void hook_factor_new(void*,const void*) asm("_ZN4ngla16SparseCholeskyTMIdE9FactorNewERKNS_14SparseMatrixTMIdEE");
extern "C" void hook_factor_new(void* self,const void* matrix) {
  static auto original=reinterpret_cast<void(*)(void*,const void*)>(resolve("_ZN4ngla16SparseCholeskyTMIdE9FactorNewERKNS_14SparseMatrixTMIdEE"));
  Scope timer(FACTOR_NEW); original(self,matrix);
}
extern "C" void hook_factor_spd(void*) asm("_ZN4ngla16SparseCholeskyTMIdE9FactorSPDEv");
extern "C" void hook_factor_spd(void* self) {
  static auto original=reinterpret_cast<void(*)(void*)>(resolve("_ZN4ngla16SparseCholeskyTMIdE9FactorSPDEv"));
  Scope timer(FACTOR_SPD); original(self);
}
extern "C" void hook_factor_spd1(void*,double) asm("_ZN4ngla16SparseCholeskyTMIdE10FactorSPD1IdEEvT_");
extern "C" void hook_factor_spd1(void* self,double dummy) {
  static auto original=reinterpret_cast<void(*)(void*,double)>(resolve("_ZN4ngla16SparseCholeskyTMIdE10FactorSPD1IdEEvT_"));
  Scope timer(FACTOR_SPD1); original(self,dummy);
}
extern "C" void hook_factor(void*) asm("_ZN4ngla16SparseCholeskyTMIdE6FactorEv");
extern "C" void hook_factor(void* self) {
  static auto original=reinterpret_cast<void(*)(void*)>(resolve("_ZN4ngla16SparseCholeskyTMIdE6FactorEv"));
  Scope timer(FACTOR); original(self);
}

extern "C" void profile_cholesky_reset() {
  for(auto& c:counters) { c.ns.store(0,std::memory_order_relaxed); c.calls.store(0,std::memory_order_relaxed); c.entries.store(0,std::memory_order_relaxed); }
  marker_files.store(0,std::memory_order_relaxed); marker_errors.store(0,std::memory_order_relaxed);
}
extern "C" void profile_cholesky_set_enabled(int value) { enabled.store(value!=0,std::memory_order_relaxed); }
extern "C" const char* profile_cholesky_json() {
  thread_local std::string result;
  std::ostringstream stream;
  stream.precision(17);
  stream << "{\"clock\":\"CLOCK_REALTIME\",\"semantics\":\"Method wall time; FactorSPD1 nested within FactorSPD nested within FactorNew. Do not add inclusive counters. Optional marker files allow independent Windows NTFS phase timing; parent times include child marker I/O.\",\"marker_files_written\":" << marker_files.load(std::memory_order_relaxed)
      << ",\"marker_errors\":" << marker_errors.load(std::memory_order_relaxed) << ",\"events\":{";
  for(int i=0;i<COUNT;i++) {
    if(i) stream << ',';
    stream << '\"' << names[i] << "\":{\"seconds\":" << counters[i].ns.load(std::memory_order_relaxed)*1e-9
      << ",\"calls\":" << counters[i].calls.load(std::memory_order_relaxed) << '}';
  }
  stream << "}}";
  result=stream.str(); return result.c_str();
}
