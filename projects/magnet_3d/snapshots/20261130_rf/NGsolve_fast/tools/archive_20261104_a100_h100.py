"""Additive, reviewed archive of the requested 104 mm A100/H100 work.

No solver or network operations. Originals and existing snapshots stay frozen.
"""
import argparse, ast, csv, difflib, hashlib, json, re, shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image
from pypdf import PdfReader

P=Path(__file__).resolve().parents[1]
TAG='session_20261104_a100_h100_104mm'
STAGE=P/'artifacts'/('github_'+TAG)
SNAP=Path('projects/magnet_3d/snapshots')/TAG/'NGsolve_fast'
CAT=Path('catalog')/TAG
BASE='85a31ca6e8d8ffb33cee079fdf220e00b365001a'
RUNS=[
 'proposal_outer5_lower1_depth104_z40_20261103_v1',
 'opt_outer5_lower1_depth104_z40_a100_20261103_v1',
 'opt_outer5_lower1_depth104_z40_a100_20261103_v2',
 'opt_outer5_lower1_depth104_z36_a100_20261103_v1',
 'opt_outer5_lower1_depth104_z36_a100_20261103_v2',
 'opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1',
 'opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v2',
 'opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3',
 'opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1']
DESIGNS=[
 'outer5_lower1_depth104_z40_proposal','outer5_lower1_depth104_z40_a100_design',
 'outer5_lower1_depth104_z40_a100_recovery_design','outer5_lower1_depth104_z36_a100_design',
 'outer5_lower1_depth104_z36_a100_continuation_design','outer5_lower1_depth104_z38_xy15_h100_design',
 'outer5_lower1_depth104_z38_xy15_h100_continue5_design','outer5_yoke15_depth104_z38_xy15_h100_design']
PLOTS=['artifacts/'+s for s in ['axis_depth104_z40_a100_20261103_v1','axis_depth104_z40_a100_20261103_v2',
 'axis_depth104_z36_a100_20261103_v1','axis_depth104_z36_a100_20261103_v2',
 'axis_depth104_z38_xy15_h100_20261104_v1','axis_yoke15_depth104_z38_xy15_h100_20261104_v1',
 'proton_band_roi38_eval0180_20261104_v1']]
SUFFIX={'.py','.cpp','.cu','.cuh','.h','.hpp','.cmake','.sh','.ps1','.json','.jsonl','.csv','.tsv','.md','.txt','.yaml','.yml','.toml','.log','.png','.svg','.step','.brep','.pdf','.diff'}
SKIP={'.git','.aws','.codex','.ssh','.venv','__pycache__','.cache','.mplconfig','node_modules','cache','tmp','ipc'}
SECRET=[rb'-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----',rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',rb'https?://[^\s/@:]+:[^\s/@]+@',rb'(?:[?&](?:X-Amz-Signature|X-Goog-Signature|access_token|sig)=)[A-Za-z0-9%/+_-]{12,}',rb'(?i)(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\s*[=:]\s*["\x27][A-Za-z0-9_+/=-]{20,}["\x27]']
LIBID=re.compile(rb'\b(?:libfile|libdir|file)_[0-9a-f]{24,}\b')
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024**2),b''):h.update(b)
    return h.hexdigest()
def write(p,q):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(q,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
def check(f):
    b=f.read_bytes();suffix=f.suffix.lower();assert len(b)<=10*1024**2,f
    if suffix=='.png':
        with Image.open(f) as im:im.verify()
        return
    if suffix=='.pdf':
        pdf=PdfReader(f);assert len(pdf.pages)>0
        b='\n'.join(p.extract_text() or '' for p in pdf.pages).encode('utf8')
    elif suffix=='.npz':return
    elif suffix=='.py':ast.parse(b.decode('utf-8-sig'),filename=str(f))
    elif suffix=='.json':json.loads(b.decode('utf-8-sig'))
    elif suffix=='.jsonl':
        for line in b.decode('utf-8-sig').splitlines():
            if line.strip():json.loads(line)
    assert not any(re.search(p,b,re.I) for p in SECRET),('credential pattern',f)
    assert not LIBID.search(b),('Library identifier',f)
def verify(root):
    payload=[]
    for p in sorted((root/CAT).glob('payload_files_*.json')):payload+=read(p)
    assert payload
    for q in payload:
        f=root/q['path'];assert f.is_file() and f.stat().st_size==q['bytes'] and sha(f)==q['sha256'],q['path']
        check(f)
    files=[p for prefix in (CAT,SNAP.parent) for p in (root/prefix).rglob('*') if p.is_file()]
    for p in files:check(p)
    for r in RUNS[1:]:
        p=root/SNAP/'runs'/r/'independent_checks/results.json'
        if r.endswith('z38_xy15_h100_20261104_v2'):continue
        assert read(p)['accepted'],r
    assert read(root/SNAP/'runs'/RUNS[-1]/'completion.json')['complete']
    out=dict(passed=True,payload_files=len(payload),all_scoped_files=len(files),bytes=sum(p.stat().st_size for p in files),maximum_file_bytes=max(p.stat().st_size for p in files),new_solves=0,secret_findings=0)
    print(json.dumps(out),flush=True);return out
def prepare():
    assert not STAGE.exists(),'No overwrite of previous archive staging'
    sources={p for rel in ['runs/'+r for r in RUNS]+DESIGNS+PLOTS for p in (P/rel).rglob('*') if p.is_file()}
    for name in ['AGENTS.md','tools/manage.py','tools/prepare_setup_optimization.py','tools/check_20261104_static.py','tools/archive_20261104_a100_h100.py']:
        sources.add(P/name)
    STAGE.mkdir(parents=True);records=[];payload=[];omit=Counter();formats=Counter();redactions=[]
    for f in sorted(sources):
        rel=f.relative_to(P);parts=rel.parts;low=f.name.lower();suffix=f.suffix.lower()
        if suffix in {'.pem','.key','.pfx','.p12'} or low=='.env' or any(p in SKIP or p.lower().startswith('.library') for p in parts):
            omit['credentials/environment/cache excluded without reading']+=1;continue
        if any(x in low for x in ('library','receipt','credential','upload','download','identity','xattrs','ssh_public','host_key','transfer','remote_prepare','remote_launch','remote_python','remote_final_status')):
            omit['connection/transfer/Library bookkeeping excluded without reading']+=1;continue
        if low in {'heartbeat.json','status.json','active.lock','pipeline_process.json','optimization_process.json','preflight_process.json','continuation_process.json','postprocess_retry_process.json','final_remote_status.json','final_job_state.json','final_remote_readonly_status.json'} or suffix in {'.begin','.end'}:
            omit['transient process/heartbeat excluded']+=1;continue
        size=f.stat().st_size;digest=sha(f);reason=None
        plot=rel.as_posix().startswith('artifacts/axis_') or rel.as_posix().startswith(PLOTS[-1]+'/')
        if suffix not in SUFFIX:reason='raw/binary retained locally; restore by SHA256'
        elif size>(10*1024**2 if suffix in {'.png','.pdf'} else 2*1024**2):reason='above curated size limit; retained locally by SHA256'
        elif any(x in ('rendered','rendered_pages','pdf_pages','rendered_pdf','qa_pages') or x.startswith(('render_v','qa_render_')) for x in parts):reason='duplicate PDF rendering retained locally'
        elif 'evaluations' in parts and low not in {'fit_result.json','gradient.json','failure.json','worker_code_manifest.json','request.json','symmetry_checks.jsonl'} and 'diagnostics' not in parts:reason='intermediate duplicate; canonical code and scalar evidence retained'
        elif any(x in ('baseline','initial_evaluation','boundary_fd') for x in parts) and any(x in ('code','inputs_2d') for x in parts):reason='worker source duplicate; canonical run source retained'
        b=None;n=0
        if reason is None:
            b=f.read_bytes()
            if suffix not in {'.png','.pdf','.npz'}:
                if any(re.search(p,b,re.I) for p in SECRET):reason='credential pattern content excluded'
                elif parts[0]!='tools' and re.search(rb'(?i)(?:Deer_GPU\.pem|ssh_public_parameters|Users[\\/]+shiro[\\/]+\.ssh)',b):reason='operational SSH helper/reference excluded'
                else:b,n=LIBID.subn(b'REDACTED_LIBRARY_IDENTIFIER',b)
        records.append(dict(source_relative_path=rel.as_posix(),source_root='C:/dev/NGsolve_fast',bytes=size,sha256=digest,disposition=reason or ('Library ID redacted in archive copy' if n else 'copied unchanged')))
        if reason:omit[reason]+=1;continue
        target=STAGE/SNAP/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b);check(target)
        payload.append(dict(path=(SNAP/rel).as_posix(),source_relative_path=rel.as_posix(),bytes=len(b),sha256=sha(target),original_sha256=digest))
        formats[suffix]+=1
        if n:redactions.append(dict(path=rel.as_posix(),replacements=n))
        if len(payload)%300==0:print(json.dumps(dict(hashed=len(records),copied=len(payload))),flush=True)
    pairs=[('proposal_to104',RUNS[0],RUNS[1]),('stable_bddc_recovery',RUNS[1],RUNS[2]),('ROI40_to36',RUNS[2],RUNS[3]),('ROI36_to38xy15',RUNS[4],RUNS[5]),('h100_continue',RUNS[5],RUNS[7]),('yoke12_to15',RUNS[7],RUNS[8])]
    changes=[]
    for label,old,new in pairs:
        lines=[];names=[]
        for f in sorted((P/'runs'/new/'code').glob('*')):
            if f.suffix not in {'.py','.cpp'}:continue
            before=P/'runs'/old/'code'/f.name
            aa=before.read_text(encoding='utf-8-sig') if before.exists() else '';bb=f.read_text(encoding='utf-8-sig')
            if aa!=bb:
                names.append(f.name);lines+=difflib.unified_diff(aa.splitlines(True),bb.splitlines(True),fromfile=f'{old}/code/{f.name}',tofile=f'{new}/code/{f.name}',n=3)
        path=STAGE/CAT/'code_changes'/f'{label}.diff';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(''.join(lines),encoding='utf8')
        changes.append(dict(transition=label,changed_files=names))
    for label,rows in [('source_inventory',records),('payload_files',payload)]:
        for i in range(0,len(rows),400):write(STAGE/CAT/f'{label}_{i//400:03d}.json',rows[i:i+400])
    write(STAGE/CAT/'new_static_verification.json',read(P/'artifacts/session_20261104_static_checks.json'))
    prep=dict(utc=datetime.now(timezone.utc).isoformat(),private_repository='Aion-Biosciences/mri-magnet-ngsolve',base_commit=BASE,runs=RUNS,designs=DESIGNS,source_files_hashed=len(records),source_bytes=sum(q['bytes'] for q in records),payload_files=len(payload),payload_bytes=sum(q['bytes'] for q in payload),formats=dict(formats),omissions=dict(omit),redactions=redactions,code_transitions=changes,new_solves=0,originals_modified=False,size_policy='2 MiB general; final PNG/PDF up to 10 MiB. All NPZ/NPY, meshes, potentials, runtime binaries and large arrays remain local with hashes, respecting existing project Git ignores.')
    write(STAGE/CAT/'preparation.json',prep)
    (STAGE/SNAP.parent/'README.md').write_text(make_readme(),encoding='utf8')
    verify(STAGE);print(json.dumps(prep),flush=True)
def make_readme():
    return '''# 104 mm 分割磁石: A100 / H100 計算と15 mmヨーク

2026-11-03〜04の追加作業。従来のprivateリポジトリへの凍結アーカイブです。ここで計算を実行せず、必要なソースを別の作業領域にコピーして新規runを作成してください。

## 主な成果

- [最新15 mmヨーク計算報告書](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/CALCULATION_REPORT.md)
- [旧12 mm・同角度15 mm初期・15 mm最終の比較図](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/yoke_thickness_comparison.png)
- [実形状3D](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/geometry_3d.png) / [スリット拡大](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/yoke_connection_detail.png)
- [全体磁場・磁束線](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/global_field_streamlines_v2.png) / [中心Z軸](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/center_axis_field_gradient.png)
- [最新GPU使用率](NGsolve_fast/runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1/output/gpu_usage_timeline.png)
- [H100追加最大5反復の報告](NGsolve_fast/runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3/output/CONTINUATION_REPORT.md)
- [ROI中心基準の水素±20 kHz領域図（旧12 mm・eval0180）](NGsolve_fast/artifacts/proton_band_roi38_eval0180_20261104_v1/field_proton_pm20kHz.png)
- [BDDC安定化の原因・修正・検証](NGsolve_fast/outer5_lower1_depth104_z40_a100_recovery_design/NUMERICAL_RECOVERY.md)

## 計算履歴と採用状態

共通は全奥行104 mm、外側20 mm角5個/側・間隙1 mm、内側5片19.6 mm・間隙1.5 mm、磁石100個、30変数、最下段20個の1 mm下降、上側スリットと連続底部3 mmです。材質・目的・精度・28 mT下限・0.5 mm間隙制約は継承。各runのconfigを正とします。

|系列|停止・採用状態|
|---|---|
|A100 ROI40 v1|12反復、対称性ガード停止。trial33を独立検証して保全|
|A100 ROI40 v2|安定化修正と限定回帰検証後に18反復再開、通算30反復の上限。独立検証合格|
|A100 ROI36 v1|30反復上限。独立検証合格|
|A100 ROI36 v2|追加28 major callbacks（可行26・幾何棄却2）、通算58。trial107のCG実残差停止、trial106を独立検証して採用。原始fallbackの26という数は可行callbackのみで、termination_audit.jsonを参照|
|H100 ROI38・ROI15×15×3 v1|30反復上限、eval0180を独立検証して採用|
|H100追加 v2|入力manifest不足で新規反復0、採用結果なし。失敗記録を保全|
|H100追加 v3|上限5に対して4反復でSLSQP正常終了、通算34。独立検証合格|
|H100ヨーク15 mm|厚み12→15 mmを下側へ、角度上限26.743684→36.869898°。26反復でSLSQP正常終了。eval0034採用、全独立検証合格|

いずれも厳密KKT・大域最適性の認証ではありません。過去の数値停止を成功扱いしていません。15 mm案はraw RMS2568.833 ppm、平均39.696032 mT、ROI体積fit傾斜0.09959025 T/m。間隙余裕約22 µm、鋼残厚の余裕0 mmで、製造公差未認証です。ROI位置・寸法が異なる系列を単純に順位付けしないでください。±20 kHz図は最新15 mm案ではなく元の指定eval0180です。

## 再現・検証・保存範囲

各runのcode/config/inputs_2dと設計ドライバを保存。cache_bddc_stable_source.cppは対称化や閾値緩和ではなく局所Cholesky解法で数値安定性を改善した分離ビルドです。検証済みの精度、FP64経路、感度と境界角の再メッシュ片側差分を維持。H100の反復/GPUログと図、既存のcold/p5/外境界/ROI/幾何監査を収録しています。

今回新規に実行したのは静的構文、モデル縮約・ROI・幾何制約Jacobian、ファイル/秘密/サイズ/リンク/ステージ整合の確認のみです。重い最適化・磁場求解は再実行していません。古い10変数向けtest_case_change.py等は由来の凍結証拠で、104 mmモデルのテストとして実行しないでください。現在用のチェックはtools/check_20261104_static.pyです。

Gitは完全な生データバックアップではありません。mesh/potential/全NPZ・NPY/共有ライブラリ/転送tarと重複中間物はC:/dev/NGsolve_fastに保全し、repository catalog/session_20261104_a100_h100_104mm/source_inventory_*.jsonに場所・サイズ・SHA256を記録。一般2 MiB、最終PNG/PDFのみ10 MiBを上限とします。既存projectのNPZ除外ルールを維持し、原本は変更しません。軸・周波数図のPNG/CSV/生成コードを収録し、配列を必要とする再描画ではハッシュで照合したローカル原本を使用してください。

秘密鍵・認証情報・SSH接続設定・Library転送管理・環境キャッシュ・無関係な円盤/Fusion案件は含めません。元manifest内の省略済みファイルへの参照は原本保全記録です。このsnapshotのpayload_files一覧がGit収録範囲の正本です。原本の絶対パスは当時の由来であり、このsnapshot単独で重い計算を無条件実行できるという意味ではありません。
'''
def install(repo):
    repo=repo.resolve();assert repo==Path('C:/dev/ngsolve-magnet-design').resolve()
    verify(STAGE)
    for prefix in (CAT,SNAP.parent):assert not (repo/prefix).exists()
    for prefix in (CAT,SNAP.parent):shutil.copytree(STAGE/prefix,repo/prefix)
    verify(repo)
if __name__=='__main__':
    ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--prepare',action='store_true');g.add_argument('--verify-root',type=Path);g.add_argument('--install',type=Path)
    a=ap.parse_args()
    if a.prepare:prepare()
    elif a.verify_root:verify(a.verify_root)
    else:install(a.install)
