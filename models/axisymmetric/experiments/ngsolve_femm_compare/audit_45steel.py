"""Source provenance and material plots; read-only toward legacy inputs."""
from pathlib import Path
import hashlib,json,re,shutil
import xml.etree.ElementTree as ET
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import axisym as a
from material_law import SteelLaw,TABLES
from optimization_run import write_json

root=a.BASE/'material45_study';source=root/'sources';source.mkdir(exist_ok=True)
workspace=Path(r'C:\Users\shiro\Documents\Codex\2026-10-19\task')
for f in ['sensors2024_3689.xml','ma2015_16015.pdf','ma2015_table3.png']:shutil.copy2(workspace/'material_research'/f,source/f)
doc=ET.parse(source/'sensors2024_3689.xml');table=next(w for w in doc.iter('table-wrap') if ''.join(w.find('label').itertext())=='Table 2')
parsed=np.array([[float(''.join(c.itertext()).replace(',','')) for c in row] for row in list(table.iter('tr'))[1:]])
np.testing.assert_array_equal(parsed,np.c_[TABLES['sensors2024']['H'],TABLES['sensors2024']['B']])
old,mur,hc=a.material_data(a.BASE/'inputs/D80_H25_flat/initial_model.fem');text=Path(r'C:\femm42\bin\matlib.dat').read_text(errors='replace');block=next(b for b in re.findall(r'<BeginBlock>.*?<EndBlock>',text,re.S) if '"Carbon steel forgings, annealed"' in b)
installed=np.array([list(map(float,l.split())) for l in block.split('<BHPoints>')[1].splitlines()[1:-1] if l.strip()]);np.testing.assert_array_equal(old,installed)
np.savetxt(root/'legacy_annealed_BH.csv',old,delimiter=',',header='B_T,H_A_m',comments='')
audit={'legacy':{'name':'Carbon steel forgings, annealed','FEMM_library':r'C:\femm42\bin\matlib.dat','library_folder':'Metals Handbook DC Magnetization Curves','all29_points_exactly_match':True,'grade':'Not specified; NOT established as 45#','heat_treatment':'Generic annealed designation; temperature, duration and purchase lot unknown','interpolation':a.CURVE_NAME},'sources':{'2024':{'xml_exact17_points_check':True,'XML_URL':'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11175300/fullTextXML','article_URL':TABLES['sensors2024']['url'],'role':'Primary provisional analysis input'},'2015':{'table_3_image_visually_checked':True,'pdf_URL':TABLES['ma2015']['url'],'provenance':'Authors report handbook magnetization curves and interpolated tabulation, not lot measurements. Heat treatment unspecified.','role':'Sensitivity input, NOT a guaranteed bound'}},'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.iterdir()},'N40_unchanged':{'mur':mur,'Hc_A_m':hc,'Br_T':a.MU0*mur*hc,'direction':'+z'},'scope':'D80/H25, ROI D10/T3 ellipsoid, magnet thickness10mm, pole backz=-5mm. No FEMM/ClassE process or manufacturing CAD changes. No uploads.'}
write_json(root/'provenance_audit.json',audit)
fig,axs=plt.subplots(1,2,figsize=(12,4.5),layout='constrained')
for name,color in [('sensors2024','#0072b2'),('ma2015','#d55e00')]:
    law=SteelLaw(name);b=np.linspace(0,2.2,4000);axs[0].plot(law.evaluate(b),b,label=name,color=color);axs[0].scatter(law.bh[:,1],law.bh[:,0],s=16,color=color)
    axs[1].semilogy(b,law.evaluate(b,1),label=name,color=color)
axs[0].plot(old[:,1],old[:,0],color='.4',ls='--',label='Legacy generic annealed')
axs[0].set(xlim=(0,20000),ylim=(0,2.05),xlabel='H (A/m)',ylabel='B (T)',title='Published inputs; heat treatment unknown')
axs[1].axhline(1/a.MU0,color='.4',ls=':',label='Vacuum dH/dB');axs[1].set(xlabel='B (T)',ylabel='dH/dB (A/m/T)',title='Monotone PCHIP + C1 high-field tail')
for ax in axs:ax.grid(alpha=.2);ax.legend(fontsize=8)
fig.savefig(root/'material_curves.png',dpi=170);plt.close(fig)
print('AUDIT PASSED',flush=True)
