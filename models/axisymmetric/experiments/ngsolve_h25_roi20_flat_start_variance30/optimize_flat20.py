"""Reproduce the observed iteration-limit continuation without hiding failures."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parent
def main():
    first=subprocess.run([sys.executable,'run_flat20.py','optimize'],cwd=ROOT)
    if first.returncode==0:return
    summary=ROOT/'study/optimization_summary.json'
    if not summary.exists():raise RuntimeError('Initial optimization failed before a safe checkpoint')
    data=json.loads(summary.read_text(encoding='utf-8'))
    if data['optimizer_success'] or data['stop_reason']!='Iteration limit reached':raise RuntimeError('Failure is not an iteration limit; continuation forbidden')
    subprocess.run([sys.executable,'continue_flat20.py'],cwd=ROOT,check=True)
if __name__=='__main__':main()
