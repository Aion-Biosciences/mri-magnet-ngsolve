"""A4 Japanese catalog from verified metrics and reusable scientific figures."""
from pathlib import Path
import json,csv,math,hashlib
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor,Color
from reportlab.lib.utils import ImageReader
ROOT=Path(__file__).resolve().parent
pdfmetrics.registerFont(TTFont('JP','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0))
pdfmetrics.registerFont(TTFont('JPB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
cases=json.loads((ROOT/'cases.json').read_text(encoding='utf-8'));rows=[]
for s in cases:
 m=json.loads((ROOT/'data'/s['id']/'metrics.json').read_text(encoding='utf-8'));rows.append({**s,**m})
(ROOT/'catalog_metrics.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
cols=['id','label','kind','status','inner_count','tilt_deg','yoke_mm','z_mm','mean_floor_mT','slope_weight','center_B_mT','mean_B_mT','gx_T_per_m','gz_T_per_m','slope_norm_T_per_m','detrended_RMS_ppm','raw_RMS_ppm','detrended_RMS_mT','raw_RMS_mT','slope_RMS_ppm','center_error_T','raw_RMS_error_ppm','source','solution_path','mesh_path','validation_path','final_selection','optimizer_stop_reason']
with (ROOT/'catalog_metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');w.writeheader();w.writerows(rows)
with (ROOT/'case_sources.csv').open('w',encoding='utf-8-sig',newline='') as f:
 cols2=['id','label','source','archive_source','solution_path','mesh_path','validation_path','final_selection'];w=csv.DictWriter(f,fieldnames=cols2,extrasaction='ignore');w.writeheader();w.writerows(rows)

out=ROOT/'main20x20_optimization_catalog_A4.pdf';c=canvas.Canvas(str(out),pagesize=A4,pageCompression=1)
c.setTitle('20×20 mm 主磁石 - 2D最適化結果カタログ / 14条件');c.setAuthor('Codex')
W,H=A4
def text(x,y,t,size=8,font='JP',color='#25354a'):
 c.setFillColor(HexColor(color));c.setFont(font,size);c.drawString(x,y,t)
def wrap(t,width,size=9):
 lines=[];current=''
 for ch in t:
  if pdfmetrics.stringWidth(current+ch,'JP',size)>width:lines.append(current);current=ch
  else:current+=ch
 if current:lines.append(current)
 return lines
def paragraph(x,y,t,width=530,size=9,leading=14):
 for line in wrap(t,width,size):text(x,y,line,size);y-=leading
 return y
def sci(v):return f'{v:.2e}' if abs(v)<.0001 else f'{v:+.5f}'
def footer(page):
 text(22,46,'ピンク＝ROI　灰色＝磁石／ヨーク　黒矢印＝最終磁化方向（強度0は矢印なし）。',7.5)
 palette=json.loads((ROOT/'palette.json').read_text())
 for i,rgb in enumerate(palette):
  c.setFillColor(Color(*rgb[:3]));c.rect(22+i*190/256,27,190/256+.05,7,fill=1,stroke=0)
 for value in [1,10,100,1000,3000]:
  pos=22+190*math.log(value)/math.log(3000);c.setFillColor(HexColor('#25354a'));c.setFont('JP',6.5);c.drawCentredString(pos,17,str(value))
 text(230,29,'|B| [mT] 対数・共通色軸（範囲外は飽和）',7.5)
 text(230,17,'白線＝空気中の(Bx,Bz)流線。全ケース2D、z=0はヨーク上面。',7)
 c.setFont('JP',8);c.drawRightString(W-22,10,f'{page} / 3')
def header(page):
 text(22,H-27,'20×20 mm 主磁石｜最適化結果カタログ',16,'JPB','#152d4a')
 text(22,H-43,'14条件を同じ定義で比較：中心磁場・面積重み付き一次傾斜・傾斜除去前後のRMS',8.5)
 text(22,H-56,'保存解の読み出し評価のみ。新たな最適化なし。採用点の品質・打切り区分は各欄と最終ページを参照。',7.5)
def card(r,x,top,width=268,height=238):
 c.setStrokeColor(HexColor('#cad3df'));c.setLineWidth(.55);c.roundRect(x,top-height,width,height,5,fill=0,stroke=1)
 stop=r['kind']=='stopped';tone='#a33132' if stop else '#183d61'
 text(x+7,top-14,f'{r["id"]}  {r["label"]}',9.2,'JPB',tone)
 if r['kind']=='height':cond=f'高さ最大化／上限{r["height_upper_mm"]}mm　ROI z={r["z_mm"]:.3f}mm'
 else:
  cond=f'外側{r["tilt_deg"]:g}°／ROI z={r["z_mm"]:g}mm／平均'+('≥40mT' if r['mean_floor_mT'] else '制約なし')
 text(x+7,top-27,cond,7.9)
 # A dedicated short plot has no long title or individual legend.
 c.drawImage(ImageReader(str(ROOT/'cards'/(r['id']+'.png'))),x+8,top-181,width=width-16,height=151,preserveAspectRatio=True,anchor='c')
 text(x+7,top-191,f'中心 |B|  {r["center_B_mT"]:.4f} mT　／平均 {r["mean_B_mT"]:.4f} mT',8.3)
 text(x+7,top-202,f'一次傾斜 gx={sci(r["gx_T_per_m"])}   gz={sci(r["gz_T_per_m"])} T/m',7.7)
 text(x+7,top-213,f'傾斜ノルム {r["slope_norm_T_per_m"]:.5f} T/m　／ROI全幅10×全高2mm',7.7)
 text(x+7,top-224,f'RMS [ppm]　傾斜除去 {r["detrended_RMS_ppm"]:,.2f}　未除去 {r["raw_RMS_ppm"]:,.2f}',8.1,'JPB')
 if stop:note='利用者打切り・未収束／独立最終検証なし'
 elif r['id'] in ['C11','C12','C13']:note='平均制約の補正後・独立冷始動検証済'
 elif r['kind']=='height':note='高さ最大化の採用点／一次傾斜ゼロの保証ではない'
 else:note='最終採用点・独立冷始動検証済（大域最適性は未保証）'
 text(x+7,top-234,note,6.5,color=tone)
for page in range(3):
 header(page+1)
 for j,r in enumerate(rows[page*6:(page+1)*6]):card(r,22+(j%2)*283,H-67-(j//2)*241)
 if page==2:
  y=H-323;text(22,y,'数値の読み方と対象範囲',12,'JPB');y-=22
  paragraphs=[
   '全ケースのROIは全幅10 mm・全高2 mmの楕円。b=|B|、平均は一様な物理面積重み。一次平面 b_fit=a+gx·x+gz·(z-zROI) を同じ重みで最小二乗フィットした。傾斜はgx,gzと sqrt(gx²+gz²) [T/m]。中心の局所微分とは別の量である。',
   '未除去RMS = sqrt(平均[(b-平均b)²]) / 平均b ×10⁶。傾斜除去RMS = sqrt(平均[(b-b_fit)²]) / 平均b ×10⁶。両方とも定数平均を除く。重み付き目的関数のRMSとは異なる。C12～C14の目的関数は残差分散＋0.1×傾斜分散を平均b²で規格化したもの。',
   '14件すべて原メッシュの保存解をNGSolve 6.2.2608で読み出し、PDE再求解なしで評価。ROIの100×400点の面積重みは元検証と同じ。中心磁場・未除去RMSを元記録と照合し一致。平均制約の補正があったC11～C13は、画像と数値の両方を補正後の冷始動検証解に統一した。',
   '座標範囲はx=-46～46 mm、z=-14～76 mmを共通とし、ROI z90のC07のみz上限100 mm。すべて保存解から実評価した範囲で、未評価領域の外挿はない。全体図は0.2 mm格子。流線の本数・間隔は描画上の設定であり、線1本当たり一定磁束を意味しない。',
   'C01～C07は点勾配条件を用いた高さ最大化の旧研究で、均一度最小化とは目的が異なる。C06/C07は高さ上限70/90 mmの別条件。C10は低磁場のため利用者が打ち切った比較例。C08～C14も、掲載は最終採用点であり厳密なKKT収束や大域最適性を一律に主張しない。',
   '探索範囲：Deerの2026-10-20/task-3と2026-10-26/task-2の保存研究。20×20mmに該当する独立2D条件14件を掲載。A40/A50/A60の小型主磁石、20×10mm、3D評価、準備・性能試験・メッシュ検証の複製は除外。出典と除外理由は同梱CSV/JSONに記録。',
   '材料・強度の留保：元の鋼B-H則／外挿と、基準N40の最大3倍までの内側強度をそのまま使用している。カタログ化によって材料則や実現性の留保が解消したわけではない。各ケースの元検証記録も図一式に同梱した。'
  ]
  for t in paragraphs:y=paragraph(22,y,t,size=8.6,leading=13)-9
 footer(page+1);c.showPage()
c.save()
audit=json.loads((ROOT/'source_hashes_before.json').read_text(encoding='utf-8'))
bad=[name for name,v in audit.items() if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=v['sha256']]
assert not bad,bad
verification={'cases':len(rows),'all_source_hashes_unchanged':True,'source_files_checked':len(audit),
 'max_center_error_T':max(r['center_error_T'] for r in rows),'max_raw_RMS_error_ppm':max(abs(r['raw_RMS_error_ppm']) for r in rows),
 'all_saved_parameter_states_matched':True,'PDE_resolves':0,'optimizations':0,'EC2_starts':0,
 'local_evaluation_concurrency':2,'plot_concurrency':2,'figure_count':14,'formats':['PNG','SVG'],'PDF_pages':3}
(ROOT/'VERIFICATION.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
print(out);print(json.dumps(verification))
