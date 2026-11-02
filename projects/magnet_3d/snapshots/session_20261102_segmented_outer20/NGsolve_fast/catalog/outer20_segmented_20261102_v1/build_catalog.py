"""Editable Japanese A4 catalog. Uses saved, validated field data only."""
from pathlib import Path
import json,math,hashlib
from datetime import datetime,timezone
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor,white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph,Table,TableStyle
from reportlab.lib.styles import ParagraphStyle
from PIL import Image
C=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf8'))
d=read(C/'catalog_data.json');cases=d['cases'];quality=read(C/'axis_quality.json')
pdfmetrics.registerFont(TTFont('Yu','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0))
pdfmetrics.registerFont(TTFont('YuB','C:/Windows/Fonts/YuGothB.ttc',subfontIndex=0))
pdfmetrics.registerFontFamily('Yu',normal='Yu',bold='YuB')
NAVY=HexColor('#16354b');TEAL=HexColor('#147d88');GRAY=HexColor('#53636e');PALE=HexColor('#edf4f7');ORANGE=HexColor('#9a5e15')
OUT=C/'output/pdf/segmented_outer20_design_catalog.pdf';cv=canvas.Canvas(str(OUT),pagesize=A4,pageCompression=1)
cv.setTitle('分割20 mm外側磁石 設計候補カタログ');cv.setAuthor('NGsolve_fast / Deer');cv.setSubject('4 independently validated adopted candidates; not certified optima')
W,H=A4;page=0;layout=[]
def text(s,x,y,w=182,size=10,leading=None,color=NAVY,bold=False,maxh=None):
 st=ParagraphStyle('j',fontName='YuB' if bold else 'Yu',fontSize=size,leading=leading or size*1.5,textColor=color,wordWrap='CJK',splitLongWords=True)
 p=Paragraph(s,st);aw,ah=p.wrap(w*mm,1000)
 if maxh is not None:assert ah<=maxh*mm+.1,(page,s[:70],ah/mm,maxh)
 assert y+ah/mm<284,(page,'page overflow',y+ah/mm,s[:60])
 p.drawOn(cv,x*mm,H-y*mm-ah);layout.append(dict(page=page,type='text',x=x,y=y,width=w,height=ah/mm,content=s))
 return ah/mm
def image(rel,x,y,w,h):
 p=C/rel;im=Image.open(p);iw,ih=im.size;scale=min(w*mm/iw,h*mm/ih);ww=iw*scale;hh=ih*scale
 cv.drawImage(str(p),x*mm+(w*mm-ww)/2,H-y*mm-hh,width=ww,height=hh,mask='auto')
 layout.append(dict(page=page,type='image',path=str(rel),x=x,y=y,width=ww/mm,height=hh/mm))
def table(rows,x,y,widths,size=9,rowh=None):
 ss=ParagraphStyle('cell',fontName='Yu',fontSize=size,leading=size*1.35,textColor=NAVY,wordWrap='CJK')
 cells=[[Paragraph(str(v),ss) for v in row] for row in rows]
 t=Table(cells,colWidths=[v*mm for v in widths],rowHeights=[rowh*mm]*len(rows) if rowh else None)
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),PALE),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,0),.7,TEAL),('LINEBELOW',(0,1),(-1,-1),.3,HexColor('#d4dfe4'))]))
 tw,th=t.wrapOn(cv,W,H);assert y+th/mm<284,(page,'table overflow',y+th/mm);t.drawOn(cv,x*mm,H-y*mm-th);layout.append(dict(page=page,type='table',x=x,y=y,width=tw/mm,height=th/mm,rows=rows));return th/mm
def new(title,kicker='DESIGN CATALOG / OUTER 20 mm × 3'):
 global page
 if page:cv.showPage()
 page+=1
 cv.setFillColor(NAVY);cv.rect(0,H-12*mm,W,12*mm,fill=1,stroke=0)
 cv.setFont('Yu',8);cv.setFillColor(white);cv.drawString(14*mm,H-8*mm,kicker)
 text(title,14,21,size=20,bold=True,maxh=16)
 cv.setStrokeColor(HexColor('#b7cbd5'));cv.line(14*mm,14*mm,196*mm,14*mm)
 cv.setFillColor(GRAY);cv.setFont('Yu',7);cv.drawString(14*mm,9*mm,'NGsolve_fast · Deer RTX 5090 | 2026-11-02 | 非公開設計資料');cv.drawRightString(196*mm,9*mm,f'{page:02d} / 13')
def section(s,y):text(s,14,y,size=12,bold=True,color=TEAL,maxh=9)
def dur(s):
 s=int(round(s));h,s=divmod(s,3600);m,s=divmod(s,60);return f'{h}時間{m:02d}分{s:02d}秒' if h else f'{m}分{s:02d}秒'
def shortstop(c):return {'A':'対称性ガード停止','B':'反復上限','C':'反復上限（3＋27）','D':'境界感度ガード停止'}[c['id']]
def pstr(v):return f'{v:,.0f}'
# 01 overview
new('分割20 mm外側磁石 設計候補カタログ')
text('奥行62 mm・底部連続スリットヨークの4候補を、保存済みの独立検証結果から比較する。全候補で採用場は収束し物理制約を満たすが、最適性・KKT収束は未認証。',14,42,size=11,maxh=27)
section('採用候補の比較 — 各設計固有のROIで評価',76)
rows=[['候補','ROI中心<br/>z [mm]','変数数','平均 |B|<br/>[mT]','raw RMS<br/>[ppm]','傾斜除去RMS<br/>[ppm]','3D傾斜ノルム<br/>[T/m]']]
for c in cases:
 f=c['final'];rows.append([c['id'],c['roi_z_mm'],c['variables'],f"{f['mean_mT']:.3f}",pstr(f['total_RMS_ppm']),pstr(f['residual_RMS_ppm']),f"{f['gradient_norm_T_m']:.4f}"])
table(rows,14,88,[14,21,18,30,31,34,34],size=9,rowh=13)
image('figures/overview.png',14,163,182,65)
text('白丸＝初期、塗り丸＝採用。線は同一ケース内の変化を示す。ROI高さと配置・縮約が異なるため、ケース間の値だけで単純な優劣順位は付けられない。',14,231,size=9,maxh=18)
text('<b>読みどころ</b>　B（z32）は60.56 mT、raw RMS 5,054 ppm。D（z40・最下段下降）は傾斜除去RMS 3,183 ppm。C（z50）は平均30.86 mTを確保する一方、raw RMSは19,151 ppm。いずれも目的関数が初期値から低下した。',14,252,size=10,maxh=28)
# 02 conditions
new('共通条件と、4候補の違い')
table([
 ['項目','共通条件'],
 ['外側磁石','20 × 20 × 20 mmを左右各3個、計6個。y中心 −21 / 0 / +21 mm、分割間隙1 mm、全長62 mm。形状・磁化・接触面を角度に連動。'],
 ['内側磁石','5 × 5 mm断面60個、3 × 3 mm断面30個。全90個、奥行11.2 mm × 5、間隙1.5 mm × 4。3 mm角の元6本は＋z 2 mm移動済み。'],
 ['ヨークと座標','中央上面 z=0、底面 z=−12 mm、基準幅80 mm、奥行62 mm。外側接触部だけ幅1 mmスリット。床 z=−9 mm、底部連続厚3 mm。'],
 ['ROI','一様体積重みの楕円体、全径 x/y/z = 15/10/3 mm。中心 x=y=0、zは各ケース値。'],
 ['材質・物理','N40、Br=1.27984394 T、μr=1.05、磁力倍率1。鉄は非線形 ma2015 / vacuum_c1（45鋼の暫定モデル）。'],
 ['制約','体積平均 |B| ≥ 28 mT。非接触部 ≥ 0.5 mm、ヨーク残厚 ≥ 3 mm。元の角度範囲を維持（外角7〜26.743684°）。'],
 ['計算経路','Deer RTX 5090、既存GPU再利用・FP64経路。採用値は独立 cold p4。p5・外境界拡張・ROI積分で照合。']
 ],14,44,[30,152],size=9)
text('初期角は4候補とも旧60 mm・z36の採用角から設定し、外側は各13.392341°。C/Dは外側の手前と奥を同一変数に写像した。同じ開始角でもROIと配置が違うため、初期磁場は異なる。',14,143,size=9,maxh=22)
section('配置と変数縮約',179)
table([['候補','最下段','外側の奥行方向','自由度'],['A / z36・B / z32','未下降','手前・中央・奥の3角度を独立','27＋3＝30'],['C / z50・D / z40','20個を−z 1 mm','手前と奥を共有、中央は独立','27＋2＝29']],14,190,[42,37,71,32],size=9,rowh=12)
text('左右は全候補で鏡映・角度符号反転。内側は9左右ペア × 奥行3群（中央・隣接対・端対）＝27変数で、前後を共有する。',14,229,size=9,maxh=15)
text('<b>目的関数</b>　J = Var[ |B| − 3D一次フィット ] / 平均|B|² ＋ λ ‖g‖² / (1 T/m)²。λ = 4.562227340614752 × 10<super>−5</super>を固定。1 T/mはsoft目標で、hard制約ではない。raw RMSは傾斜込み、detrended RMSは3D一次傾斜除去後。ppmは各ROI平均|B|を基準とする。',14,250,size=9,maxh=29)
# 03 geometry details
new('スリットと最下段の変更範囲')
text('Dの採用CADを例示。上側の異角度接続部だけを切り欠き、中央ヨークと底側3 mmは一体で残す。左右外側の磁石間隙 y=−11〜−10、+10〜+11 mmに一致する。',14,43,size=10,maxh=21)
image('sources/D/output/yoke_connection_detail.png',14,68,182,140)
image('sources/D/output/lower_row_detail.png',14,212,182,61)
text('下降対象：最下段5 mm角の元4本 × 奥行5個＝20個。中心高さを5.5→4.5 mm、他の中心位置は維持。',14,274,size=8,maxh=9)
# 04-11 case pages
stops={
 'A':'13試行目で行列対称性ガード（相対1e−12）を超過。失敗候補を除外し評価12を採用。原因未解決・最適化未収束。',
 'B':'30反復の上限で終了。optimizer_success=false。採用場と独立検証は合格、最適性は未認証。',
 'C':'旧v1の3反復後、CAD上限で形状微分が未定義となり停止。検証済み片側再メッシュ差分へ修復しv2で27反復、合計30反復の上限。',
 'D':'28反復目で境界差分のh/h2感度差5.633%が基準3%を超過。勾配候補151を除外し、収束済み差分評価153の最良可行場を独立検証して採用。'
}
for c in cases:
 id=c['id'];z=c['roi_z_mm'];f=c['final'];q=quality[id];a=q['center'];sg=read(C/'sources'/id/'validation/final_slit_geometry.json')
 new(f'{id}  ROI z={z} mm — 形状と全体磁場')
 text(f"{c['variables']}変数 ／ 最下段{'1 mm下降' if c['lower_row_shift_mm'] else '未下降'} ／ 採用評価 {int(c['selected'].split('_')[1])} ／ {shortstop(c)}",14,42,size=10,maxh=10)
 image(c['figure_source'],14,55,182,88)
 text('実際の採用直方体とヨーク、半透明のROI。両視点ともXYZ等縮尺。磁石96個（内側90＋外側6）。',14,144,size=8.5,maxh=10)
 image(f'figures/{id}_global_field.png',14,160,105,93)
 table([['指標','初期','採用'],['平均 [mT]',f"{c['initial']['mean_mT']:.3f}",f"{f['mean_mT']:.3f}"],['raw [ppm]',pstr(c['initial']['total_RMS_ppm']),pstr(f['total_RMS_ppm'])],['除去後 [ppm]',pstr(c['initial']['residual_RMS_ppm']),pstr(f['residual_RMS_ppm'])],['‖g‖ [T/m]',f"{c['initial']['gradient_norm_T_m']:.4f}",f"{f['gradient_norm_T_m']:.4f}"],['J ×10⁵',f"{c['initial']['J']*1e5:.3f}",f"{f['J']*1e5:.3f}"]],123,158,[30,21,22],size=8,rowh=7.8)
 outer=c['outer_front_center_back_deg']
 text(f"外角（y− / 中央 / y＋）[°]<br/>{outer[0]:.6f} / {outer[1]:.6f} / {outer[2]:.6f}<br/>最小非接触隙間 {f['minimum_gap_mm']:.6f} mm<br/>内側–ヨーク最小 {sg['minimum_inner_yoke_distance_mm']:.4f} mm<br/>最適化 {dur(c['timing']['optimization_s'])}<br/>全体経過 {dur(c['timing']['overall_elapsed_s'])}",123,209,w=73,size=8,leading=11.6,maxh=40)
 text('全体断面：y=0、共通対数色域0.1〜2000 mT。黄線＝磁石、白線＝ヨーク、桃色＝ROI。有限要素領域内の表示窓であり、全計算境界ではない。',14,253,w=105,size=8,maxh=17)
 text(stops[id],123,252,w=73,size=8,leading=11.2,maxh=28)
 new(f'{id}  ROI分布と中心Z軸')
 text('ROI拡大：上段 |B|、下段 3D一次傾斜除去残差。磁場色域はケースごと、残差は全候補共通 ±30,000 ppm。各断面は楕円体内のみ。表示縦横比は視認性のため変更。',14,42,size=9,maxh=19)
 image(f'figures/{id}_roi.png',14,64,182,80)
 image(f'figures/{id}_axis.png',14,152,182,112)
 text(f"軸中心 |B| = {a['B_mT']:.6f} mT、局所 d|B|/dz = {a['direct_gradient_T_m']:.6f} T/m。緑帯はROI軸上範囲 {z-1.5:.1f}〜{z+1.5:.1f} mm。局所微分はROI体積3Dフィットの‖g‖とは別の量。黄帯 z=2〜30 mmは次数依存が大きくピーク未認証。",14,265,size=8.3,leading=11.5,maxh=18)
# 12 comparison and validation
new('中心軸の比較と検証範囲')
text('共通軸 x=y=0、z=2〜100 mm。色点は各設計のROI中心。主成分はBxだが、図はベクトルの大きさ |B| とその局所微分を示す。軸は全4ケースで空気中にある。',14,43,size=10,maxh=22)
image('figures/axis_comparison.png',14,68,182,117)
section('独立検証 — 全4候補で既存受入基準を満たす',191)
rows=[['候補','p4→p5<br/>平均差 [mT]','p4→p5<br/>J相対差 [%]','外境界拡張<br/>J相対差 [%]','ROI軸上 p4/p5<br/>最大勾配差 [T/m]']]
for c in cases:
 k=c['checks']['discretization_comparisons'];rows.append([c['id'],f"{k['p5']['differences']['mean_mT']:.6f}",f"{100*k['p5']['differences']['relative_J']:.5f}",f"{100*k['outer']['differences']['relative_J']:.5f}",f"{quality[c['id']]['ROI']['gradient_max_difference_T_m']:.6f}"])
table(rows,14,204,[14,39,39,42,48],size=8,rowh=9)
text('cold再計算、p5、外境界480→960 mm、ROI積分増密化、最終形状・接触検査を確認。最適化の収束認証とは別である。Bの軸勾配ゼロ候補はp4で30.30552 mm、p5で30.30152 mm。A/C/Dは30〜100 mmで候補なし。',14,253,size=9,maxh=24)
# 13 provenance
new('出典、再現方法、残る制約')
text('数値は FINAL_SUMMARY.json、選択候補、cold case3d.json、各独立検証記録から再取得した。各候補の最終角度CSV、元の設定と軽量証拠、軸上全成分CSVを本カタログフォルダに収録する。',14,43,size=9.5,maxh=22)
y=70
for c in cases:
 text(f"<b>{c['id']}</b>　{c['run']}<br/>採用：{c['selected']}",14,y,size=8,leading=11,maxh=17);y+=19
section('時間の集計範囲と終了理由',151)
text('A：run準備〜元報告書の時刻から全体42分27秒を復元（先行検討時間は含まない）。B：準備〜検証・図・報告で54分43秒。C：旧v1失敗、回復検証、v2継続を含む2時間39分27秒。D：準備〜報告QAと最初の保存拒否まで2時間13分44秒（以後の保存再試行は除く）。したがって全体時間は純粋な計算速度の比較ではない。最適化本体時間は各ケース頁に別記した。',14,163,size=9,maxh=32)
section('再現と精度の扱い',201)
text('編集元：build_catalog.py、build_figures.py、catalog_data.json。図の再生成は保存NPZだけを読む。sample_saved_fields.pyは保存mesh/potentialを既存環境で読む任意の再抽出用。source_manifest.jsonに元ファイルのパスとSHA256を記録し、大容量の場は元runに保持した。本カタログ作成で追加した最適化・全場求解は0件。',14,213,size=8.8,maxh=27)
text('軸微分は空気中の保存ポテンシャルの要素内二階微分から評価し、複数刻み差分・p4/p5と照合。要素境界は線を切って表示した。z=2〜30 mmのピークや細かいゼロ点は未認証。スリットは単一閉ソリッド・左右対称・接触・残厚を検査済みだが、工具径、鋭角、加工公差、磁石組立性は未認証。',14,242,size=8.8,maxh=27)
text('除外：旧連続接続ヨークv1（左右鏡映不整合、不採用）、旧v2（検証中止の参考設計）。Cの旧v1は同じ最適化の途中工程として扱い、独立候補に数えない。',14,272,size=7.7,leading=10,maxh=11)
assert page==13
cv.save()
(C/'layout_manifest.json').write_text(json.dumps(layout,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(C/'build_record.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'pdf':str(OUT),'pages':page,'new_FEM_solves':0,'new_optimization_iterations':0,'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf8')
print(str(OUT));print('pages',page)
