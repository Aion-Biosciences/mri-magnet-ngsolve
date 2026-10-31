// Expose owned FP64 values for direct scatter in NGSolve's native GPU CSR.
// Native graph construction and SpMV kernels are retained without modification.
#include <comp.hpp>
#include <device_sparsematrix.hpp>
#include <pybind11/pybind11.h>
#include <atomic>

namespace py=pybind11;
using namespace ngla;

namespace {
class ResidentCSR : public DeviceSparseMatrix<double> {
  shared_ptr<SparseMatrixTM<double>> source;
  uintptr_t pointer=0;
  uint64_t generation=0;
  bool initially_zero=true;
  mutable std::atomic<uint64_t> device_entries{0},host_entries{0};
  void CheckApply(const BaseVector&x,const BaseVector&y)const {
    if(!generation)throw Exception("Resident CSR has no assembled numerical generation");
    bool gpu=dynamic_cast<const DeviceVector<double>*>(&x)&&dynamic_cast<const DeviceVector<double>*>(&y);
    (gpu?device_entries:host_entries).fetch_add(1,std::memory_order_relaxed);
  }
public:
  ResidentCSR(shared_ptr<SparseMatrixTM<double>> mat)
    :DeviceSparseMatrix<double>(*mat,bool(dynamic_pointer_cast<SparseMatrixSymmetric<double>>(mat))),source(mat) {
    pointer=dev_values.Raw()->DevicePtr();
    if(!pointer||pointer%alignof(double))throw Exception("Resident CSR requires aligned CUDA storage");
    if(!device->HasFloat64())throw Exception("Resident CSR requires FP64 CUDA support");
    for(double v:source->GetValues())if(v!=0.){initially_zero=false;break;}
    // Native storage owns its values and graph for the full operator lifetime.
    // The GPU element scatter writes directly to this existing allocation.
    queue->Finish();
  }
  ~ResidentCSR()override {try{queue->Finish();}catch(...) { }}
  uintptr_t ValuesPointer()const{return pointer;}
  void DownloadHostMirror(){
    queue->Finish();dev_values.D2H(source->GetValues().Data(),nze);
  }
  void Updated(uint64_t next,uintptr_t current_pointer) {
    if(next!=generation+1)throw Exception("Resident CSR generation is stale or out of sequence");
    if(current_pointer!=pointer)throw Exception("Resident CSR GPU allocation changed: rebuild the graph adapter");
    if(source->VHeight()!=int(height)||source->VWidth()!=int(width)||source->AsVector().Size()!=nze)
      throw Exception("Resident CSR host graph shape changed");
    dev_values.Raw()->NoteWrite();generation=next;
  }
  void Mult(const BaseVector&x,BaseVector&y)const override {
    CheckApply(x,y);DeviceSparseMatrix<double>::Mult(x,y);
  }
  void MultTrans(const BaseVector&x,BaseVector&y)const override {
    CheckApply(x,y);DeviceSparseMatrix<double>::MultTrans(x,y);
  }
  void MultAdd(double s,const BaseVector&x,BaseVector&y)const override {
    CheckApply(x,y);DeviceSparseMatrix<double>::MultAdd(s,x,y);
  }
  void MultTransAdd(double s,const BaseVector&x,BaseVector&y)const override {
    CheckApply(x,y);DeviceSparseMatrix<double>::MultTransAdd(s,x,y);
  }
  OperatorInfo GetOperatorInfo()const override {
    return OperatorInfo("Resident FP64 CSR (native NGSolve SpMV, live GPU-assembled values)",VHeight(),VWidth());
  }
  py::dict Stats()const {
    py::dict r;
    r["generation"]=generation;r["live_device_pointer"]=pointer;r["graph_allocations"]=1;r["graph_uploads"]=1;
    r["initial_host_values_upload_bytes"]=nze*sizeof(double);
    r["initial_host_values_are_zero"]=initially_zero;
    r["initial_zero_values_upload_bytes"]=initially_zero?nze*sizeof(double):0;
    r["csr_values_reupload_bytes"]=0;r["csr_reuploads_avoided"]=generation;
    r["csr_reupload_bytes_avoided"]=generation*nze*sizeof(double);
    r["device_apply_entry_calls"]=device_entries.load();r["host_apply_entry_calls"]=host_entries.load();
    r["nnz"]=nze;r["height"]=height;r["width"]=width;r["symmetric_storage"]=symmetric;
    r["precision"]="float64";r["spmv"]="unchanged native DeviceSparseMatrix<double>";
    r["value_ownership"]="native DeviceSparseMatrix owns CUDA values; assembly scatters directly into its allocation";
    r["stream_ordering"]="assembly finishes native default queue before generation publication; native SpMV uses same queue";
    return r;
  }
};
}

PYBIND11_MODULE(gpu_resident_csr,m) {
  py::class_<ResidentCSR,BaseMatrix,shared_ptr<ResidentCSR>>(m,"ResidentCSR")
    .def("updated",&ResidentCSR::Updated).def("stats",&ResidentCSR::Stats)
    .def_property_readonly("values_pointer",&ResidentCSR::ValuesPointer)
    .def("download_host_mirror",&ResidentCSR::DownloadHostMirror);
  m.def("from_host_graph",[](shared_ptr<BaseMatrix> mat){
    auto scalar=dynamic_pointer_cast<SparseMatrixTM<double>>(mat);
    if(!scalar)throw Exception("Resident CSR supports real scalar sparse matrices only");
    return make_shared<ResidentCSR>(scalar);
  });
  m.def("_symmetric_fixture",[]()->shared_ptr<BaseMatrix>{
    Array<int> rows,cols;Array<double> values;
    for(int i=0;i<5;i++){
      if(i){rows.Append(i);cols.Append(i-1);values.Append(-.2);}
      rows.Append(i);cols.Append(i);values.Append(2.+i);
    }
    auto lower=SparseMatrixTM<double>::CreateFromCOO(rows,cols,values,5,5);
    return make_shared<SparseMatrixSymmetric<double>>(*lower);
  });
}
