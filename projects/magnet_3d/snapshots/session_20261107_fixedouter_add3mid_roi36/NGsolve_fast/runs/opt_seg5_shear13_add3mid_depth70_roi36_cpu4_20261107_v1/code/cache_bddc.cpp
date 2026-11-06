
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
#include <fstream>
#include <iomanip>
#include <cstdlib>
#include <cmath>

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
// #include <solve.hpp>
#include "preconditioner.hpp"
#include "hypre_precond.hpp"
#include <parallelngs.hpp>
#include "hcurlhofespace.hpp"


namespace ngcomp
{

 
  template <class SCAL, class TV>
  class BDDCMatrix : public BaseMatrix
  {
    shared_ptr<BilinearForm> bfa;
    shared_ptr<FESpace> fes;

    shared_ptr<BaseMatrix> harmonicext, harmonicexttrans, 
      innersolve;

    shared_ptr<BaseMatrix> pwbmat;
    shared_ptr<BaseSparseMatrix> sparse_pwbmat;

    shared_ptr<SparseMatrix<SCAL,TV,TV>> sparse_innersolve, 
      sparse_harmonicext, sparse_harmonicexttrans;


    Array<double> weight;
    
    bool block;
    string blocktype;
    bool hypre;
    bool coarse;
    bool local; // act as bddc for the local matrix
    
    shared_ptr<BaseMatrix> inv;
    shared_ptr<BaseMatrix> inv_coarse;
    string inversetype;   //sparsecholesky or pardiso or ....
    string coarsetype;    //general precond.. (e.g. AMG)

    shared_ptr<BaseVector> tmp;
    shared_ptr<BaseVector> tmp2;

    shared_ptr<BitArray> wb_free_dofs;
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


  public:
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

    void SetHypre (bool ah = true) { hypre = ah; }
    void SetCoarseGridPreconditioner (bool ah = true) { coarse = ah; }
    
    BDDCMatrix (shared_ptr<BilinearForm> abfa,
                shared_ptr<BitArray> freedofs,
                Flags flags,
		const string & ainversetype, 
		const string & acoarsetype, 
                bool ablock, 
                bool ahypre
      )
      : bfa(abfa), block(ablock), inversetype(ainversetype), coarsetype(acoarsetype)
    {
      static Timer timer ("BDDC Constructor");

      fes = bfa->GetFESpace();
      
      symbolic_cache_enabled=!flags.GetDefineFlag("cache_disabled");
      coarse = (coarsetype != "none");

      hypre = ahypre;

      local = flags.GetDefineFlag("local");
      if (block)
        blocktype = flags.GetStringFlag ("blocktype", "");
      // pwbmat = NULL;
      inv = NULL;

      inv_coarse = NULL;
      // tmp = NULL;
      // tmp2 = NULL;
      RegionTimer reg(timer);

      // auto fes = bfa -> GetFESpace();
      shared_ptr<MeshAccess> ma = fes->GetMeshAccess();

      Array<int> wbdcnt(ma->GetNE()+ma->GetNSE()+ma->GetNCD2E()+bfa->GetSpecialElements().Size());
      Array<int> ifcnt(ma->GetNE()+ma->GetNSE()+ma->GetNCD2E()+bfa->GetSpecialElements().Size());
      wbdcnt = 0;
      ifcnt = 0;

      LocalHeap lh(10000, "BDDC-constr, dummy heap");
      
      for (auto vb : { VOL, BND, BBND })
        IterateElements 
          (*fes, vb, lh, 
           [&] (FESpace::Element el, LocalHeap & lh)
           {
             int base = (vb == VOL) ? 0 : ((vb == BND) ? ma->GetNE() : ma->GetNE() + ma->GetNSE());
             for (auto d : el.GetDofs())
               {
                 if (!IsRegularDof(d)) continue;
                 if (!freedofs->Test(d)) continue;
                 COUPLING_TYPE ct = fes->GetDofCouplingType(d);
                 if ( ((ct & CONDENSABLE_DOF) != 0) && bfa->UsesEliminateInternal()) continue;
		
                 int ii = base + el.Nr();
                 if (ct == WIREBASKET_DOF)
                   wbdcnt[ii]++;
                 else
                   ifcnt[ii]++;
               }
           });
      Array<int> dnums;
      int base = ma->GetNE() + ma->GetNSE() + ma->GetNCD2E();
      for(auto i : bfa->GetSpecialElements().Range())
        {
          auto& el = bfa->GetSpecialElements()[i];
          dnums.SetSize0();
          el->GetDofNrs(dnums);
          for (auto d : dnums) {
            if (!IsRegularDof(d)) continue;
            if (!freedofs->Test(d)) continue;
            COUPLING_TYPE ct = fes->GetDofCouplingType(d);
            if (((ct & CONDENSABLE_DOF) != 0) && bfa->UsesEliminateInternal())
              continue;

            int ii = base + i;
            if (ct == WIREBASKET_DOF)
              wbdcnt[ii]++;
            else
              ifcnt[ii]++;
          }
        }

      Table<int> el2wbdofs(wbdcnt);   // wirebasket dofs on each element
      Table<int> el2ifdofs(ifcnt);    // interface dofs on each element
      
      for (auto vb : { VOL, BND, BBND })
        IterateElements 
          (*fes, vb, lh, 
           [&] (FESpace::Element el, LocalHeap & lh)
           {
             int base = (vb == VOL) ? 0 : ((vb == BND) ? ma->GetNE() : ma->GetNE() + ma->GetNSE());
             int lifcnt = 0;
             int lwbcnt = 0;

             for (auto d : el.GetDofs())
               {
                 if (!IsRegularDof(d)) continue;
                 if (!freedofs->Test(d)) continue;
                 COUPLING_TYPE ct = fes->GetDofCouplingType(d);
                 if ( ((ct & CONDENSABLE_DOF) != 0) && bfa->UsesEliminateInternal()) continue;
		
                 int ii = base + el.Nr();
                 if (ct == WIREBASKET_DOF)
                   el2wbdofs[ii][lwbcnt++] = d;
                 else
                   el2ifdofs[ii][lifcnt++] = d;
               }
           });

      base = ma->GetNE() + ma->GetNSE() + ma->GetNCD2E();
      for(auto i : Range(bfa->GetSpecialElements().Range()))
        {
          auto& el = bfa->GetSpecialElements()[i];
          int lifcnt = 0;
          int lwbcnt = 0;
          dnums.SetSize0();
          el->GetDofNrs(dnums);
          for (auto d : dnums) {
            if (!IsRegularDof(d))
              continue;
            if (!freedofs->Test(d))
              continue;
            COUPLING_TYPE ct = fes->GetDofCouplingType(d);
            if (((ct & CONDENSABLE_DOF) != 0) && bfa->UsesEliminateInternal())
              continue;

            int ii = base + i;
            if (ct == WIREBASKET_DOF)
              el2wbdofs[ii][lwbcnt++] = d;
            else
              el2ifdofs[ii][lifcnt++] = d;
          }
        }

      auto ndof = fes->GetNDof();      

      wb_free_dofs = make_shared<BitArray> (ndof);
      wb_free_dofs->Clear();

      // *wb_free_dofs = wbdof;
      for (auto i : Range(ndof))
	if (fes->GetDofCouplingType(i) == WIREBASKET_DOF)
	  wb_free_dofs -> SetBit(i);

      wb_free_dofs -> And (*freedofs);
      
      if (!bfa->SymmetricStorage()) 
	{
	  harmonicexttrans = sparse_harmonicexttrans =
	    make_shared<SparseMatrix<SCAL,TV,TV>>(ndof, ndof, el2wbdofs, el2ifdofs, false);
	  harmonicexttrans -> AsVector() = 0.0;
	}
      else
	harmonicexttrans = sparse_harmonicexttrans = nullptr;


      innersolve = sparse_innersolve = bfa->SymmetricStorage() 
	? make_shared<SparseMatrixSymmetric<SCAL,TV>>(ndof, el2ifdofs)
	: make_shared<SparseMatrix<SCAL,TV,TV>>(ndof, ndof, el2ifdofs, el2ifdofs, false); // bfa.IsSymmetric());
      innersolve->AsVector() = 0.0;

      harmonicext = sparse_harmonicext =
	make_shared<SparseMatrix<SCAL,TV,TV>>(ndof, ndof, el2ifdofs, el2wbdofs, false);
      harmonicext->AsVector() = 0.0;
      if (bfa->SymmetricStorage() && !hypre)
        pwbmat = make_shared<SparseMatrixSymmetric<SCAL,TV>>(ndof, el2wbdofs);
      else
        pwbmat = make_shared<SparseMatrix<SCAL,TV,TV>>(ndof, ndof, el2wbdofs, el2wbdofs, false); // bfa.IsSymmetric() && !hypre);
      pwbmat -> AsVector() = 0.0;
      pwbmat -> SetInverseType (inversetype);
      sparse_pwbmat = dynamic_pointer_cast<BaseSparseMatrix>(pwbmat);
      sparse_pwbmat-> SetSPD ( bfa->IsSPD() );
      
      weight.SetSize (fes->GetNDof());
      weight = 0;
      ++cache_bddc_detail::graph_built;
      graph_cache_enabled=symbolic_cache_enabled && !flags.GetDefineFlag("cache_graphs_disabled")
        && std::is_same_v<SCAL,double> && std::is_same_v<TV,double>
        && !block && !hypre && !coarse && !fes->IsParallel() && bfa->GetSpecialElements().Size()==0;
      if(graph_cache_enabled) CaptureGraph(freedofs);

      if (coarse)
      {
        Flags cflags = flags;
        if (flags.FlagsFlagDefined("coarseflags"))
          cflags = flags.GetFlagsFlag("coarseflags");
        cflags.SetFlag ("not_register_for_auto_update");
	auto creator = GetPreconditionerClasses().GetPreconditioner(coarsetype);
	if(creator == nullptr)
	  throw Exception("Nothing known about preconditioner " + coarsetype);
        inv = creator->creatorbf (bfa, cflags, "wirebasket"+coarsetype);
        dynamic_pointer_cast<Preconditioner>(inv) -> InitLevel(wb_free_dofs);
        // cout << "create coarse preconditioner, type = " << coarsetype << endl;
        // cout << "flags = " << endl << flags << endl;
      }
    }

    bool IsComplex() const override { return pwbmat -> IsComplex(); }
    
    void AddMatrix (FlatMatrix<SCAL> elmat, FlatArray<int> dnums, 
		    ElementId id, LocalHeap & lh)

    {
      static Timer timer ("BDDC - Addmatrix", NoTracing);
      RegionTimer reg (timer);
      static Timer timer2("BDDC - Add to sparse", NoTracing, NoTiming);
      static Timer timer3("BDDC - compute", NoTracing, NoTiming);

      HeapReset hr(lh);

      // auto fes = bfa->GetFESpace();
      
      ArrayMem<int, 100> localwbdofs, localintdofs;
      
      for (int k : Range(dnums))
	{
	  COUPLING_TYPE ct = fes->GetDofCouplingType(dnums[k]);	      
	  if (ct == WIREBASKET_DOF)
	    localwbdofs.Append (k);
	  else
	    localintdofs.Append (k);
	}

      int sizew = localwbdofs.Size();
      int sizei = localintdofs.Size();
      
      FlatArray<double> el2ifweight(sizei, lh);
      for (int k = 0; k < sizei; k++)
	el2ifweight[k] = fabs (elmat(localintdofs[k],
				     localintdofs[k]));

	/*
	if (typeid(SCAL) == typeid(double))
	  el2ifweight[k] = fabs (elmat(localintdofs[k],
				       localintdofs[k]));
	else
	  el2ifweight[k] = 1;
	*/

      

      if constexpr(std::is_same_v<SCAL,double> && std::is_same_v<TV,double>) {
        const char *base=std::getenv("NGSOLVE_BDDC_TRACE_PREFIX");
        if(base && id.Nr()==68046) {
          std::ofstream out(std::string(base)+"_input.txt");out<<std::setprecision(17);
          out<<elmat.Height()<<" "<<sizew<<" "<<sizei<<"\n";
          for(auto k:localwbdofs)out<<k<<" ";out<<"\n";
          for(auto k:localintdofs)out<<k<<" ";out<<"\n";
          for(int i=0;i<elmat.Height();++i){for(int j=0;j<elmat.Width();++j)out<<elmat(i,j)<<" ";out<<"\n";}
        }
      }
      FlatMatrix<SCAL> a = elmat.Rows(localwbdofs).Cols(localwbdofs) | lh;
      FlatMatrix<SCAL> b = elmat.Rows(localwbdofs).Cols(localintdofs) | lh;
      FlatMatrix<SCAL> c = elmat.Rows(localintdofs).Cols(localwbdofs) | lh;
      FlatMatrix<SCAL> d = elmat.Rows(localintdofs).Cols(localintdofs) | lh;
      FlatMatrix<SCAL> het (sizew, sizei, lh);
      FlatMatrix<SCAL> he (sizei, sizew, lh);
	  

      if (sizei)
	{      
          RegionTimer regcompute (timer3);
          regcompute.AddFlops (sizei*sizei*sizei + 2*sizei*sizei*sizew);


          bool stable=false;
          if constexpr(std::is_same_v<SCAL,double> && std::is_same_v<TV,double>) {
            const char *mode=std::getenv("NGSOLVE_BDDC_LOCAL_ALGEBRA");
            stable=(!mode || std::string(mode)!="legacy");
            if(stable) {
              // This branch is only for the exactly symmetric GPU element contract.
              // Reject invalid input; do not average either the element or coarse matrix.
              for(int i=0;i<elmat.Height();++i) for(int j=0;j<elmat.Width();++j)
                if(!std::isfinite(elmat(i,j)) || elmat(i,j)!=elmat(j,i))
                  throw Exception("stable BDDC requires finite exactly symmetric element input");
              FlatMatrix<double> L(sizei,sizei,lh), Linv(sizei,sizei,lh), X(sizei,sizew,lh);
              L=0.;Linv=0.;X=0.;
              for(int i=0;i<sizei;++i) for(int j=0;j<=i;++j) {
                double v=d(i,j);
                for(int k=0;k<j;++k) v-=L(i,k)*L(j,k);
                if(i==j) {
                  if(!(v>0.) || !std::isfinite(v)) throw Exception("stable BDDC local Cholesky pivot is not positive finite");
                  L(i,j)=std::sqrt(v);
                } else L(i,j)=v/L(j,j);
              }
              // Solve D X = C directly, without multiplying by an explicit inverse.
              for(int j=0;j<sizew;++j) {
                for(int i=0;i<sizei;++i) {
                  double v=c(i,j);for(int k=0;k<i;++k) v-=L(i,k)*X(k,j);
                  X(i,j)=v/L(i,i);
                }
                for(int i=sizei-1;i>=0;--i) {
                  double v=X(i,j);for(int k=i+1;k<sizei;++k) v-=L(k,i)*X(k,j);
                  X(i,j)=v/L(i,i);
                }
              }
              he=-X;
              a+=b*he; // Raw full Schur complement: no post-hoc symmetrization.
              for(int k=0;k<sizei;++k) he.Row(k)*=el2ifweight[k];
              if(!bfa->SymmetricStorage()) het=Trans(he);
              // Inner inverse required by BDDC, formed from the same stable factor.
              for(int j=0;j<sizei;++j) for(int i=0;i<sizei;++i) {
                double v=(i==j)?1.:0.;for(int k=0;k<i;++k) v-=L(i,k)*Linv(k,j);
                Linv(i,j)=v/L(i,i);
              }
              for(int i=0;i<sizei;++i) for(int j=0;j<sizei;++j) {
                double v=0.;for(int k=0;k<sizei;++k) v+=Linv(k,i)*Linv(k,j);
                d(i,j)=v;
              }
            }
          }
          if(!stable) {
          CalcInverse (d);
          
	  if (sizew)
	    {
              he = -d*c;
              a += b*he;
	      //R * E
	      for (size_t k = 0; k < sizei; k++)
		he.Row(k) *= el2ifweight[k]; 

	      if (!bfa->SymmetricStorage())
		{
                  het = -b*d;
                  
		  //E * R^T
		  for (size_t l = 0; l < sizei; l++)
		    het.Col(l) *= el2ifweight[l];
		}
	    }

          }
	  //R * A_ii^(-1) * R^T
	  for (size_t k = 0; k < sizei; k++) d.Row(k) *= el2ifweight[k]; 
	  for (size_t l = 0; l < sizei; l++) d.Col(l) *= el2ifweight[l]; 
	}

      RegionTimer regadd (timer2);
      
      FlatArray<int> wbdofs(localwbdofs.Size(), lh);
      FlatArray<int> intdofs(localintdofs.Size(), lh);   
      wbdofs = dnums[localwbdofs];
      intdofs = dnums[localintdofs];



      if constexpr(std::is_same_v<SCAL,double> && std::is_same_v<TV,double>) {
        const char *base=std::getenv("NGSOLVE_BDDC_TRACE_PREFIX");
        if(base && id.Nr()==68046) {
          std::ofstream out(std::string(base)+"_schur.txt");out<<std::setprecision(17);
          for(int i=0;i<sizew;++i){for(int j=0;j<sizew;++j)out<<a(i,j)<<" ";out<<"\n";}
        }
      }
      for (int j = 0; j < intdofs.Size(); j++)
        weight[intdofs[j]] += el2ifweight[j];
      
      sparse_harmonicext->AddElementMatrix(intdofs,wbdofs,he);
      
      if (!bfa->SymmetricStorage())
        sparse_harmonicexttrans->AddElementMatrix(wbdofs,intdofs,het);
      
      sparse_innersolve -> AddElementMatrix(intdofs,intdofs,d);

      dynamic_pointer_cast<SparseMatrix<SCAL,TV,TV>>(pwbmat)
        ->AddElementMatrix(wbdofs,wbdofs,a);
      if (coarse)
        dynamic_pointer_cast<Preconditioner>(inv)->AddElementMatrix(wbdofs,a,id,lh);
    }


    
    void Finalize()
    {
      static Timer timer ("BDDC Finalize");
      RegionTimer reg(timer);

      // auto fes = bfa->GetFESpace();
      int ndof = fes->GetNDof();      

      if (!local)
        if (auto pd = fes->GetParallelDofs(); pd)
          pd -> AllReduceDofData (weight, NG_MPI_SUM);
      
      ParallelFor (weight.Size(),
                   [&] (size_t i)
                   {
                     if (weight[i]) weight[i] = 1.0/weight[i];
                   });

      ParallelFor (sparse_innersolve->Height(),
                   [&] (size_t i)
                   {
                     FlatArray cols = sparse_innersolve -> GetRowIndices(i);
                     FlatVector<SCAL> values = sparse_innersolve->GetRowValues(i);
                     double wi = weight[i];
                     for (int j = 0; j < cols.Size(); j++)
                       values(j) *= wi * weight[cols[j]];
                   }, TasksPerThread(5));

      ParallelFor (sparse_harmonicext->Height(),
                   [&] (size_t i)
                   {
                     sparse_harmonicext->GetRowValues(i) *= weight[i];                     
                   }, TasksPerThread(5));
      
      if (!bfa->SymmetricStorage())
        {
          ParallelFor (// sparse_harmonicexttrans->Height(),
                       sparse_harmonicexttrans->GetBalancing(),
                       [&] (size_t i)
                       {
                         FlatArray rowind = sparse_harmonicexttrans->GetRowIndices(i);
                         FlatVector<SCAL> values = sparse_harmonicexttrans->GetRowValues(i);
                         for (int j = 0; j < rowind.Size(); j++)
                           values[j] *= weight[rowind[j]];
                       }, TasksPerThread(5));
        }
      
      // now generate wire-basked solver

      if (block)
	{
          if (coarse)
            throw Exception("combination of coarse and block not implemented! ");

	  //Smoothing Blocks
	  Flags flags;
	  flags.SetFlag("eliminate_internal");
	  flags.SetFlag("subassembled");
          if (blocktype != "")
            flags.SetFlag ("blocktype", blocktype);
	  cout << IM(3) << "call Create Smoothing Blocks of " << bfa->GetFESpace()->GetName() << endl;
	  shared_ptr<Table<int>> blocks = (bfa->GetFESpace()->CreateSmoothingBlocks(flags));
	  cout << IM(3) << "has blocks" << endl << endl;
          // cout << "blocks = " << endl << *blocks << endl;
	  // *testout << "pwbmat = " << endl << *pwbmat << endl;
	  cout << IM(3) << "call block-jacobi inverse" << endl;

	  inv = sparse_pwbmat->CreateBlockJacobiPrecond(blocks, 0, 0, 0);
	  // inv = dynamic_cast<BaseSparseMatrix*> (pwbmat)->CreateJacobiPrecond(wb_free_dofs);

	  cout << IM(3) << "has inverse" << endl << endl;
	  // *testout << "blockjacobi = " << endl << *inv << endl;
	  
	  //Coarse Grid of Wirebasket
	  cout << IM(3) << "call directsolverclusters inverse" << endl;
	  auto clusters = bfa->GetFESpace()->CreateDirectSolverClusters(flags);
	  cout << IM(3) << "has clusters" << endl << endl;

          // cout << "clusters = " << endl << *clusters << endl;
	  cout << IM(3) << "call coarse wirebasket grid inverse" << endl;
          if (clusters)
            inv_coarse = pwbmat->InverseMatrix(clusters);
	  cout << IM(3) << "has inverse" << endl << endl;
	  
	  tmp = make_shared<VVector<>>(ndof);
	  tmp2 = make_shared<VVector<>>(ndof);
	}
      else
	{
	  if (bfa->GetFESpace()->IsParallel() && !local)
	    {
	      shared_ptr<ParallelDofs> pardofs = bfa->GetFESpace()->GetParallelDofs();

	      pwbmat = make_shared<ParallelMatrix> (pwbmat, pardofs);
	      pwbmat -> SetInverseType (inversetype);

#ifdef HYPRE
	      if (hypre)
		inv = make_shared<HyprePreconditioner> (*pwbmat, wb_free_dofs);
	      else
#endif
                if (coarse)
                {
                  dynamic_pointer_cast<Preconditioner>(inv) -> FinalizeLevel(pwbmat.get());
                }
                else
                  inv = pwbmat -> InverseMatrix (wb_free_dofs);

	      tmp = make_unique<ParallelVVector<TV>>(pardofs);
	      innersolve =
                ComposeOperators(make_shared<ParallelMatrix> (innersolve, pardofs, pardofs, C2D),
                                 make_shared<CumulationOperator> (pardofs));
	      innersolve =
                ComposeOperators(make_shared<CumulationOperator> (pardofs), innersolve);
              
	      harmonicext =
                ComposeOperators(make_shared<CumulationOperator> (pardofs),
                                 make_shared<ParallelMatrix> (harmonicext, pardofs, pardofs, C2D));
              
	      if (harmonicexttrans)
		harmonicexttrans = ComposeOperators(make_shared<ParallelMatrix> (harmonicexttrans, pardofs, pardofs, C2D),
                                                    make_shared<CumulationOperator> (pardofs));
	    }
	  else
	    {

              int cntfreedofs = 0;
              for (int i = 0; i < wb_free_dofs->Size(); i++)
                if (wb_free_dofs->Test(i)) cntfreedofs++;

              if (coarse)
              {
                cout << IM(3) << "call wirebasket preconditioner finalize ( with " << cntfreedofs
                     << " free dofs out of " << pwbmat->Height() << " )" << endl;
                // throw Exception("combination of coarse and block not implemented! ");
                dynamic_pointer_cast<Preconditioner>(inv) -> FinalizeLevel(pwbmat.get());
              }
              else
              {
                cout << IM(3) << "call wirebasket inverse ( with " << cntfreedofs
                     << " free dofs out of " << pwbmat->Height() << " )" << endl;
                if constexpr(std::is_same_v<SCAL,double> && std::is_same_v<TV,double>)
                  inv = coarse_cache->Build(sparse_pwbmat,wb_free_dofs,inversetype,symbolic_cache_enabled);
                else
                  inv = pwbmat->InverseMatrix(wb_free_dofs);
              }
	      cout << IM(3) << "has inverse" << endl;
	      tmp = make_unique<VVector<TV>>(ndof);
	    }
	}
    }

    ~BDDCMatrix()  { } 


    VecFormat RowFormat () const override { return bfa->GetMatrix().ColFormat(); }
    VecFormat ColFormat () const override { return bfa->GetMatrix().RowFormat(); }

    int VHeight() const override { return bfa->GetMatrix().VHeight(); }
    int VWidth() const override { return bfa->GetMatrix().VHeight(); }

    
    void Mult (const BaseVector & x, BaseVector & y) const override
    {
      static Timer timer ("Apply BDDC preconditioner");
      static Timer timerifs ("Apply BDDC preconditioner - apply ifs");
      static Timer timerwb ("Apply BDDC preconditioner - wb solve");
      static Timer timerharmonicext ("Apply BDDC preconditioner - harmonic extension");
      static Timer timerharmonicexttrans ("Apply BDDC preconditioner - harmonic extension trans");
      

      RegionTimer reg (timer);

      x.Distribute();
      y = x;
      
      timerharmonicexttrans.Start();

      if (bfa->SymmetricStorage())
	y += Transpose(*harmonicext) * x; 
      else
	y += *harmonicexttrans * x;

      timerharmonicexttrans.Stop();

      timerwb.Start();
      *tmp = 0;
      if (block)
	{
          if (coarse)
            throw Exception("combination of coarse and block not implemented! ");
	  if (true) //GS
	    {
	      dynamic_cast<BaseBlockJacobiPrecond*>(inv.get())->GSSmoothResiduum (*tmp, y, *tmp2 ,1);
	      
	      if (inv_coarse)
		*tmp += (*inv_coarse) * *tmp2; 
	      dynamic_cast<BaseBlockJacobiPrecond*>(inv.get())->GSSmoothBack (*tmp, y);
	    }
	  else
	    { //jacobi only (old)
	      *tmp = (*inv) * y;
	      *tmp += (*inv_coarse) * y; 
	    }
	}
      else
	{
          *tmp = (*inv) * y;
	}
      timerwb.Stop();

      timerifs.Start();
      // tmp->Distribute(); 
      *tmp += *innersolve * x;
      timerifs.Stop();

      timerharmonicext.Start();

      // tmp->Cumulate();
      y = *tmp;
      y += *harmonicext * *tmp;

      timerharmonicext.Stop();

      y.Cumulate();
    }

    // the operator applied by Mult, as a composition:
    //   (I + E) ( inv (I + E^T) + innersolve )
    shared_ptr<BaseMatrix> CreateDeviceMatrix() const override
    {
      if (block)   // Gauss-Seidel variant: no composition, apply on the host
        return BaseMatrix::CreateDeviceMatrix();
      shared_ptr<BaseMatrix> id = make_shared<IdentityMatrix> (VHeight(), IsComplex());
      shared_ptr<BaseMatrix> ext = id + harmonicext;
      shared_ptr<BaseMatrix> exttrans =
        id + (bfa->SymmetricStorage() ? TransposeOperator (harmonicext) : harmonicexttrans);
      shared_ptr<BaseMatrix> op = ext * (inv * exttrans + innersolve);
      return op->CreateDeviceMatrix();
    }
    
  };

  
  BASE_BDDCPreconditioner :: 
  BASE_BDDCPreconditioner (shared_ptr<BilinearForm> abfa, const Flags & aflags,
                           const string aname)
    : Preconditioner (abfa, aflags, aname)
  { ; } 


  DocInfo BASE_BDDCPreconditioner :: GetDocu ()
  {
    DocInfo docu = Preconditioner::GetDocu();
    docu.short_docu = "element-level BDDC preconditioner.";
    docu.long_docu =
      R"raw_string(TODO
)raw_string";      

    docu.Arg("coarsetype") = "direct\n"
      "  preconditioner for wirebasket system, available: 'direct', 'h1amg'";
    docu.Arg("coarseflags") = "{}\n"
      "  flags for coarse preconditioner";
    docu.Arg("inverse") = "sparsecholesky\n"
      "  inverse type for the wirebasket system, available: 'sparsecholesky', 'pardiso', 'hypre'";
    
    return docu;    
  }
  
  shared_ptr<Preconditioner> BASE_BDDCPreconditioner :: Create (shared_ptr<BilinearForm> bfa, const Flags & cflags) const
  {
    Flags allflags{flags};
    // allflags += cflags;
    allflags.Update (cflags); // needs checking

    if (auto bfa_d = dynamic_pointer_cast<T_BilinearForm<double>> (bfa))
      return make_shared<BDDCPreconditioner<double>> (bfa, allflags);
    if (auto bfa_c = dynamic_pointer_cast<T_BilinearForm<Complex>> (bfa))
      return make_shared<BDDCPreconditioner<Complex>> (bfa, allflags);
    return nullptr;
  }
  

  
  template <class SCAL, class TV>
  BDDCPreconditioner<SCAL, TV> ::
  BDDCPreconditioner (shared_ptr<BilinearForm> abfa, const Flags & aflags,
                      const string aname)
    : BASE_BDDCPreconditioner (abfa, aflags, aname)
  {
    bfa = dynamic_pointer_cast<S_BilinearForm<SCAL>> (abfa);
    // bfa -> SetPreconditioner (this);
    inversetype = flags.GetStringFlag("inverse", "sparsecholesky");
    coarsetype = flags.GetStringFlag("coarsetype", "none");
    if(coarsetype=="myamg_hcurl")
      (dynamic_pointer_cast<HCurlHighOrderFESpace>(bfa->GetFESpace()))->DoCouplingDofUpgrade(false);
    if (flags.GetDefineFlag("refelement")) Exception ("refelement - BDDC not supported");
    block = flags.GetDefineFlag("block");
    hypre = flags.GetDefineFlag("usehypre");
    // pre = NULL;
    if (bfa)
      fes = bfa->GetFESpace();
  }
  
  template <class SCAL, class TV>
  void BDDCPreconditioner<SCAL, TV> ::
  InitLevel (shared_ptr<BitArray> _freedofs) 
    {
      freedofs = _freedofs;
      /*
      if (additional_dirichlet_constraints)
        {
          BitArray dofs = bfa->GetFESpace()->GetDofs(*additional_dirichlet_constraints);
          dofs.Invert();
          dofs.And(*freedofs);
          freedofs = make_shared<BitArray>(std::move(dofs));
        }
      */
      if (additional_dirichlet_boundaries.Size())
        {
          freedofs = make_shared<BitArray>(*freedofs);
          for (auto dbc : additional_dirichlet_boundaries)
            {
              Region reg(ma, dbc.vbn.vb, dbc.vbn.name);
              BitArray dofs = bfa->GetFESpace()->GetDofs(reg, dbc.proxy->Evaluator().get());
              dofs.Invert();
              freedofs->And(dofs);
            }
        }

      if(pre && pre->ResetIfUnchanged(freedofs)) return;
      auto previous=pre;
      pre = make_shared<BDDCMatrix<SCAL,TV>>(bfa, freedofs, flags, inversetype, coarsetype, block, hypre);
      pre->AdoptCache(previous);
      pre -> SetHypre (hypre);
    }


  template <class SCAL, class TV>
  void BDDCPreconditioner<SCAL, TV> ::
  FinalizeLevel (const BaseMatrix *)
  {
    pre -> Finalize();
    if (test) Test();
    timestamp = bfa->GetTimeStamp();      
  }


  template <class SCAL, class TV>
  void BDDCPreconditioner<SCAL, TV> ::
  AddElementMatrix (FlatArray<int> dnums,
		    FlatMatrix<SCAL> elmat,
		    ElementId id, 
		    LocalHeap & lh)
  {
    // auto fes = bfa->GetFESpace();
    int used = 0;
    for (int i : Range(dnums))
      if (IsRegularDof(dnums[i]) && freedofs->Test(dnums[i])) used++;
    
    FlatArray<int> compress(used, lh);
    int cnt = 0;
    for (int i : Range(dnums))
      if (IsRegularDof(dnums[i]) && freedofs->Test(dnums[i]))
        compress[cnt++] = i;

    FlatArray<int> hdnums(used, lh);
    FlatMatrix<SCAL> helmat(used,used, lh);
    hdnums = dnums[compress];
    helmat = elmat.Rows(compress).Cols(compress);
    
    if (L2Norm (helmat) != 0)
      pre -> AddMatrix(helmat, hdnums, id, lh);
  }


  template <class SCAL, class TV>
  const BaseMatrix & BDDCPreconditioner<SCAL, TV> ::
  GetMatrix() const
  {
    if (!pre)
      ThrowPreconditionerNotReady();        
    return *pre;
  }

  template <class SCAL, class TV>  
  shared_ptr<BaseMatrix> BDDCPreconditioner<SCAL, TV> ::
  GetMatrixPtr()
  {
    if (!pre)
      ThrowPreconditionerNotReady();        
    return pre;
  }
  
  
  template <class SCAL, class TV>
  void BDDCPreconditioner<SCAL, TV> ::
  Mult (const BaseVector & x, BaseVector & y) const
  {
    y = 0.0;
    pre -> MultAdd (1, x, y);
  }


  template <class SCAL, class TV>
  void BDDCPreconditioner<SCAL, TV> ::
  MultAdd (double s, const BaseVector & x, BaseVector & y) const
  {
    pre -> MultAdd (s, x, y);
  }






  template class BDDCPreconditioner<double>;
  template class BDDCPreconditioner<double, Complex>;


  template <>
  shared_ptr<Preconditioner> RegisterPreconditioner<BDDCPreconditioner<double>>::
  CreateBF(shared_ptr<BilinearForm> bfa, const Flags & flags, const string & name)
  {
    // cout << "complex bddc ? " << bfa->GetFESpace()->IsComplex() << endl;
    if (bfa->GetFESpace()->IsComplex())
      return make_shared<BDDCPreconditioner<Complex>> (bfa, flags, name);
    else
      return make_shared<BDDCPreconditioner<double>> (bfa, flags, name);
  }

  static RegisterPreconditioner<BDDCPreconditioner<double> > initpre ("cache_bddc");
  static RegisterPreconditioner<BDDCPreconditioner<Complex> > initpre2 ("cache_bddcc");
  static RegisterPreconditioner<BDDCPreconditioner<double,Complex> > initpre3 ("cache_bddcrc");
}
