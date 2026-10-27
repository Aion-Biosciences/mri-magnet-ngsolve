"""Package existing verified catalog assets into independent ZIPs under 40 MB."""
from pathlib import Path
import zipfile,json,hashlib
ROOT=Path(__file__).resolve().parent
SRC=ROOT/'main20x20_reusable_figures_and_data.zip'
OUT=ROOT/'small_packages';OUT.mkdir(exist_ok=True)
def digest(b):return hashlib.sha256(b).hexdigest()
before=digest(SRC.read_bytes())
readme='''20×20 mm主磁石カタログ・再利用ファイル（通常ZIP、専用分割ツール不要）

01_figures: 全14ケースの高解像度PNG/SVGとカタログ用短縮図。
02_data_C01-C06: 旧24個・30個・42個z70の6ケースの数値データ、共通コード・指標・出典。
03_data_C07-C14: 42個z90と固定ROI7ケースの数値データ、共通コード・指標・出典。

各ZIPは単独で通常展開でき、含まれる図やデータを利用できます。全14ケースのカタログを再生成する場合は3つを同じフォルダに展開してください。02/03に重複する共通コード・指標・出典は同一内容です。個別ケースだけの作図は当該ケースのデータと plot_case.py Cxx で可能です。

PDFは既に別途納品済みのため、ここには重複収録していません。元の約103MB ZIP、元図・数値データ、解析条件は変更していません。EC2起動・追加解析は行っていません。各ZIP内の専用MANIFEST_partXX_SHA256.jsonは、収録各ファイルのバイト数とSHA-256を記録しています。
'''
records=[];union=set()
with zipfile.ZipFile(SRC) as source:
 original_manifest=json.loads(source.read('DELIVERABLE_SHA256.json'))
 common=[n for n in source.namelist() if '/' not in n and n not in ['DELIVERABLE_SHA256.json','main20x20_optimization_catalog_A4.pdf']]
 groups=[('01_figures_PNG_SVG_all14.zip',[n for n in source.namelist() if n.startswith(('figures/','cards/'))]),
         ('02_data_code_sources_C01-C06.zip',common+[n for n in source.namelist() if n.startswith(tuple(f'data/C{i:02d}/' for i in range(1,7)))]),
         ('03_data_code_sources_C07-C14.zip',common+[n for n in source.namelist() if n.startswith(tuple(f'data/C{i:02d}/' for i in range(7,15)))])]
 for part,(name,names) in enumerate(groups,1):
  payload={n:source.read(n) for n in names}
  for n,b in payload.items():assert digest(b)==original_manifest[n]['sha256'],n
  union.update(names);payload['README_SPLIT_JA.txt']=readme.encode('utf-8')
  manifest={n:{'bytes':len(b),'sha256':digest(b)} for n,b in payload.items()}
  doc={'part':part,'original_archive_sha256':before,'files':manifest}
  mname=f'MANIFEST_part{part:02d}_SHA256.json';payload[mname]=json.dumps(doc,ensure_ascii=False,indent=2).encode('utf-8')
  target=OUT/name
  with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
   for n,b in payload.items():z.writestr(n,b)
  assert target.stat().st_size<40_000_000
  with zipfile.ZipFile(target) as z:
   assert z.testzip() is None
   for n,v in manifest.items():assert digest(z.read(n))==v['sha256'],n
  records.append({'file':name,'path':str(target),'bytes':target.stat().st_size,'decimal_MB':target.stat().st_size/1e6,'sha256':digest(target.read_bytes()),'entries':len(payload),'all_members_hash_verified':True})
 missing=set(source.namelist())-union
 assert missing=={'DELIVERABLE_SHA256.json','main20x20_optimization_catalog_A4.pdf'},missing
assert digest(SRC.read_bytes())==before
result={'original_archive_unchanged':True,'original_archive_sha256':before,'all_original_assets_preserved_except_separately_delivered_pdf_and_replaced_manifest':True,'archives':records}
(OUT/'SPLIT_VERIFICATION.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
