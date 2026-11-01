from pathlib import Path
p=Path(__file__).parent/'render_geometry.py';s=p.read_text(encoding='utf8')
s=s.replace('assert len(solids)==93','assert len(solids)==97').replace('L=(D-4)/5','L=11.2')
s=s.replace("def prism(s):\n",'''def prism(s):
    if s['name']=='steel':
        profiles=s['profiles_mm'];n=6
        vertices=np.array([[x,p['y_mm'],z] for p in profiles for x,z in p['vertices_mm']])
        faces=cap_triangles(profiles[0]['vertices_mm'])+[[q+5*n for q in t] for t in cap_triangles(profiles[-1]['vertices_mm'])]
        edges=[]
        for k in range(5):
            for i in range(n):
                j=(i+1)%n;lo,hi=sorted((i,j));a=k*n+lo;b=k*n+hi;c=(k+1)*n+lo;d=(k+1)*n+hi
                faces.extend([[a,b,d],[a,d,c]])
                edges.extend([(k*n+i,k*n+j),(k*n+i,(k+1)*n+i)])
        edges.extend([(5*n+i,5*n+(i+1)%n) for i in range(n)])
        return vertices,faces,edges
''')
s=s.replace('Complete assembly: 92 magnets + yoke + ROI','Complete assembly: 96 magnets + one-piece yoke + ROI')
s=s.replace("[s for s in solids if s['name'].startswith('mag_inner')],[.6,-1.5,1.8],'Inner magnets: outer magnets and yoke hidden'", "[s for s in solids if not s['name'].startswith('mag_inner')],[.8,-1.6,1.8],'Outer3 independent angles and connected yoke (inner hidden)'")
a=s.index('    if ax is axs[1]:');b=s.index('\nlegend=',a)
s=s[:a]+'''    if ax is axs[1]:
        ax.text(.78,.04,'Outer: 3 x 20 mm; 2 x 1 mm gaps\\n62 mm total',transform=ax.transAxes,fontsize=10,ha='center')
    else:
        ax.text(.5,.04,'Inner: 5 x 11.2 mm; 4 x 1.5 mm gaps',transform=ax.transAxes,fontsize=10,ha='center')
'''+s[b:]
s=s.replace('Outer magnets (unsplit)','Outer: front / center / back')
s=s.replace("fig.suptitle(f'Depth{D:g}, shifted3mm magnets +z2mm, ROI z36 | actual final prisms | 28 angles',fontsize=16)","fig.suptitle(f'Depth{D:g}; ROI z36; 30 angles; orthographic equal spatial scale\\nOuter front/center/back: '+', '.join(f'{v:.3f} deg' for v in cfg['outer_angles_deg']),fontsize=14)")
s=s.replace('magnets=92,inner_magnets=90,outer_magnets=2,segment_length_mm=L,gaps_mm=[1.,1.,1.,1.]','magnets=96,inner_magnets=90,outer_magnets=6,segment_length_mm=L,gaps_mm=[1.5]*4,outer_gaps_mm=[1.,1.]')
s=s.replace("right_view='Outer magnets and yoke hidden for visibility only; all inner coordinates unchanged'","right_view='Inner magnets hidden for visibility only; six outer magnets and one-piece triangulated yoke shown'")
p.write_text(s,encoding='utf8')
print('Renderer adapted to all96 actual magnets and yoke gap transitions')
