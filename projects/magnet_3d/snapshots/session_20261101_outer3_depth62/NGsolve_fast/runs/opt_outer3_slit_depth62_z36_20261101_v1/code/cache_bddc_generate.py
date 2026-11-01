"""Generate a minimally changed BDDC clone with per-instance symbolic reuse."""
from pathlib import Path
import hashlib

p=Path(__file__).resolve().parent
source=p/'cache_bddc_upstream.cpp'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='b58ff3f10df33e0ae17c22599f78b49e74785ae3a6f5d244718dcc8212a7cbbe'
s=source.read_text()
prefix=r'''
// Exact v6.2.2608 BDDC element algebra; only coarse solver lifetime changes.
#define BDDCMatrix CachedBDDCMatrix
#define BASE_BDDCPreconditioner CachedBaseBDDCPreconditioner
#define BDDCPreconditioner CachedBDDCPreconditioner
#include <sparsecholesky.hpp>
#include <atomic>
#include <sstream>
#include <algorithm>
#include <type_traits>
#include <vector>

namespace cache_bddc_detail {
std::atomic<unsigned long> cold{0}, reused{0}, invalidated{0}, disabled{0};
std::atomic<unsigned long> graph_built{0}, graph_reused{0}, graph_invalidated{0};
struct State {
  std::shared_ptr<ngla::BaseSparseMatrix> source;
  std::shared_ptr<ngla::BaseMatrix> inverse;
  std::shared_ptr<ngcore::BitArray> mask;
  std::string type;
  bool Same(const std::shared_ptr<ngla::BaseSparseMatrix>& next,
            const std::shared_ptr<ngcore::BitArray>& free,const std::string& itype) const {
    if(!source || !inverse || !mask || type!=itype) return false;
    if(source->Height()!=next->Height() || source->Width()!=next->Width() ||
       source->IsComplex()!=next->IsComplex() || source->IsSPD()!=next->IsSPD() ||
       typeid(*source)!=typeid(*next) || mask->Size()!=free->Size()) return false;
    auto a=source->GetFirstArray(),b=next->GetFirstArray();
    auto ai=source->GetColIndices(),bi=next->GetColIndices();
    if(a.Size()!=b.Size() || ai.Size()!=bi.Size()) return false;
    if(!std::equal(a.begin(),a.end(),b.begin()) || !std::equal(ai.begin(),ai.end(),bi.begin())) return false;
    for(size_t i=0;i<mask->Size();i++) if(mask->Test(i)!=free->Test(i)) return false;
    auto factor=std::dynamic_pointer_cast<ngla::SparseFactorization>(inverse);
    return factor && factor->SupportsUpdate();
  }
  std::shared_ptr<ngla::BaseMatrix> Build(std::shared_ptr<ngla::BaseSparseMatrix> next,
       std::shared_ptr<ngcore::BitArray> free,const std::string& itype,bool enabled) {
    if(enabled && Same(next,free,itype)) {
      // Factorization retains a weak reference to its original matrix: keep it
      // alive and replace all values before numerical refactorization.
      if(source!=next) source->AsVector()=next->AsVector();
      inverse->Update(); ++reused; return inverse;
    }
    if(source && enabled) ++invalidated;
    if(!enabled) ++disabled;
    source=next; mask=std::make_shared<ngcore::BitArray>(*free); type=itype;
    if(itype=="sparsecholesky")
      inverse=ngla::BaseSparseCholesky::Create(source,mask,nullptr,true);
    else inverse=source->InverseMatrix(mask);
    ++cold; return inverse;
  }
};
}
extern "C" const char* cache_bddc_json() {
  static thread_local std::string data;
  std::ostringstream o;
  o << "{\"cold_builds\":" << cache_bddc_detail::cold.load()
    << ",\"refactors\":" << cache_bddc_detail::reused.load()
    << ",\"invalidations\":" << cache_bddc_detail::invalidated.load()
    << ",\"disabled_builds\":" << cache_bddc_detail::disabled.load()
    << ",\"graph_builds\":" << cache_bddc_detail::graph_built.load()
    << ",\"graph_reuses\":" << cache_bddc_detail::graph_reused.load()
    << ",\"graph_invalidations\":" << cache_bddc_detail::graph_invalidated.load() << "}";
  data=o.str();return data.c_str();
}
extern "C" void cache_bddc_reset_stats() {
  cache_bddc_detail::cold=0;cache_bddc_detail::reused=0;
  cache_bddc_detail::invalidated=0;cache_bddc_detail::disabled=0;
  cache_bddc_detail::graph_built=0;cache_bddc_detail::graph_reused=0;
  cache_bddc_detail::graph_invalidated=0;
}
'''
def sub(old,new,count=1):
    global s
    assert s.count(old)==count,(old,s.count(old))
    s=s.replace(old,new)

sub('    shared_ptr<BitArray> wb_free_dofs;', '''    shared_ptr<BitArray> wb_free_dofs;
    shared_ptr<cache_bddc_detail::State> coarse_cache=make_shared<cache_bddc_detail::State>();
    bool symbolic_cache_enabled=true;
    bool graph_cache_enabled=false;
    bool graph_symmetric=false,graph_eliminate=false,graph_spd=false;
    size_t graph_mesh_timestamp=0;
    std::vector<int> graph_coupling,graph_element_dofs;
    std::vector<unsigned char> graph_free;

    bool CheckElementDofs(bool capture) {
      size_t position=0;
      auto check=[&](int value) {
        if(capture) {graph_element_dofs.push_back(value);return true;}
        return position<graph_element_dofs.size() && graph_element_dofs[position++]==value;
      };
      if(capture) graph_element_dofs.clear();
      for(auto vb : {VOL,BND,BBND}) {
        if(!check(fes->GetMeshAccess()->GetNE(vb))) return false;
        for(auto el : fes->Elements(vb)) {
          auto dofs=el.GetDofs();
          if(!check(el.Nr()) || !check(dofs.Size())) return false;
          for(auto d : dofs) if(!check(d)) return false;
        }
      }
      return capture || position==graph_element_dofs.size();
    }

    void CaptureGraph(shared_ptr<BitArray> free) {
      graph_mesh_timestamp=fes->GetMeshAccess()->GetTimeStamp();
      graph_symmetric=bfa->SymmetricStorage();
      graph_eliminate=bfa->UsesEliminateInternal();
      graph_spd=bfa->IsSPD();
      graph_coupling.resize(fes->GetNDof());graph_free.resize(free->Size());
      for(size_t i=0;i<graph_coupling.size();i++) graph_coupling[i]=int(fes->GetDofCouplingType(i));
      for(size_t i=0;i<graph_free.size();i++) graph_free[i]=free->Test(i);
      CheckElementDofs(true);
    }
''')
sub('  public:\n\n    void SetHypre', '''  public:
    void AdoptCache(shared_ptr<BDDCMatrix<SCAL,TV>> previous) {
      if(previous) coarse_cache=previous->coarse_cache;
    }

    bool ResetIfUnchanged(shared_ptr<BitArray> free) {
      if(!graph_cache_enabled) return false;
      bool same=graph_mesh_timestamp==fes->GetMeshAccess()->GetTimeStamp()
        && graph_coupling.size()==fes->GetNDof() && graph_free.size()==free->Size()
        && graph_symmetric==bfa->SymmetricStorage()
        && graph_eliminate==bfa->UsesEliminateInternal()
        && graph_spd==bfa->IsSPD()
        && bfa->GetSpecialElements().Size()==0 && !fes->IsParallel();
      if(same) for(size_t i=0;i<graph_coupling.size();i++)
        if(graph_coupling[i]!=int(fes->GetDofCouplingType(i))) {same=false;break;}
      if(same) for(size_t i=0;i<graph_free.size();i++)
        if(graph_free[i]!=free->Test(i)) {same=false;break;}
      if(same) same=CheckElementDofs(false);
      if(!same) {++cache_bddc_detail::graph_invalidated;return false;}
      sparse_innersolve->AsVector()=0.0;
      sparse_harmonicext->AsVector()=0.0;
      if(sparse_harmonicexttrans) sparse_harmonicexttrans->AsVector()=0.0;
      sparse_pwbmat->AsVector()=0.0;
      weight=0;
      ++cache_bddc_detail::graph_reused;
      return true;
    }

    void SetHypre''')
sub('      coarse = (coarsetype != "none");', '      symbolic_cache_enabled=!flags.GetDefineFlag("cache_disabled");\n      coarse = (coarsetype != "none");')
sub('      weight = 0;', '''      weight = 0;
      ++cache_bddc_detail::graph_built;
      graph_cache_enabled=symbolic_cache_enabled && !flags.GetDefineFlag("cache_graphs_disabled")
        && std::is_same_v<SCAL,double> && std::is_same_v<TV,double>
        && !block && !hypre && !coarse && !fes->IsParallel() && bfa->GetSpecialElements().Size()==0;
      if(graph_cache_enabled) CaptureGraph(freedofs);''')
sub('                inv = pwbmat->InverseMatrix(wb_free_dofs);', '''                if constexpr(std::is_same_v<SCAL,double> && std::is_same_v<TV,double>)
                  inv = coarse_cache->Build(sparse_pwbmat,wb_free_dofs,inversetype,symbolic_cache_enabled);
                else
                  inv = pwbmat->InverseMatrix(wb_free_dofs);''')
sub('      pre = nullptr;\n      pre = make_shared<BDDCMatrix<SCAL,TV>>(bfa, freedofs, flags, inversetype, coarsetype, block, hypre);', '''      if(pre && pre->ResetIfUnchanged(freedofs)) return;
      auto previous=pre;
      pre = make_shared<BDDCMatrix<SCAL,TV>>(bfa, freedofs, flags, inversetype, coarsetype, block, hypre);
      pre->AdoptCache(previous);''')
sub('initpre ("bddc")','initpre ("cache_bddc")')
sub('initpre2 ("bddcc")','initpre2 ("cache_bddcc")')
sub('initpre3 ("bddcrc")','initpre3 ("cache_bddcrc")')
(p/'cache_bddc.cpp').write_text(prefix+s)
print('Generated cache_bddc.cpp')
