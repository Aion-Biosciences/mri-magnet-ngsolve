"""Re-run this study in a NEW directory; never overwrite the archived evidence."""
from pathlib import Path
import argparse,shutil,subprocess,sys,json,time

SOURCE=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser();p.add_argument('new_directory');args=p.parse_args()
    target=Path(args.new_directory).resolve()
    if target.exists():raise SystemExit('Refusing an existing target directory')
    target.mkdir(parents=True)
    for f in SOURCE.glob('*.py'):shutil.copy2(f,target/f.name)
    for f in ['requirements-lock.txt','README_D100_H25_T8.md']:shutil.copy2(SOURCE/f,target/f)
    for name in ['fixtures','adjoint']:
        shutil.copytree(SOURCE/name,target/name)
    (target/'deliverables').mkdir();shutil.copy2(SOURCE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',target/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')
    for name in ['D80_H25_flat','D80_H40_flat','D50_H25_best']:
        shutil.copytree(SOURCE/'inputs'/name,target/'inputs'/name)
    (target/'verification').mkdir()
    steps=[['study_d100.py','prepare'],['-m','pytest','-q','--junitxml=verification/tests.xml'],['study_d100.py','validate'],['draw_conditions.py'],['study_d100.py','optimize','opt_box45_flat8','120'],['study_d100.py','verify','study/opt_box45_flat8/result.json'],['report_d100.py']]
    records=[]
    for i,step in enumerate(steps):
        start=time.perf_counter()
        with (target/f'reproduce_{i:02d}.log').open('w',encoding='utf-8') as log:
            subprocess.run([sys.executable,'-u',*step],cwd=target,stdout=log,stderr=subprocess.STDOUT,check=True)
        records.append({'step':step,'wall_s':time.perf_counter()-start})
        (target/'reproduction_timing.json').write_text(json.dumps(records,indent=2))
        print('COMPLETED',step,flush=True)
    print('Completed fresh study:',target)
if __name__=='__main__':main()
