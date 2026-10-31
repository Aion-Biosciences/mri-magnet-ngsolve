// FP64 CUDA coarse factorization for the D05 symmetric scalar-potential problem.
// Uses NVIDIA cuDSS under its installed license. See cudss_LICENSE.txt for the
// required NVIDIA disclaimer and U.S. Government End Users Notice.
#include <comp.hpp>
#include <sparsecholesky.hpp>
#include <devicevector.hpp>
#include <gpukernel.hpp>
#include <cudss.h>
#include <atomic>
#include <mutex>
#include <sstream>
#include <vector>
#include <cstring>
#include <time.h>
#include <fstream>
#include <iomanip>
#include <cstdlib>
#include <unistd.h>

namespace ngs_cuda { extern cudaStream_t ngs_cuda_stream; }
using namespace ngla;
using namespace ngcomp;
namespace {
void Check(cudssStatus_t s, const char *where) {
  if(s != CUDSS_STATUS_SUCCESS)
    throw Exception(std::string("cuDSS ")+where+" status="+std::to_string(int(s)));
}
void Cuda(cudaError_t s, const char *where) {
  if(s != cudaSuccess) throw Exception(std::string(where)+": "+cudaGetErrorString(s));
}
double Now() { timespec t;clock_gettime(CLOCK_REALTIME,&t);return t.tv_sec+1e-9*t.tv_nsec; }
struct Stats {
  uint64_t analyses=0,factors=0,refactors=0,solves=0,constructors=0,device_applies=0,host_applies=0;
  uint64_t n=0,nnz=0,factor_nnz=0;
  uint64_t device_free_bytes=0,device_total_bytes=0;
  double analysis_s=0,factor_s=0,factor_gpu_s=0,values_upload_s=0;
} stats;
std::mutex stats_mutex;
std::atomic<uint64_t> diagnostic_sequence{0};
template<class F> void Record(F f) { std::lock_guard<std::mutex> l(stats_mutex);f(stats); }

struct State {
  shared_ptr<const SparseMatrixTM<double>> source;
  shared_ptr<ngs_gpu::Device> device;
  shared_ptr<ngs_gpu::Queue> queue;
  shared_ptr<ngs_gpu::Kernel> gather,scatter;
  ngs_gpu::TypedBuffer<int> rows,cols,project;
  ngs_gpu::TypedBuffer<double> values,rhs,solution;
  std::vector<int> hrows,hcols,hproject,fullcols;
  std::vector<size_t> offsets,twin_offsets,fullrows;
  std::vector<unsigned char> mask;
  std::vector<double> hvalues;
  int n=0,fulln=0;
  cudssHandle_t handle=nullptr;
  cudssConfig_t config=nullptr;
  cudssData_t data=nullptr;
  cudssMatrix_t a=nullptr,x=nullptr,b=nullptr;
  bool factored=false;

  State(shared_ptr<const SparseMatrixTM<double>> src,shared_ptr<BitArray> inner):source(src) {
    device=GetGpuDevice();queue=device->DefaultQueue();
    if(!device->HasFloat64() || !device->NewBuffer<double>(1).Raw()->DevicePtr())
      throw Exception("cuDSS requires a CUDA FP64 device; CPU fallback is forbidden");
    bool symmetric_storage=dynamic_cast<const SparseMatrixSymmetric<double>*>(source.get())!=nullptr;
    fulln=source->VHeight();if(source->VWidth()!=fulln)throw Exception("cuDSS requires square matrix");
    std::vector<int> embed(fulln,-1);mask.resize(fulln);
    for(int i=0;i<fulln;i++) if(!inner || inner->Test(i)) { mask[i]=1;embed[i]=n++;hproject.push_back(i); }
    if(!n)throw Exception("cuDSS received empty free subset");
    auto ri=source->GetFirstArray();auto ci=source->GetColIndices();
    fullrows.assign(ri.Data(),ri.Data()+ri.Size());fullcols.assign(ci.Data(),ci.Data()+ci.Size());
    hrows.push_back(0);
    for(int i:hproject) {
      for(size_t k=ri[i];k<ri[i+1];k++) if(ci[k]>=0 && ci[k]<=i && embed[ci[k]]>=0) {
        hcols.push_back(embed[ci[k]]);offsets.push_back(k);
        if(!symmetric_storage) {
          auto pos=source->GetPositionTest(ci[k],i);
          if(pos>=size_t(ci.Size()))throw Exception("cuDSS requires symmetric sparsity pattern");
          twin_offsets.push_back(pos);
        }
      }
      hrows.push_back(int(hcols.size()));
    }
    hvalues.resize(offsets.size());
    rows=device->NewBuffer<int>(hrows.size());cols=device->NewBuffer<int>(hcols.size());
    project=device->NewBuffer<int>(hproject.size());values=device->NewBuffer<double>(offsets.size());
    rhs=device->NewBuffer<double>(n);solution=device->NewBuffer<double>(n);
    rows.H2D(hrows.data(),hrows.size());cols.H2D(hcols.data(),hcols.size());project.H2D(hproject.data(),hproject.size());
    auto lib=device->CompileSource(ngs_gpu::code_gpukernel+R"(
KERNEL(cudss_gather, GLOBAL_IN(int,p), GLOBAL_IN(double,x), GLOBAL(double,b), VALUE(int,n)) {
  int i=GLOBAL_ID_X; if(i<n) b[i]=x[p[i]];
}
KERNEL(cudss_scatter_add, GLOBAL_IN(int,p), GLOBAL_IN(double,x), GLOBAL(double,y), VALUE(int,n), VALUE(double,s)) {
  int i=GLOBAL_ID_X; if(i<n) y[p[i]]+=s*x[i];
}
)");
    gather=lib->GetKernel("cudss_gather");scatter=lib->GetKernel("cudss_scatter_add");
    Check(cudssCreate(&handle),"Create");Check(cudssSetStream(handle,ngs_cuda::ngs_cuda_stream),"SetStream");
    Check(cudssConfigCreate(&config),"ConfigCreate");Check(cudssDataCreate(handle,&data),"DataCreate");
    int zero=0,one=1,threads=TaskManager::GetNumThreads();double epsilon=0;
    Check(cudssConfigSet(config,CUDSS_CONFIG_HYBRID_EXECUTE_MODE,&zero,sizeof(zero)),"disable CPU numeric hybrid");
    Check(cudssConfigSet(config,CUDSS_CONFIG_HYBRID_MEMORY_MODE,&zero,sizeof(zero)),"disable hybrid memory");
    Check(cudssConfigSet(config,CUDSS_CONFIG_IR_N_STEPS,&zero,sizeof(zero)),"disable iterative refinement");
    Check(cudssConfigSet(config,CUDSS_CONFIG_EMULATION_MANTISSA_BIT_COUNT,&zero,sizeof(zero)),"disable FP64 emulation");
    Check(cudssConfigSet(config,CUDSS_CONFIG_HOST_NTHREADS,&threads,sizeof(threads)),"host threads");
    Check(cudssConfigSet(config,CUDSS_CONFIG_PIVOT_EPSILON,&epsilon,sizeof(epsilon)),"disable pivot perturbation");
    Check(cudssConfigSet(config,CUDSS_CONFIG_DETERMINISTIC_MODE,&one,sizeof(one)),"deterministic");
    auto downcast=CUDSS_DOWNCAST_FACTORS_MODE_DISABLED;
    Check(cudssConfigSet(config,CUDSS_CONFIG_DOWNCAST_FACTORS,&downcast,sizeof(downcast)),"disable factor downcast");
    auto matching=CUDSS_MATCHING_ALG_NONE;
    Check(cudssConfigSet(config,CUDSS_CONFIG_MATCHING_ALG,&matching,sizeof(matching)),"disable matching");
    Check(cudssMatrixCreateCsr(&a,n,n,hcols.size(),Ptr(rows),nullptr,Ptr(cols),Ptr(values),
          CUDA_R_32I,CUDA_R_32I,CUDA_R_64F,CUDSS_MTYPE_SPD,CUDSS_MVIEW_LOWER,CUDSS_BASE_ZERO),"MatrixCreateCsr");
    Check(cudssMatrixCreateDn(&b,n,1,n,Ptr(rhs),CUDA_R_64F,CUDSS_LAYOUT_COL_MAJOR),"rhs descriptor");
    Check(cudssMatrixCreateDn(&x,n,1,n,Ptr(solution),CUDA_R_64F,CUDSS_LAYOUT_COL_MAJOR),"solution descriptor");
    Upload();
    double t=Now();Check(cudssExecute(handle,CUDSS_PHASE_ANALYSIS,config,data,a,x,b),"analysis");
    queue->Finish();CheckInfo();
    Record([&](Stats&s){s.analyses++;s.constructors++;s.analysis_s+=Now()-t;s.n=n;s.nnz=hcols.size();});
    Factor();
  }
  template<class T> static void* Ptr(const ngs_gpu::TypedBuffer<T>&buffer) { return reinterpret_cast<void*>(buffer.Raw()->DevicePtr()); }
  void CheckInfo() const {
    int info=0;size_t written=0;
    Check(cudssDataGet(handle,data,CUDSS_DATA_INFO,&info,sizeof(info),&written),"DataInfo");
    if(info)throw Exception("cuDSS device numerical status="+std::to_string(info));
  }
  void Upload() {
    double t=Now();auto vv=source->GetValues();
    double norm=0,diff=0;size_t worst=0;
    for(size_t i=0;i<offsets.size();i++) {
      hvalues[i]=vv[offsets[i]];norm=std::max(norm,std::abs(hvalues[i]));
      if(!twin_offsets.empty()) {
        double d=std::abs(hvalues[i]-vv[twin_offsets[i]]);
        if(d>diff)worst=i;
        diff=std::max(diff,d);
      }
    }
    // Diagnostics only: the original comparison and uploaded values are unchanged.
    double scale=std::max(norm,1e-300);
    bool failed=diff>1e-12*std::max(norm,1e-300);
    uint64_t seq=diagnostic_sequence.fetch_add(1);
    size_t row=0;
    while(row+1<hrows.size() && size_t(hrows[row+1])<=worst)row++;
    int fullrow=hproject.at(row),fullcol=hproject.at(hcols.at(worst));
    double twin=twin_offsets.empty()?hvalues[worst]:vv[twin_offsets[worst]];
    const char*root=std::getenv("NGSOLVE_CUDSS_DIAGNOSTIC_DIR");
    std::string base;bool dumped=false,logged=false;
    if(root && *root) {
      base=std::string(root)+"/coarse_"+std::to_string(getpid())+"_"+std::to_string(seq);
      if(failed) {
        static_assert(sizeof(size_t)==8 && sizeof(int)==4 && sizeof(double)==8);
        auto write=[&](const char*suffix,const void*data,size_t bytes) {
          std::ofstream f(base+suffix,std::ios::binary);f.write(static_cast<const char*>(data),bytes);return bool(f);
        };
        bool a=write("_rowptr.u64",fullrows.data(),fullrows.size()*sizeof(size_t));
        bool b=write("_colind.i32",fullcols.data(),fullcols.size()*sizeof(int));
        bool c=write("_values.f64",vv.Data(),vv.Size()*sizeof(double));
        bool d=write("_projection.i32",hproject.data(),hproject.size()*sizeof(int));
        dumped=a&&b&&c&&d;
      }
      std::ostringstream j;j.precision(17);
      j<<"{\"utc_epoch_s\":"<<Now()<<",\"pid\":"<<getpid()<<",\"sequence\":"<<seq
       <<",\"full_n\":"<<fulln<<",\"free_n\":"<<n<<",\"full_nnz\":"<<fullcols.size()
       <<",\"full_values_count\":"<<vv.Size()<<",\"lower_nnz\":"<<offsets.size()
       <<",\"diff\":"<<diff<<",\"norm\":"<<norm<<",\"relative_asymmetry\":"<<diff/scale
       <<",\"relative_threshold\":1e-12,\"absolute_threshold\":"<<1e-12*scale
       <<",\"worst_full_row\":"<<fullrow<<",\"worst_full_col\":"<<fullcol
       <<",\"lower_value\":"<<hvalues[worst]<<",\"transpose_value\":"<<twin
       <<",\"already_factored\":"<<(factored?"true":"false")
       <<",\"failed\":"<<(failed?"true":"false")<<",\"matrix_dump_saved\":"<<(dumped?"true":"false")
       <<",\"array_format\":\"native little-endian u64/i32/f64; full CSR plus free projection\"}";
      std::ofstream log(std::string(root)+"/symmetry_checks.jsonl",std::ios::app);log<<j.str()<<"\n";logged=bool(log);
      if(failed){std::ofstream meta(base+".json");meta<<j.str()<<"\n";dumped=dumped&&bool(meta);}
    }
    if(failed) {
      std::ostringstream e;e.precision(17);
      e<<"cuDSS requires numerically symmetric values; diff="<<diff<<" norm="<<norm
       <<" relative="<<diff/scale<<" threshold=1e-12; full_row="<<fullrow<<" full_col="<<fullcol
       <<" lower="<<hvalues[worst]<<" transpose="<<twin<<" diagnostic_base="<<base
       <<" dump_saved="<<dumped<<" log_saved="<<logged;
      throw Exception(e.str());
    }
    values.H2D(hvalues.data(),hvalues.size());
    Record([&](Stats&s){s.values_upload_s+=Now()-t;});
  }
  void Factor() {
    Check(cudssSetStream(handle,ngs_cuda::ngs_cuda_stream),"SetStream factor");
    cudaEvent_t start,finish;Cuda(cudaEventCreate(&start),"event create");Cuda(cudaEventCreate(&finish),"event create");
    Cuda(cudaEventRecord(start,ngs_cuda::ngs_cuda_stream),"event start");double t=Now();
    bool refactor=factored;
    Check(cudssExecute(handle,refactor?CUDSS_PHASE_REFACTORIZATION:CUDSS_PHASE_FACTORIZATION,config,data,a,x,b),"numeric factorization");
    Cuda(cudaEventRecord(finish,ngs_cuda::ngs_cuda_stream),"event finish");Cuda(cudaEventSynchronize(finish),"factor sync");
    float ms=0;Cuda(cudaEventElapsedTime(&ms,start,finish),"event duration");
    Cuda(cudaEventDestroy(start),"destroy event");Cuda(cudaEventDestroy(finish),"destroy event");
    CheckInfo();factored=true;
    int64_t fnnz=0;size_t written=0;
    Check(cudssDataGet(handle,data,CUDSS_DATA_LU_NNZ,&fnnz,sizeof(fnnz),&written),"factor nnz");
    size_t available,total;Cuda(cudaMemGetInfo(&available,&total),"device memory info");
    Record([&](Stats&s){s.factors++;s.refactors+=refactor;s.factor_s+=Now()-t;s.factor_gpu_s+=ms*.001;s.factor_nnz=fnnz;s.device_free_bytes=available;s.device_total_bytes=total;});
  }
  void Update(shared_ptr<BitArray> inner) {
    auto ri=source->GetFirstArray();auto ci=source->GetColIndices();
    if(ri.Size()!=fullrows.size() || ci.Size()!=fullcols.size() ||
       std::memcmp(ri.Data(),fullrows.data(),ri.Size()*sizeof(size_t)) ||
       std::memcmp(ci.Data(),fullcols.data(),ci.Size()*sizeof(int)))
      throw Exception("cuDSS Update graph changed: create a new factorization");
    for(int i=0;i<fulln;i++)if(mask[i]!=bool(!inner || inner->Test(i)))
      throw Exception("cuDSS Update free mask changed: create a new factorization");
    queue->Finish();Upload();Factor();
  }
  void MultAdd(double s,const BaseVector&xin,BaseVector&yout) const {
    if(ngs_gpu::IsRecording())throw Exception("cuDSS is not supported inside NGSolve kernel-only graph recording");
    DeviceVectorWrapper<double> xdev(xin,MemType::Device),ydev(yout,MemType::Device);
    queue->Launch(gather,ngs_gpu::Dim3((n+255)/256),ngs_gpu::Dim3(256),
                  {project,xdev.DevArgRO(),rhs,n});
    Check(cudssSetStream(handle,ngs_cuda::ngs_cuda_stream),"SetStream solve");
    Check(cudssExecute(handle,CUDSS_PHASE_SOLVE,config,data,a,x,b),"solve");
    solution.Raw()->NoteWrite();
    queue->Launch(scatter,ngs_gpu::Dim3((n+255)/256),ngs_gpu::Dim3(256),
                  {project,solution,ydev.DevArgRW(),n,s});
    bool device_input=dynamic_cast<const DeviceVector<double>*>(&xin)!=nullptr && dynamic_cast<const DeviceVector<double>*>(&yout)!=nullptr;
    Record([&](Stats&s){s.solves++;s.device_applies+=device_input;s.host_applies+=!device_input;});
  }
  ~State() {
    if(handle) { cudaStreamSynchronize(ngs_cuda::ngs_cuda_stream); }
    if(a)cudssMatrixDestroy(a);if(x)cudssMatrixDestroy(x);if(b)cudssMatrixDestroy(b);
    if(data)cudssDataDestroy(handle,data);if(config)cudssConfigDestroy(config);if(handle)cudssDestroy(handle);
  }
};

class DeviceInverse : public BaseMatrix {
  shared_ptr<State> state;
public:
  explicit DeviceInverse(shared_ptr<State>s):state(s){}
  int VHeight()const override{return state->fulln;}int VWidth()const override{return state->fulln;}
  VecFormat RowFormat()const override{return DeviceVectorFormat<double>(state->fulln,MemType::Device);}
  VecFormat ColFormat()const override{return RowFormat();}
  void MultAdd(double s,const BaseVector&x,BaseVector&y)const override{state->MultAdd(s,x,y);}
  void MultTransAdd(double s,const BaseVector&x,BaseVector&y)const override{MultAdd(s,x,y);}
  OperatorInfo GetOperatorInfo()const override{return OperatorInfo("cuDSS FP64 GPU coarse inverse",VHeight(),VWidth());}
};
class Inverse : public SparseFactorization {
  shared_ptr<State> state;
public:
  Inverse(shared_ptr<const BaseSparseMatrix>mat,shared_ptr<BitArray>inner):SparseFactorization(mat,inner) {
    auto real=dynamic_pointer_cast<const SparseMatrixTM<double>>(mat);
    if(!real)throw Exception("cuDSS supports real scalar FP64 matrices only");
    state=make_shared<State>(real,inner);
  }
  VecFormat RowFormat()const override{return matrix.lock()->ColFormat();}
  VecFormat ColFormat()const override{return matrix.lock()->RowFormat();}
  bool SupportsUpdate()const override{return true;}
  void Update()override{state->Update(inner);}
  void MultAdd(double s,const BaseVector&x,BaseVector&y)const override{state->MultAdd(s,x,y);}
  void MultTransAdd(double s,const BaseVector&x,BaseVector&y)const override{MultAdd(s,x,y);}
  shared_ptr<BaseMatrix>CreateDeviceMatrix()const override{return make_shared<DeviceInverse>(state);}
  OperatorInfo GetOperatorInfo()const override{return OperatorInfo("cuDSS FP64 factorization",VHeight(),VWidth());}
};
struct Register {
  Register(){BaseMatrix::RegisterInverseCreator("cudss",[](shared_ptr<BaseMatrix>m,shared_ptr<BitArray>i,shared_ptr<const Array<int>>c)->shared_ptr<BaseMatrix>{
    if(c)throw Exception("cuDSS clusters are not supported");
    auto sparse=dynamic_pointer_cast<BaseSparseMatrix>(m);if(!sparse)throw Exception("cuDSS requires sparse matrix");
    return make_shared<Inverse>(sparse,i);
  });}
} registration;
}
extern "C" void gpu_coarse_reset_stats(){Record([](Stats&s){s=Stats{};});}
extern "C" const char*gpu_coarse_stats_json(){
  static thread_local std::string out;std::ostringstream o;o.precision(17);
  Record([&](Stats&s){o<<"{\"analysis_calls\":"<<s.analyses<<",\"factor_calls\":"<<s.factors<<",\"refactor_calls\":"<<s.refactors
    <<",\"solve_calls\":"<<s.solves<<",\"constructors\":"<<s.constructors<<",\"coarse_dofs\":"<<s.n<<",\"coarse_nnz\":"<<s.nnz
    <<",\"factor_nnz\":"<<s.factor_nnz<<",\"device_apply_calls\":"<<s.device_applies<<",\"host_apply_calls\":"<<s.host_applies
    <<",\"device_free_bytes_after_factor\":"<<s.device_free_bytes<<",\"device_total_bytes\":"<<s.device_total_bytes
    <<",\"analysis_realtime_s\":"<<s.analysis_s<<",\"factor_realtime_s\":"<<s.factor_s
    <<",\"factor_cuda_event_s\":"<<s.factor_gpu_s<<",\"values_upload_realtime_s\":"<<s.values_upload_s
    <<",\"precision\":\"float64\",\"matrix_type\":\"SPD\",\"matrix_view\":\"lower\",\"hybrid_execute\":false,\"factor_downcast\":false,\"fp64_emulation\":false,\"reordering_location\":\"CPU\",\"device_apply_host_vector_copy\":false}";});
  out=o.str();return out.c_str();
}
