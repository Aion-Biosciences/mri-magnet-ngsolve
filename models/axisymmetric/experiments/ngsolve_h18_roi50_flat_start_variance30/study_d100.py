from shape_adjoint import Model
from material_law import SteelLaw
CASE='D100_H18_T8_ROI50_flat';R=50.;H=18.;L=4.8;T=8.;BOX=4.5
def make_model(mat='sensors2024',**kw):return Model(case_name=CASE,L=L,steel_law=SteelLaw(mat),**kw)
