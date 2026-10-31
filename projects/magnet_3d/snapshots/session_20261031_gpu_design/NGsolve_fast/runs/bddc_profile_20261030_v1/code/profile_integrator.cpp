// Profiling-only forwarding wrapper. Original BFI performs all numerical work.
#include <comp.hpp>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <array>
#include <ctime>
#include <cstdint>

namespace py = pybind11;
using namespace ngcomp;
using namespace ngfem;
using namespace ngbla;
using namespace ngcore;

namespace {
constexpr int max_integrators=16, max_threads=512;
struct alignas(64) Counters {
  double linearized_s=0, matrix_s=0;
  uint64_t linearized_calls=0, matrix_calls=0;
};
std::array<std::array<Counters,max_threads>,max_integrators> counters;
bool timing_enabled=true;
double now_seconds() {
  timespec t; clock_gettime(CLOCK_REALTIME,&t);
  return double(t.tv_sec)+1e-9*double(t.tv_nsec);
}
int thread_slot() {
  int tid=TaskManager::GetThreadId();
  if (tid<0) return max_threads-1;
  if (tid>=max_threads-1) throw Exception("Profile wrapper thread limit exceeded");
  return tid;
}
struct Scope {
  Counters *counter=nullptr;
  double started=0;
  bool linearized;
  Scope(int id,bool linear) : linearized(linear) {
    if(timing_enabled) {counter=&counters[id][thread_slot()];started=now_seconds();}
  }
  ~Scope() {
    if(!counter) return;
    double elapsed=now_seconds()-started;
    if(linearized) {counter->linearized_s+=elapsed;counter->linearized_calls++;}
    else {counter->matrix_s+=elapsed;counter->matrix_calls++;}
  }
};

class ProfileBFI : public BilinearFormIntegrator {
  shared_ptr<BilinearFormIntegrator> inner;
  int id;
public:
  ProfileBFI(shared_ptr<BilinearFormIntegrator> original,int index) : inner(original),id(index) {
    if(id<0 || id>=max_integrators) throw Exception("Profile wrapper integrator limit exceeded");
    if(inner->VB()!=VOL || inner->SkeletonForm() || inner->IntegrationAlongCurve())
      throw Exception("Profiling wrapper supports the current volume-only D05 form");
    SetDefinedOn(inner->GetDefinedOn());
    SetDefinedOnElements(inner->GetDefinedOnElements());
    SetIntegrationOrder(inner->GetIntegrationOrder());
    SetBonusIntegrationOrder(inner->GetBonusIntegrationOrder());
    SetSimdEvaluate(inner->SimdEvaluate());
    SetDeformation(inner->GetDeformation());
  }
  VorB VB() const override {return inner->VB();}
  xbool IsSymmetric() const override {return inner->IsSymmetric();}
  int DimFlux() const override {return inner->DimFlux();}
  int DimElement() const override {return inner->DimElement();}
  int DimSpace() const override {return inner->DimSpace();}
  int GetDimension() const override {return inner->GetDimension();}
  DGFormulation GetDGFormulation() const override {return inner->GetDGFormulation();}
  void CheckElement(const FiniteElement &fel) const override {inner->CheckElement(fel);}
  string Name() const override {return "Profile("+inner->Name()+")";}
  void CalcElementMatrix(const FiniteElement &fel,const ElementTransformation &trafo,
                         FlatMatrix<double> mat,LocalHeap &lh) const override {
    Scope scope(id,false);inner->CalcElementMatrix(fel,trafo,mat,lh);
  }
  void CalcElementMatrixAdd(const FiniteElement &fel,const ElementTransformation &trafo,
                            FlatMatrix<double> mat,bool &symmetric,LocalHeap &lh) const override {
    Scope scope(id,false);inner->CalcElementMatrixAdd(fel,trafo,mat,symmetric,lh);
  }
  void CalcLinearizedElementMatrix(const FiniteElement &fel,const ElementTransformation &trafo,
                                   FlatVector<double> phi,FlatMatrix<double> mat,LocalHeap &lh) const override {
    Scope scope(id,true);inner->CalcLinearizedElementMatrix(fel,trafo,phi,mat,lh);
  }
};
}

PYBIND11_MODULE(profile_integrator,m) {
  m.doc()="Timing wrapper for existing real volume BFIs, preserving original integrator evaluation";
  m.def("wrap_integrators",[](shared_ptr<BilinearForm> form) {
    std::vector<shared_ptr<BilinearFormIntegrator>> result;
    int id=0;
    for(auto inner:form->Integrators()) result.push_back(make_shared<ProfileBFI>(inner,id++));
    return result;
  });
  m.def("reset",[](){for(auto &a:counters) for(auto &c:a) c=Counters{};});
  m.def("set_enabled",[](bool enabled){timing_enabled=enabled;});
  m.def("snapshot",[](){
    py::list rows;
    for(int id=0;id<max_integrators;id++) {
      double linear=0,matrix=0;uint64_t lc=0,mc=0;py::list threads;
      for(int tid=0;tid<max_threads;tid++) {
        auto &c=counters[id][tid];
        if(!(c.linearized_calls+c.matrix_calls)) continue;
        linear+=c.linearized_s;matrix+=c.matrix_s;lc+=c.linearized_calls;mc+=c.matrix_calls;
        py::dict r;r["thread_slot"]=tid;r["linearized_seconds"]=c.linearized_s;
        r["matrix_seconds"]=c.matrix_s;r["linearized_calls"]=c.linearized_calls;r["matrix_calls"]=c.matrix_calls;
        threads.append(r);
      }
      if(!(lc+mc)) continue;
      py::dict row;row["integrator"]=id;row["linearized_seconds_sum"]=linear;row["matrix_seconds_sum"]=matrix;
      row["linearized_calls"]=lc;row["matrix_calls"]=mc;row["threads"]=threads;rows.append(row);
    }
    py::dict result;result["clock"]="CLOCK_REALTIME";result["semantics"]="Sum of per-thread elapsed BFI call times; not additive wall time with more than one thread";
    result["integrators"]=rows;return result;
  });
}
