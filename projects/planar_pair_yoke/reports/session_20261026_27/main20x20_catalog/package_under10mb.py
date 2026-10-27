from pathlib import Path
import zipfile,json,hashlib,csv,io,sys
ROOT=Path(__file__).resolve().parent;OUT=ROOT/'packages_under10MB';OUT.mkdir(exist_ok=True)
SRC=ROOT/'main20x20_reusable_figures_and_data.zip'
def sha(b):return hashlib.sha256(b).hexdigest()
before=sha(SRC.read_bytes());result=[]
with zipfile.ZipFile(SRC) as src:
 original=json.loads(src.read('DELIVERABLE_SHA256.json'))
 def write(name,names,description):
  data={n:src.read(n) for n in names}
  for n,b in data.items():assert sha(b)==original[n]['sha256'],n
  buf=io.StringIO();w=csv.writer(buf);w.writerow(['path','bytes','sha256'])
  for n,b in data.items():w.writerow([n,len(b),sha(b)])
  data['CONTENTS_'+name[:-4]+'.csv']=buf.getvalue().encode('utf-8-sig')
  readme='通常の独立ZIPです。分割アーカイブ専用ソフトは不要です。個々のファイルは分断していません。全ファイルを同じフォルダに展開すると元の配置を復元できます。\n'+description+'\n元PDFは別途納品済みです。元データ・画像の変更や再解析は行っていません。'
  data['README_'+name[:-4]+'.txt']=readme.encode('utf-8')
  target=OUT/name
  with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
   for n,b in data.items():z.writestr(n,b)
  assert target.stat().st_size<10_000_000,(name,target.stat().st_size)
  with zipfile.ZipFile(target) as z:
   assert z.testzip() is None
   for n,b in data.items():assert sha(z.read(n))==sha(b),n
  result.append({'file':name,'path':str(target),'bytes':target.stat().st_size,'MB':target.stat().st_size/1e6,'description':description,'source_members':names,'sha256':sha(target.read_bytes()),'hash_verified':True})
 if sys.argv[1]=='figures':
  for lo,hi in [(1,7),(8,14)]:
   names=[n for n in src.namelist() if n.startswith(tuple(f'figures/C{i:02d}_' for i in range(lo,hi+1)))]
   assert all(src.getinfo(n).file_size<10_000_000 for n in names)
   write(f'figures_C{lo:02d}-C{hi:02d}_PNG_SVG.zip',names,f'C{lo:02d}～C{hi:02d}の再利用用高解像度PNG/SVG。各7ケース、14図ファイル。')
 else:
  names=[n for n in src.namelist() if not n.startswith('figures/') and n not in ['DELIVERABLE_SHA256.json','main20x20_optimization_catalog_A4.pdf']]
  # Complete files, packed below 9 MB with metadata headroom; no .z01 pieces.
  bins=[];sizes=[]
  for n in sorted(names,key=lambda n:src.getinfo(n).compress_size,reverse=True):
   size=src.getinfo(n).compress_size+len(n.encode())*2+400
   where=next((i for i,s in enumerate(sizes) if s+size<8_950_000),len(bins))
   if where==len(bins):bins.append([]);sizes.append(0)
   bins[where].append(n);sizes[where]+=size
  for i,names in enumerate(bins,1):
   names.sort();cases=sorted(set(n.split('/')[1] for n in names if n.startswith('data/')))
   cards=sum(n.startswith('cards/') for n in names);common=sum('/' not in n for n in names)
   desc=f'完全な個別ファイルを収録。数値データ: {", ".join(cases) or "なし"}。カタログ用図{cards}件、共通コード・指標・出典{common}件。ケースによって関連ファイルが他ZIPにもあります。内容一覧CSV参照。'
   write(f'data_code_sources_{i:02d}.zip',names,desc)
  union=[n for r in result for n in r['source_members']];assert len(set(union))==len(union)==len(names if False else [n for n in src.namelist() if not n.startswith('figures/') and n not in ['DELIVERABLE_SHA256.json','main20x20_optimization_catalog_A4.pdf']])
assert sha(SRC.read_bytes())==before
(OUT/(sys.argv[1]+'_index.json')).write_text(json.dumps({'original_archive_sha256':before,'original_unchanged':True,'archives':result},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps([{k:v for k,v in r.items() if k!='source_members'} for r in result],ensure_ascii=False,indent=2))
