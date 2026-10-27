"""Reproduce saved-field postprocessing in a NEW directory, never in source runs."""
import argparse,json,shutil,subprocess,sys
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);p.add_argument('--report-python',default=sys.executable);a=p.parse_args()
    source=Path(a.source).resolve();out=Path(a.output).resolve();here=Path(__file__).resolve().parents[1]
    if out.exists():raise FileExistsError('Output must be a new independent directory')
    if not (source/'runs/same_mesh_p4_L480/potential.sol').is_file():raise FileNotFoundError('Saved source potential required')
    if source==out or source in out.parents:raise ValueError('Never write within source results')
    for n in ('code','config','results','logs','figures','validation'):(out/n).mkdir(parents=True,exist_ok=True)
    for f in (here/'code').glob('*.py'):shutil.copy2(f,out/'code'/f.name)
    shutil.copy2(here/'config/analysis.json',out/'config/analysis.json')
    def run(script,*args,python=sys.executable):
        subprocess.run([python,'-B','-X','utf8',str(out/'code'/script),*map(str,args)],cwd=str(out),check=True)
    run('inspect_source.py','--source',source)
    run('test_integration.py')
    for nr,na,dz,name in [(64,192,.25,'medium64x192_dz0p25_airtrace'),(96,288,.125,'fine96x288_dz0p125_airtrace')]:
        run('sphere_volume.py','--nr',nr,'--na',na,'--dz',dz,'--name',name)
    run('cartesian_volume.py','--nx',8,'--ny',64,'--dz',.125,'--name','cart8x64_dz0p125_airtrace')
    run('saved_solution_sensitivity.py')
    run('make_deliverables.py',python=a.report_python)
if __name__=='__main__':main()
