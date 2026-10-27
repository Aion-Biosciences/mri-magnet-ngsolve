"""Independent disk quadrature, resolving the narrow stripe near x=0."""
from sphere_volume import *
def cartesian_rays(nx,ny):
    positive=np.array([0,.25,.5,.75,1,1.5,2,3,5,8,11,13,15.])
    edges=np.r_[-positive[:0:-1],positive]
    q,w=np.polynomial.legendre.leggauss(nx);qy,wy=np.polynomial.legendre.leggauss(ny)
    xx=[];wx=[]
    for a,b in zip(edges[:-1],edges[1:]):
        xx.extend((a+b)/2+(b-a)/2*q);wx.extend((b-a)/2*w)
    xx=np.array(xx);wx=np.array(wx);yymax=np.sqrt(RADIUS**2-xx**2)
    x=np.repeat(xx,ny);y=(yymax[:,None]*qy).ravel()
    aw=(wx[:,None]*yymax[:,None]*wy[None,:]).ravel()
    half=np.sqrt(np.maximum(0.,RADIUS**2-x*x-y*y))
    return x,y,aw,half
def main():
    p=argparse.ArgumentParser();p.add_argument('--tag',default='same_mesh_p4_L480');p.add_argument('--nx',type=int,default=12);p.add_argument('--ny',type=int,default=96);p.add_argument('--dz',type=float,default=.125);p.add_argument('--name',required=True);a=p.parse_args()
    inp=read(ROOT/'config/inspection.json');rays=cartesian_rays(a.nx,a.ny)
    calculate(inp['source'],a.tag,a.nx,a.ny,a.dz,a.name,custom_rays=rays,quad_scheme='composite_cartesian_disk')
if __name__=='__main__':main()
