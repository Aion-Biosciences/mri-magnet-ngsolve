"""Finish the six sequential fixed-state measurements; never overlap jobs."""
import json,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
for threads in (1,8):
    for case in ('initial','difficult','final'):
        result=R/'results'/f'{case}_t{threads}'/'result.json'
        if result.exists():
            assert json.loads(result.read_text())['complete'];continue
        subprocess.run([sys.executable,'-u','-B',str(R/'code/measure_setup.py'),
            '--case',case,'--threads',str(threads),'--repeats',str(2 if threads==1 else 3)],check=True)
print('All six fixed-state setup measurements complete.',flush=True)
