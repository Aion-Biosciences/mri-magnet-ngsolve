#include <comp.hpp>
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>
#include <map>
namespace py=pybind11;
using namespace ngcomp; using namespace ngfem; using namespace ngbla; using namespace ngcore; using namespace ngla;

class ElementMatrixBFI : public BilinearFormIntegrator {
  shared_ptr<std::vector<double>> values;
  int ne,nd;
public:
  ElementMatrixBFI(int ane,int andof):values(std::make_shared<std::vector<double>>(size_t(ane)*andof*andof)),ne(ane),nd(andof) { }
  VorB VB() const override {return VOL;}
  xbool IsSymmetric() const override {return true;}
  int DimFlux() const override {return 3;}
  string Name() const override {return "GPUPrecomputedTangent";}
  void Set(py::array_t<double,py::array::c_style|py::array::forcecast> a) {
    if(size_t(a.size())!=values->size()) throw Exception("Element matrix shape mismatch");
    std::copy(a.data(),a.data()+a.size(),values->begin());
  }
  void CalcElementMatrix(const FiniteElement& fel,const ElementTransformation& tr,FlatMatrix<double> m,LocalHeap&) const override {
    int e=tr.GetElementNr();if(e<0||e>=ne||fel.GetNDof()!=nd) throw Exception("Element matrix cache mismatch");
    const double* src=values->data()+size_t(e)*nd*nd;
    for(int i=0;i<nd;i++)for(int j=0;j<nd;j++)m(i,j)=src[i*nd+j];
  }
  void CalcLinearizedElementMatrix(const FiniteElement& f,const ElementTransformation& t,FlatVector<double>,FlatMatrix<double> m,LocalHeap& lh) const override {CalcElementMatrix(f,t,m,lh);}
};

py::dict Extract(shared_ptr<FESpace> fes) {
  auto ma=fes->GetMeshAccess();
  if(ma->GetDimension()!=3||fes->NeedsTransformVec())throw Exception("Requires scalar H1 in 3D without additional vector transforms");
  LocalHeap lh(1000000,"GPU geometry");
  auto &fel0=dynamic_cast<const ScalarFiniteElement<3>&>(fes->GetFE(ElementId(VOL,0),lh));
  int nd=fel0.GetNDof(), order=fel0.Order(), ne=ma->GetNE();
  const IntegrationRule &ir=SelectIntegrationRule(ET_TET,2*order);
  int nq=ir.Size();
  py::array_t<int> dofs({ne,nd}),orientation(ne),materials(ne),geometry_offsets(ne),geometry_curved(ne);
  py::array_t<double> weights(nq);
  std::vector<double> jac_data,measure_data;int ncurved=0;
  auto ds=dofs.mutable_unchecked<2>();auto oo=orientation.mutable_unchecked<1>();auto mm=materials.mutable_unchecked<1>();
  for(int q=0;q<nq;q++)weights.mutable_data()[q]=ir[q].Weight();
  std::map<int,int> classes;std::vector<std::vector<double>> gradients;
  for(int e=0;e<ne;e++) {
    HeapReset hr(lh); ElementId ei(VOL,e);
    const auto &fel=dynamic_cast<const ScalarFiniteElement<3>&>(fes->GetFE(ei,lh));
    auto &trafo=ma->GetTrafo(ei,lh);
    if(fel.ElementType()!=ET_TET||fel.GetNDof()!=nd||fel.Order()!=order)throw Exception("GPU assembler requires tetrahedra with uniform H1 order");
    Array<DofId> dn;fes->GetDofNrs(ei,dn);for(int i=0;i<nd;i++)ds(e,i)=dn[i];
    auto vertices=ma->GetElVertices(ei);int key=0;
    for(int i=0;i<4;i++){int rank=0;for(int k=0;k<4;k++)rank+=vertices[k]<vertices[i];key|=rank<<(2*i);}
    auto found=classes.find(key);int cls;
    if(found==classes.end()) {
      cls=classes.size();classes[key]=cls;gradients.emplace_back(size_t(nq)*3*nd);
      FlatMatrix<double> grad(nd,3,lh);
      for(int q=0;q<nq;q++) {fel.CalcDShape(ir[q],grad);for(int d=0;d<3;d++)for(int i=0;i<nd;i++)gradients.back()[(q*3+d)*nd+i]=grad(i,d);}
    } else cls=found->second;
    oo(e)=cls;mm(e)=ma->GetElIndex(ei);
    bool curved=trafo.IsCurvedElement();ncurved+=curved;
    geometry_offsets.mutable_data()[e]=measure_data.size();geometry_curved.mutable_data()[e]=int(curved);
    for(int q=0;q<(curved?nq:1);q++) {
      MappedIntegrationPoint<3,3> mip(ir[q],trafo);auto ji=mip.GetJacobianInverse();
      if(!(mip.GetMeasure()>0)||!std::isfinite(mip.GetMeasure()))throw Exception("Invalid mapped quadrature measure");
      for(int i=0;i<3;i++)for(int j=0;j<3;j++)jac_data.push_back(ji(i,j));
      measure_data.push_back(mip.GetMeasure());
    }
  }
  py::array_t<double> grad({int(gradients.size()),nq,3,nd});
  for(size_t c=0;c<gradients.size();c++)std::copy(gradients[c].begin(),gradients[c].end(),grad.mutable_data()+c*nq*3*nd);
  py::array_t<double> jac({int(measure_data.size()),3,3}),measure(int(measure_data.size()));
  std::copy(jac_data.begin(),jac_data.end(),jac.mutable_data());std::copy(measure_data.begin(),measure_data.end(),measure.mutable_data());
  py::dict out;out["dofs"]=dofs;out["orientation"]=orientation;out["materials"]=materials;
  out["geometry_offsets"]=geometry_offsets;out["geometry_curved"]=geometry_curved;out["curved_elements"]=ncurved;
  out["inverse_jacobian"]=jac;out["measure"]=measure;out["reference_gradients"]=grad;out["weights"]=weights;
  out["elements"]=ne;out["local_dofs"]=nd;out["quadrature_points"]=nq;out["order"]=order;out["quadrature_order"]=2*order;
  return out;
}

py::array_t<int> ScatterMap(shared_ptr<BaseMatrix> mat,py::array_t<int,py::array::c_style> dofs) {
  auto sm=dynamic_pointer_cast<SparseMatrixTM<double>>(mat);if(!sm)throw Exception("Expected real scalar sparse matrix");
  bool symmetric=bool(dynamic_pointer_cast<SparseMatrixSymmetric<double>>(mat));
  int ne=dofs.shape(0),nd=dofs.shape(1);auto dd=dofs.unchecked<2>();
  py::array_t<int> map({ne,nd,nd});auto mm=map.mutable_unchecked<3>();
  auto vals=sm->AsVector().FV<double>();const double* base=vals.Data();
  for(int e=0;e<ne;e++)for(int i=0;i<nd;i++)for(int j=0;j<nd;j++){
    int row=dd(e,i),col=dd(e,j);mm(e,i,j)=-1;
    if(row<0||col<0||(symmetric&&row<col))continue;
    auto cols=sm->GetRowIndices(row);auto v=sm->GetRowValues(row);
    auto it=std::lower_bound(cols.Data(),cols.Data()+cols.Size(),col);
    if(it==cols.Data()+cols.Size()||*it!=col)throw Exception("Missing sparse graph entry");
    ptrdiff_t index=v.Data()+(it-cols.Data())-base;
    if(index>INT_MAX)throw Exception("Sparse graph exceeds int32 map");mm(e,i,j)=int(index);
  }
  return map;
}

void BuildPre(shared_ptr<FESpace> fes,shared_ptr<Preconditioner> pre,shared_ptr<BaseMatrix> mat,
              py::array_t<double,py::array::c_style> values) {
  int ne=values.shape(0),nd=values.shape(1);
  if(ne!=fes->GetMeshAccess()->GetNE()||values.shape(2)!=nd)throw Exception("Element matrix shape mismatch");
  pre->InitLevel(fes->GetFreeDofs());const double* ptr=values.data();
  // Native BDDC contribution updates are not atomic.  Match the finite-element
  // assembler's coloring so elements sharing a DOF are never processed together.
  LocalHeap contribution_heap(1000000,"GPU BDDC contributions");
  IterateElements(*fes,VOL,contribution_heap,[&](FESpace::Element el,LocalHeap& lh){
    ElementId ei=el;size_t e=ei.Nr();auto dn=el.GetDofs();
    FlatMatrix<double> m(nd,nd,const_cast<double*>(ptr+e*nd*nd));
    pre->AddElementMatrix(dn,m,ei,lh);
  });
  pre->FinalizeLevel(mat.get());
}

PYBIND11_MODULE(gpu_assembly_ext,m) {
  py::class_<ElementMatrixBFI,BilinearFormIntegrator,shared_ptr<ElementMatrixBFI>>(m,"ElementMatrixBFI")
    .def(py::init<int,int>()).def("set_matrices",&ElementMatrixBFI::Set);
  m.def("extract_affine_h1",&Extract);
  m.def("scatter_map",&ScatterMap);
  m.def("build_preconditioner",&BuildPre);
  m.def("mesh_timestamp",[](shared_ptr<FESpace> fes){return fes->GetMeshAccess()->GetTimeStamp();});
}
