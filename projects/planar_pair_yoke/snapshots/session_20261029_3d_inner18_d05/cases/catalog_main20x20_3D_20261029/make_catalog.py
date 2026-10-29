"""A4 portrait, two columns by three rows; no numerical evaluation."""
from pathlib import Path
import json,csv,math,hashlib
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor,Color
from reportlab.lib.utils import ImageReader
R=Path(__file__).resolve().parent
pdfmetrics.registerFont(TTFont('JP','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0))
pdfmetrics.registerFont(TTFont('JPB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
cases=json.loads((R/'cases.json').read_text(encoding='utf-8'));pending=json.loads((R/'pending.json').read_text(encoding='utf-8'))
rows=[{**json.loads((R/'data'/c['id']/'metrics.json').read_text(encoding='utf-8')),**c} for c in cases]
(R/'catalog_metrics.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
cols=['id','label','kind','status','depth_mm','inner_count','yoke_mm','yoke_style','outer_deg','ROI_z_mm','ROI_width_mm','ROI_height_mm','mean_floor_mT','center_mT','mean_mT','gx_T_m','gz_T_m','residual_RMS_ppm','residual_RMS_mT','total_RMS_ppm','total_RMS_mT','weighted_RMS_ppm','slope_weight','source','config_path','metrics_path']
with (R/'catalog_metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,cols,extrasaction='ignore');w.writeheader();w.writerows(rows)
out=R/('main20x20_3D_catalog_DRAFT.pdf' if pending else 'main20x20_3D_catalog_A4.pdf')
c=canvas.Canvas(str(out),pagesize=A4,pageCompression=1);W,H=A4
c.setTitle('20×20 mm主磁石・3D磁場カタログ');c.setAuthor('Codex')
def text(x,y,s,size=8,font='JP',color='#20354c'):
 c.setFillColor(HexColor(color));c.setFont(font,size);c.drawString(x,y,s)
def para(x,y,s,width,size=8,leading=12):
 line=''
 for ch in s:
  if pdfmetrics.stringWidth(line+ch,'JP',size)>width:text(x,y,line,size);y-=leading;line=''
  line+=ch
 if line:text(x,y,line,size);y-=leading
 return y
def num(x,d=3):return '未評価' if x is None else f'{x:,.{d}f}'
def slope(x):return '未評価' if x is None else (f'{x:+.2e}' if abs(x)<1e-4 else f'{x:+.5f}')
def header():
 text(20,H-26,'20×20 mm 主磁石｜3D磁場カタログ',15,'JPB')
 text(20,H-42,'奥行中央面 y=0｜保存済み3D場の比較｜z=0 は中央ヨーク上面',8.5)
 text(20,H-54,'旧42個と新18個は、ROI・ヨーク・強度範囲が異なります。単純な優劣比較ではありません。',7.3)
 if pending:text(W-114,H-25,'編集中 / 最終ケース待ち',7.5,'JPB','#aa4e11')
def footer(page,total):
 palette=json.loads((R/'palette.json').read_text(encoding='utf-8'))
 for i,rgb in enumerate(palette):c.setFillColor(Color(*rgb[:3]));c.rect(22+i*174/256,26,174/256+.03,6,fill=1,stroke=0)
 for val in [1,10,100,1000,3000]:
  p=22+174*math.log(val)/math.log(3000);c.setFillColor(HexColor('#20354c'));c.setFont('JP',6.5);c.drawCentredString(p,15,str(val))
 text(207,28,'|B| [mT] 共通対数色軸 / 範囲外は端色',7)
 text(207,16,'白線：中央断面(Bx,Bz)の流線 / ピンク：評価ROI',7)
 text(W-42,8,f'{page}/{total}',7)
def card(r,x,top):
 width=270;height=242
 c.setStrokeColor(HexColor('#c8d4df'));c.setLineWidth(.5);c.roundRect(x,top-height,width,height,4,fill=0)
 text(x+7,top-14,f"{r['id']}  {r['label']}",9.3,'JPB')
 text(x+7,top-26,f"{r['kind']} ｜ {r['status']}",6.7)
 c.drawImage(ImageReader(str(R/'cards'/f"{r['id']}.png")),x+3,top-157,width=264,height=129,preserveAspectRatio=True,anchor='c')
 y=top-167
 text(x+7,y,f"奥行{r['depth_mm']:g} / ヨーク中央{r['yoke_mm']:g} mm / 内側{r['inner_count']}個 / 外角{r['outer_deg']:.4f}°",6.9);y-=10
 text(x+7,y,f"ROI {r['ROI_width_mm']:g}×{r['ROI_height_mm']:g} mm  z={r['ROI_z_mm']:g} mm / {r['yoke_style']}",7.2);y-=11
 text(x+7,y,f"中心 |B| {num(r['center_mT'])} / 平均 {num(r['mean_mT'])} mT",8.1,'JPB');y-=11
 text(x+7,y,f"一次傾斜 gx {slope(r['gx_T_m'])} / gz {slope(r['gz_T_m'])} T/m",7.1);y-=11
 text(x+7,y,f"傾斜除去 RMS {num(r['residual_RMS_ppm'],1)} ppm / {num(r['residual_RMS_mT'],4)} mT",7.8);y-=11
 text(x+7,y,f"除去なし RMS {num(r['total_RMS_ppm'],1)} ppm / {num(r['total_RMS_mT'],4)} mT",7.8);y-=11
 weight='重み付き目的：対象外（旧2D設計の3D評価）' if r['slope_weight'] is None else f"目的RMS {num(r['weighted_RMS_ppm'],1)} ppm (λ={r['slope_weight']}) / 下限 "+('未設定' if r['mean_floor_mT'] is None else f"{r['mean_floor_mT']:g} mT")
 text(x+7,y,weight,6.9)
def notes(x,top):
 text(x+7,top-15,'定義・出典・読み方',10,'JPB');y=top-33
 notes=[
  'D05は前半25反復で上限到達後、最良可行点から継続5反復で数値終了。上限到達を収束とは扱っていません。',
  'b=|Bxyz|。すべて奥行中央面 y=0 の楕円を、物理面積で重み付けして評価しています。3D体積ROIの統計ではありません。',
  '除去なしRMSも定数平均は除去。傾斜除去RMSは b=a+gx x+gz(z−zROI) の一次平面フィットも除去。ppmは各ROI平均bで規格化。',
  '目的RMS=√(残差分散+λ×傾斜分散)/平均b。中心軸の局所微分と、ここに示すROI一次傾斜は別の量です。',
  'D01/D02は旧42個の同一2D設計を60/80mmに押出し。内側強度は最大約3倍。旧くさびヨーク。D03以降は全強度1・切り下げヨーク。',
  '同じ物理解の次数・外境界検証は重複カードにせず、数値出典へ保存。D03は初期評価で、最終検証済み最適解ではありません。',
  '図のz範囲は各図内に明記。対数色軸は共通1〜3000mT。流線は中央断面への投影であり3D空間の流線そのものではありません。',
  '材料は元ケースの暫定鋼B–H/N40を維持。厳密KKT・大域最適や製造強度の保証を追加していません。詳細な数値と出典はCSV/JSONを参照。']
 for s in notes:y=para(x+7,y,s,256,7.1,10)-4
 if pending:para(x+7,y,'z35最適化は進行中。未確定値は本表へ掲載していません。',256,8,11)
pages=math.ceil((len(rows)+1)/6)
for p in range(pages):
 header()
 for j in range(6):
  i=p*6+j;x=20+(j%2)*285;top=H-65-(j//2)*245
  if i<len(rows):card(rows[i],x,top)
  elif i==len(rows):notes(x,top)
 footer(p+1,pages);c.showPage()
c.save()
audit=json.loads((R/'source_hashes.json').read_text(encoding='utf-8'));bad=[p for p,d in audit.items() if hashlib.sha256(Path(p).read_bytes()).hexdigest()!=d['sha256']];assert not bad,bad
(R/'build_check.json').write_text(json.dumps(dict(pages=pages,ready_cases=len(rows),pending=len(pending),source_files_unchanged=len(audit),visual_review='pending',FEM_solves=0),indent=2),encoding='utf-8')
print(out)
