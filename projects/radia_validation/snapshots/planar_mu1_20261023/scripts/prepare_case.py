"""Preparation only: stdlib, file copies, geometry arithmetic. No mesh/solver imports."""
import ast,csv,hashlib,importlib.util,json,math,pathlib,datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=pathlib.Path(r'C:\dev\ngsolve-magnet-design\projects\planar_pair_yoke\snapshots\a60_stage2_angle_x_height12_roi10_20261022')
BASE=ROOT.parent/'radia_validation_20261023'
def save(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')
def main():
    for sub in ['inputs','reference','metadata','logs']:(ROOT/sub).mkdir(exist_ok=True)
    sources=['config/case.json','config/material_metadata.json','config/environment.json',
        'results/final_parameters.csv','results/final_cold_comparison.json','results/final_summary.json',
        'code/case_spec.py','code/material_law.py','code/roi_evaluation.py','code/objective.py',
        'code/mesh_kernel.py','code/evaluate_stage2.py','RESULTS.md']
    manifest=[]
    for rel in sources:
        source=SOURCE/rel;target=ROOT/'reference'/rel;target.parent.mkdir(parents=True,exist_ok=True)
        payload=source.read_bytes();target.write_bytes(payload)
        manifest.append({'source':str(source),'copy':str(target.relative_to(ROOT)),'bytes':len(payload),'sha256':hashlib.sha256(payload).hexdigest()})
    original=json.loads((ROOT/'reference/config/case.json').read_text(encoding='utf-8'))
    with (ROOT/'reference/results/final_parameters.csv').open(encoding='utf-8') as fh:params=list(csv.DictReader(fh))
    theta=[float(q['angle_deg']) for q in params];xs=[float(q['x_mm']) for q in params];zs=[float(q['z_mm']) for q in params]
    # This copied helper contains geometry arithmetic only, no NGSolve import.
    spec=importlib.util.spec_from_file_location('copied_case_spec',ROOT/'reference/code/case_spec.py')
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    plan=helper.layout(original,theta,zs,xs)
    mu0=4*math.pi*1e-7;hc=original['magnet']['Hc_A_m'];mur0=original['magnet']['mur'];br=mu0*mur0*hc
    for q in plan['solids']:
        q['vertices_m']=[[v*.001 for v in p] for p in q['vertices_mm']]
        if q['name']=='mag_left':direction=original['magnet']['main_left_direction_xz']
        elif q['name']=='mag_right':direction=original['magnet']['main_right_direction_xz']
        elif q['name'].startswith('mag_inner_'):
            a=math.radians(theta[int(q['name'].rsplit('_',1)[1])]);direction=[math.cos(a),math.sin(a)]
        else:continue
        q['M_fixed_A_m']=[mur0*hc*x for x in direction];q['Br_vector_T']=[br*x for x in direction]
    material=json.loads((ROOT/'reference/config/material_metadata.json').read_text(encoding='utf-8'))
    case={'status':'PREPARED_NOT_RUN','case_id':'saved_final_mu1_br_preserved_coarse',
        'source_snapshot':str(SOURCE),'configuration':'2D infinite depth, coordinates x,z mapped to computational x,y',
        'layout_selection':'Saved final_parameters.csv / final cold candidate; not initial case.json coordinates',
        'solids':plan['solids'],'geometry_audit':{k:v for k,v in plan.items() if k!='solids'},
        'production_magnet':{'mu_r':mur0,'Hc_A_m':hc,'Br_T_derived_from_actual_weak_form':br},
        'comparison_magnet':{'mu_r':1.,'preserve':'Br and magnet dimensions/directions',
            'Br_T':br,'M_fixed_A_m':mur0*hc,'FEM_Hc_A_m':mur0*hc,
            'reason':'Original H=B/(mu0*mu_r)-Hc*d. For fixed Br and mu_r=1, H=B/mu0-(Br/mu0)*d.',
            'not_used_alternative':'Keeping original Hc while setting mu_r=1 would reduce Br by 1/1.05; this is not the selected comparison.'},
        'steel':material,'ROI':original['ROI'],
        'quadrature':{'nradius':100,'nangle':400,'points':40000,'rule':'Same original t=r^2 Gauss-Legendre and uniform angle; normalized physical-area weights',
            'fixed_center_m':[0,.018],'evaluation_chunk':2048},
        'fem':{'order':2,'h_factor':4.,'outer_halfwidth_m':.960,'outer_boundary':'A_y=0 on square outer boundary',
            'near_air_bounds_m':[-.040,-.025,.040,.065],'edge_h_m':.0018,'iron_h_m':.0026,'magnet_h_m':.0032,
            'air_near_h_m':.0048,'air_far_h_m':.1,'nonlinear_relative_residual':1e-10,'max_iterations':40,'max_dofs':40000},
        'radia':{'api':'vim.PlanarDemagBody; the backend used by PlanarSolve, with preserved constitutive callable',
            'why_not_stock_PlanarSolve_bh_table':'Stock table interpolates B(H), changing original H(B) and its tail.',
            'order':1,'iron_h_m':.002,'cg_tol':1e-10,'cg_maxit':1500,'nl_tol':1e-7,'nl_maxit':120,'max_dofs':2500,
            'max_charges':1500,'no_exact_dense_gram':True,
            'PM_source':'Exact uniform-polygon edge-charge CF and matching NumPy evaluation, to avoid unresolved point charges at contacting main magnets/yoke. Source kernel must pass preflight after release.',
            'repeated_same_configuration_evaluations':3},
        'execution':{'released':False,'reason':'Wait for parent confirmation that concurrent CPU benchmark has finished.',
            'ngsolve_threads':1,'blas_threads':1,'priority':'BELOW_NORMAL','wall_limit_s':180,'process_tree_RSS_limit_MiB':1024,
            'optimization':False,'recoil_multi_body_coupling':False,'new_physical_candidate_count':1},
        'environment_python':str(BASE/'.venv/Scripts/python.exe'),
        'intentionally_different_from_production':['All six magnet recoil permeability 1.05 -> 1 with Br retained',
            'Coarse meshes and FEM order2 instead of3; numerical smoke comparison, not ppm acceptance',
            'Radia open boundary vs FEM finite square at +/-960mm; boundary sensitivity not yet separated'],
        'unchanged_physics':['Saved final polygons including touching main magnets and yoke','All six Br vectors / four inner body angles',
            'ma2015 PCHIP H(B), same C1 tail and 0.05T transition','Fixed ellipse and area-mean CV without detrending or mean-field constraint'],
        'not_assumed':'No finite-3D depth or ROI volume is defined.'}
    save(ROOT/'inputs/case.json',case);save(ROOT/'metadata/source_manifest.json',manifest)
    save(ROOT/'inputs/execution_release.json',{'released':False,'reason':case['execution']['reason'],'released_by':None,'released_utc':None})
    pyfiles=list((ROOT/'scripts').glob('*.py'))
    checks=[]
    for file in pyfiles:
        ast.parse(file.read_text(encoding='utf-8'),filename=str(file));checks.append(str(file.relative_to(ROOT)))
    status={'status':'PREPARED_NOT_RUN','utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'preparation_stdlib_only':True,'solver_imported':False,'mesh_generated':False,'solve_started':False,
        'geometry_only_layout_validated':True,'min_inner_solid_clearance_mm':plan['minimum_clearance_mm'],
        'static_AST_passed':checks,'runtime_validated':False,'source_hashes_unchanged':all(hashlib.sha256(pathlib.Path(x['source']).read_bytes()).hexdigest()==x['sha256'] for x in manifest)}
    save(ROOT/'metadata/preparation_status.json',status)
    # Lightweight plan picture created from coordinates only; not a field simulation.
    def point(p):return (500+12*p[0],300-12*p[1])
    elements=[]
    for q in plan['solids']:
        xy=' '.join(f'{point(p)[0]:.3f},{point(p)[1]:.3f}' for p in q['vertices_mm'])
        color='#94a3b8' if q['name']=='steel' else '#fb923c'
        elements.append(f'<polygon points="{xy}" fill="{color}" stroke="#334155" stroke-width="1.2"/>')
        if 'M_fixed_A_m' in q:
            center=[sum(p[k] for p in q['vertices_mm'])/4 for k in range(2)];v=q['M_fixed_A_m'];mag=math.hypot(*v)
            aa=point(center);bb=point([center[k]+2*v[k]/mag for k in range(2)])
            elements.append(f'<line x1="{aa[0]}" y1="{aa[1]}" x2="{bb[0]}" y2="{bb[1]}" stroke="#0f172a" stroke-width="2" marker-end="url(#arrow)"/>')
    svg='<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="420" viewBox="0 0 1000 420"><rect width="1000" height="420" fill="white"/><defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>'
    svg+='<text x="40" y="30" font-family="sans-serif" font-size="20">Prepared geometry only — no mesh or field solve</text>'
    svg+=''.join(elements)+'<ellipse cx="500" cy="84" rx="60" ry="12" fill="none" stroke="#2563eb" stroke-width="2"/><text x="570" y="88" font-family="sans-serif">ROI 10 x 2 mm, center (0,18) mm</text><text x="40" y="395" font-family="sans-serif">Saved final layout; Br preserved, all magnets mu_r=1; arrows show magnetization</text></svg>'
    (ROOT/'inputs/geometry_preview.svg').write_text(svg,encoding='utf-8')
    print(json.dumps({'root':str(ROOT),'Br_T':br,'M_fixed_A_m':mur0*hc,**status},indent=2,ensure_ascii=False))
if __name__=='__main__':main()
