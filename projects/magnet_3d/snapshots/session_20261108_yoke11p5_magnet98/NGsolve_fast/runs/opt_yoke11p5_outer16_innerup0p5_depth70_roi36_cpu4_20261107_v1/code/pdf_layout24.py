"""Japanese A4 report from verified records. No solve."""
from pathlib import Path
import datetime,hashlib,json,textwrap,subprocess
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import FontProperties
from PIL import Image
R=Path(__file__).resolve().parents[1];O=R/'output';D=O/'pdf';D.mkdir(exist_ok=True)
read=lambda p:json.loads(p.read_text(encoding='utf8'))
S=read(O/'FINAL_SUMMARY.json');E=read(O/'evaluation.json');assert S['numerical_validation_complete']
assert all(v['passed'] for v in S['validation'].values())
F=FontProperties(fname='C:/Windows/Fonts/msgothic.ttc');plt.rcParams.update({'pdf.fonttype':42,'axes.unicode_minus':False})
pdfpath=D/'yoke11p5_outer16_innerup0p5_ROI36_report.pdf';pages=[];figures=[]
JST=datetime.timezone(datetime.timedelta(hours=9))
def jst(s):return datetime.datetime.fromisoformat(s).astimezone(JST).strftime('%Y-%m-%d %H:%M:%S JST')
def duration(s):return f'{int(s//3600)}時間{int(s%3600//60)}分{s%60:.0f}秒'
def txt(f,x,y,s,size=10,**kw):return f.text(x,y,s,fontproperties=F,fontsize=size,color='#20354d',va='top',**kw)
def page(title,subtitle='',landscape=False):
    f=plt.figure(figsize=(11.6929,8.2677) if landscape else (8.2677,11.6929),facecolor='white')
    txt(f,.07,.955,'磁石設計 / 計算報告書',9);txt(f,.07,.922,title,19)
    if subtitle:txt(f,.07,.884,subtitle,10)
    return f
def lines(f,s,y=.84,width=49,size=10,spacing=.026):
    for para in s.split('\n'):
        for line in textwrap.wrap(para,width=width,replace_whitespace=False,drop_whitespace=False) or ['']:
            txt(f,.075,y,line,size);y-=spacing
        y-=spacing*.25
    return y
def table(f,headers,rows,box,fontsize=10,widths=None):
    ax=f.add_axes(box);ax.axis('off');t=ax.table(cellText=rows,colLabels=headers,cellLoc='right',colLoc='center',loc='center',bbox=[0,0,1,1],colWidths=widths)
    t.auto_set_font_size(False)
    for (i,j),c in t.get_celld().items():
        c.get_text().set_fontproperties(F);c.get_text().set_fontsize(fontsize);c.set_edgecolor('#d6e0eb');c.set_linewidth(.4)
        if i==0:c.set_facecolor('#e6edf5')
        if j==0:c.get_text().set_ha('left')
def finish(pdf,f,title):
    n=len(pages)+1;txt(f,.07,.045,'70 mm /82磁石・24内側角 / 外側16°固定 / ROI36 mm',8);txt(f,.92,.045,str(n),8,ha='right')
    pdf.savefig(f,dpi=200);plt.close(f);pages.append(dict(number=n,title=title))
def image_page(pdf,title,name,caption):
    p=O/name;im=Image.open(p);w,h=im.size;landscape=w/h>1.35;f=page(title,'採用した保存済み独立場・実形状から作成',landscape)
    aspect=(w/h)/(f.get_figwidth()/f.get_figheight());fw=min(.90,.66*aspect);fh=fw/aspect
    ax=f.add_axes([(.999-fw)/2,.19+(.66-fh)/2,fw,fh]);ax.imshow(im);ax.axis('off')
    lines(f,caption,y=.16,width=75 if landscape else 54,size=9,spacing=.025 if landscape else .021)
    figures.append(dict(name=name,SHA256=hashlib.sha256(p.read_bytes()).hexdigest()));finish(pdf,f,title)
