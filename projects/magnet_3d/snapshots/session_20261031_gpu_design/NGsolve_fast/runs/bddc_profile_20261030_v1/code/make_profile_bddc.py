"""Create an instrumented clone of the exact upstream BDDC implementation."""
from pathlib import Path
import hashlib,json

root=Path(__file__).resolve().parent
original=root/'bddc_original_v6.2.2608.cpp'
s=original.read_text()
sha=hashlib.sha256(original.read_bytes()).hexdigest()
assert sha=='b58ff3f10df33e0ae17c22599f78b49e74785ae3a6f5d244718dcc8212a7cbbe'

header=r'''
// Profiling-only clone. Numerical statements are copied from NGSolve v6.2.2608.
// CLOCK_REALTIME intentionally avoids the observed WSL monotonic/TSC drift.
// Thread-local counters are SUMS of task elapsed times, never parallel wall time.
#define BDDCMatrix ProfileBDDCMatrix
#define BASE_BDDCPreconditioner ProfileBaseBDDCPreconditioner
#define BDDCPreconditioner ProfileBDDCPreconditioner
#include <time.h>
#include <array>
#include <atomic>
#include <mutex>
#include <sstream>
#include <iomanip>
#include <vector>
#include <thread>
#include <cstdint>
#include <algorithm>

namespace profile_bddc_detail {
enum Section { Constructor, ElementTotal, Compress, PartitionCopy, LocalInverse,
               SchurWeights, Scatter, Finalize, Scale, CoarseBuild, CoarseInverse,
               CoarsePreconditioner, Count };
const char *names[Count] = {"constructor_wall", "element_callback_sum", "element_compress_sum",
  "element_partition_copy_sum", "local_inverse_sum", "local_schur_weights_sum",
  "sparse_scatter_sum", "finalize_wall", "finalize_scale_wall", "coarse_build_wall",
  "coarse_inverse_wall", "coarse_preconditioner_finalize_wall"};
struct Item { std::int64_t ns=0; std::uint64_t calls=0; };
struct Stats {
  std::array<Item,Count> items{};
  std::uint64_t elements=0, sum_inner=0, sum_wire=0, max_inner=0, max_wire=0;
  std::uint64_t clock_regressions=0, coarse_free_dofs=0;
  std::array<std::uint64_t,256> inner_size_histogram{};
  std::size_t thread_hash=std::hash<std::thread::id>{}(std::this_thread::get_id());
};
std::mutex mutex;
std::vector<Stats*> registry;
std::atomic<bool> enabled{true};
Stats &local() {
  static thread_local Stats *p=[](){
    auto v=new Stats(); std::lock_guard<std::mutex> lock(mutex);
    registry.push_back(v); return v;
  }();
  return *p;
}
std::int64_t now() { timespec t; clock_gettime(CLOCK_REALTIME,&t); return t.tv_sec*INT64_C(1000000000)+t.tv_nsec; }
struct Scope {
  Section section; bool active; std::int64_t start;
  explicit Scope(Section s):section(s),active(enabled.load(std::memory_order_relaxed)),start(active?now():0) {}
  ~Scope() { stop(); }
  void stop() {
    if(!active)return; auto end=now(); auto &v=local();
    if(end<start)v.clock_regressions++;
    else v.items[section].ns+=end-start;
    v.items[section].calls++;active=false;
  }
};
void size(int i,int w) {
  if(!enabled.load(std::memory_order_relaxed))return;
  auto &s=local();s.elements++;s.sum_inner+=i;s.sum_wire+=w;
  s.max_inner=std::max(s.max_inner,std::uint64_t(i));s.max_wire=std::max(s.max_wire,std::uint64_t(w));
  if(i<256)s.inner_size_histogram[i]++;
}
void dofs(int n) { if(enabled.load(std::memory_order_relaxed))local().coarse_free_dofs=n; }
}
extern "C" __attribute__((visibility("default"))) void profile_bddc_enable(int on) {
  profile_bddc_detail::enabled.store(on!=0,std::memory_order_relaxed);
}
extern "C" __attribute__((visibility("default"))) void profile_bddc_reset() {
  using namespace profile_bddc_detail;
  std::lock_guard<std::mutex> lock(mutex);
  for(auto p:registry){auto id=p->thread_hash;*p=Stats();p->thread_hash=id;}
}
extern "C" __attribute__((visibility("default"))) const char *profile_bddc_json() {
  using namespace profile_bddc_detail;
  static std::string result;std::lock_guard<std::mutex> lock(mutex);
  std::ostringstream os;os<<std::setprecision(17);
  os<<"{\"clock\":\"CLOCK_REALTIME\",\"thread_counters_are_task_elapsed_sums\":true,\"threads\":[";
  bool first=true;
  for(auto p:registry){
    if(!first)os<<",";first=false;
    os<<"{\"thread_id_hash\":\""<<p->thread_hash<<"\",\"clock_regressions\":"<<p->clock_regressions
      <<",\"element_calls\":"<<p->elements<<",\"sum_inner_size\":"<<p->sum_inner
      <<",\"sum_wire_size\":"<<p->sum_wire<<",\"max_inner_size\":"<<p->max_inner
      <<",\"max_wire_size\":"<<p->max_wire<<",\"coarse_free_dofs\":"<<p->coarse_free_dofs<<",\"sections\":{";
    for(int i=0;i<Count;i++){
      if(i)os<<",";os<<"\""<<names[i]<<"\":{\"seconds\":"<<p->items[i].ns*1e-9<<",\"calls\":"<<p->items[i].calls<<"}";
    }
    os<<"},\"inner_size_histogram\":{";bool hist_first=true;
    for(int i=0;i<256;i++)if(p->inner_size_histogram[i]){
      if(!hist_first)os<<",";hist_first=false;os<<"\""<<i<<"\":"<<p->inner_size_histogram[i];
    }
    os<<"}}";
  }
  os<<"]}";result=os.str();return result.c_str();
}
'''

def replace(old,new,count=1):
    global s
    assert s.count(old)==count,(old,s.count(old),count)
    s=s.replace(old,new)

replace('static Timer timer ("BDDC Constructor");',
        'profile_bddc_detail::Scope profile_constructor(profile_bddc_detail::Constructor);\n      static Timer timer ("BDDC Constructor");')
replace('static Timer timer ("BDDC - Addmatrix", NoTracing);',
        'profile_bddc_detail::Scope profile_partition(profile_bddc_detail::PartitionCopy);\n      static Timer timer ("BDDC - Addmatrix", NoTracing);')
replace('int sizei = localintdofs.Size();',
        'int sizei = localintdofs.Size();\n      profile_bddc_detail::size(sizei,sizew);')
replace('      if (sizei)\n', '      profile_partition.stop();\n      if (sizei)\n')
replace('          CalcInverse (d);',
        '          { profile_bddc_detail::Scope profile_inverse(profile_bddc_detail::LocalInverse); CalcInverse (d); }\n          profile_bddc_detail::Scope profile_schur(profile_bddc_detail::SchurWeights);')
replace('      RegionTimer regadd (timer2);',
        '      profile_bddc_detail::Scope profile_scatter(profile_bddc_detail::Scatter);\n      RegionTimer regadd (timer2);')
replace('static Timer timer ("BDDC Finalize");',
        'profile_bddc_detail::Scope profile_finalize(profile_bddc_detail::Finalize);\n      profile_bddc_detail::Scope profile_scale(profile_bddc_detail::Scale);\n      static Timer timer ("BDDC Finalize");')
replace('      // now generate wire-basked solver',
        '      profile_scale.stop();\n      profile_bddc_detail::Scope profile_coarse_build(profile_bddc_detail::CoarseBuild);\n      // now generate wire-basked solver')
replace('inv_coarse = pwbmat->InverseMatrix(clusters);',
        '{ profile_bddc_detail::Scope profile_coarse(profile_bddc_detail::CoarseInverse); inv_coarse = pwbmat->InverseMatrix(clusters); }')
replace('inv = pwbmat -> InverseMatrix (wb_free_dofs);',
        '{ profile_bddc_detail::Scope profile_coarse(profile_bddc_detail::CoarseInverse); inv = pwbmat -> InverseMatrix (wb_free_dofs); }')
replace('inv = pwbmat->InverseMatrix(wb_free_dofs);',
        '{ profile_bddc_detail::Scope profile_coarse(profile_bddc_detail::CoarseInverse); inv = pwbmat->InverseMatrix(wb_free_dofs); }')
replace('dynamic_pointer_cast<Preconditioner>(inv) -> FinalizeLevel(pwbmat.get());',
        '{ profile_bddc_detail::Scope profile_coarse(profile_bddc_detail::CoarsePreconditioner); dynamic_pointer_cast<Preconditioner>(inv) -> FinalizeLevel(pwbmat.get()); }',2)
replace('if (wb_free_dofs->Test(i)) cntfreedofs++;',
        'if (wb_free_dofs->Test(i)) cntfreedofs++;\n              profile_bddc_detail::dofs(cntfreedofs);')
replace('    // auto fes = bfa->GetFESpace();\n    int used = 0;',
        '    profile_bddc_detail::Scope profile_element(profile_bddc_detail::ElementTotal);\n    profile_bddc_detail::Scope profile_compress(profile_bddc_detail::Compress);\n    // auto fes = bfa->GetFESpace();\n    int used = 0;')
replace('    if (L2Norm (helmat) != 0)\n      pre -> AddMatrix(helmat, hdnums, id, lh);',
        '    bool profile_nonzero = L2Norm (helmat) != 0;\n    profile_compress.stop();\n    if (profile_nonzero)\n      pre -> AddMatrix(helmat, hdnums, id, lh);')
replace('initpre ("bddc")','initpre ("profile_bddc")')
replace('initpre2 ("bddcc")','initpre2 ("profile_bddcc")')
replace('initpre3 ("bddcrc")','initpre3 ("profile_bddcrc")')
(root/'profile_bddc.cpp').write_text(header+'\n'+s)
(root/'profile_bddc_source.json').write_text(json.dumps(dict(
    source_url='https://raw.githubusercontent.com/NGSolve/ngsolve/v6.2.2608/comp/bddc.cpp',
    original_sha256=sha,profile_sha256=hashlib.sha256((root/'profile_bddc.cpp').read_bytes()).hexdigest(),
    numerical_changes=False,note='Macro-renamed clone; clock scopes/counters only. Coarse inverse includes ordering, symbolic and numeric phases.'),indent=2))
print('Generated profile_bddc.cpp')
