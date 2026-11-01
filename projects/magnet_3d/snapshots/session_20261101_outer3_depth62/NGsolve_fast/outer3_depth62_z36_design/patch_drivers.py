from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
def edit(name,changes):
 p=D/name;s=p.read_text(encoding='utf8')
 for a,b in changes:
  assert a in s,(name,a);s=s.replace(a,b)
 p.write_text(s,encoding='utf8')
edit('run_study.py',[('gpu-adjoint-segmented28','gpu-adjoint-segmented30'),('no five-segment recalibration','no outer-segmentation recalibration')])
edit('validate_gradient.py',[
 ('28-angle five-segment geometry','30-angle inner5/outer3 geometry'),('for j in (6,27):','for j in (6,27,28,29):'),('np.eye(28)','np.eye(30)'),('normal(size=28)','normal(size=30)'),
 ('directions=[mixed];checks=[]','directions=[np.eye(30)[j] for j in (27,28,29)]+[mixed];checks=[]'),('for k in range(1):','for k in range(4):'),
 ('nonlinear_perturbation_solves=3','nonlinear_perturbation_solves=12'),
 ("scope='ROI moved z40 to z36; inherited fixed magnet geometry; new volume observation and state derivatives;2 residual checks (small inner/main),one mixed28 Taylor direction;unchanged GPU assembly/diagnostics;fixed-topology ALE,not remesher differentiation'", "scope='New outer3 angles,6 magnet bodies/magnetizations and continuous yoke transitions;4 residual derivatives;three independent outer directions plus mixed30 Taylor,12 independently converged perturbation fields;unchanged GPU assembly/diagnostics;fixed-topology ALE,not remesher differentiation'"),
 ('variables=28,residual_variables_checked=2,Taylor_solves=3','variables=30,residual_variables_checked=4,Taylor_solves=12')])
edit('report_run.py',[("len(g['gradients_per_radian']['J'])!=28","len(g['gradients_per_radian']['J'])!=30"),
 ("(v['mag_left']+v['mag_right'])*1e9","sum(w for n,w in v.items() if n.startswith('mag_outer'))*1e9"),
 ("Depth changes magnetic and yoke volume;28 variables in every condition","Inner27 plus independent outer3;96 magnets;one continuous yoke;manufacturability not certified")])
edit('complete_local.py',[("len(cfg['magnets'])==92","len(cfg['magnets'])==96"),('actual_prisms_and_92_magnets=True,segment_length_mm=(depth-4)/5,gaps_mm=[1]*4','actual_96_magnets_and_connected_yoke=True,segment_length_mm=11.2,gaps_mm=[1.5]*4,outer_gaps_mm=[1,1]')])
edit('finalize.py',[("name='main_alpha' if j==27 else", "name='main_'+('front','center','back')[j-27] if j>=27 else")])
p=D/'finalize.py';s=p.read_text();a=s.index("    cfg=read(R/'results/endpoint_p5/case3d.json');fig,axes=");b=s.index("    result=read(R/'results/optimization_result.json')",a)
s=s[:a]+'''    cfg=read(R/'results/endpoint_p5/case3d.json');fig,axes=plt.subplots(1,5,figsize=(20,4),layout='constrained')
    from design3d import yoke_profile_at
    for ax,y,layer in zip(axes,(-25.4,-12.7,0,12.7,25.4),('front_outer','front_near','center','back_near','back_outer')):
        ax.add_patch(Polygon(yoke_profile_at(cfg['angles_rad'],y)[0],closed=True,facecolor='gray',edgecolor='black',alpha=.7))
        for solid in cfg['layout']['solids'][1:]:
            if not solid['y_interval_mm'][0]<=y<=solid['y_interval_mm'][1]:continue
            color='tab:orange' if 'inner' in solid['name'] else 'tab:red'
            ax.add_patch(Polygon(solid['vertices_mm'],closed=True,facecolor=color,edgecolor='black',alpha=.7))
        ax.set(xlim=(-55,55),ylim=(-15,40),xlabel='x [mm]',ylabel='z [mm]',title=f'{layer}: y={y:g} mm')
        ax.set_aspect('equal');ax.grid(alpha=.2)
    fig.savefig(R/'output/geometry_sections.png',dpi=170);plt.close(fig)
'''+s[b:];p.write_text(s)
print('Drivers adapted to30 variables and96 magnets')
