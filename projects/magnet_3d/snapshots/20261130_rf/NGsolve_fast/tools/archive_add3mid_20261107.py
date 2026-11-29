"""Prepare a curated, hash-checked archive in this workspace; never runs Git or FEM."""
from pathlib import Path
import ast, datetime, hashlib, json, re, shutil, sys

PROJECT = Path(__file__).resolve().parents[1]
RUN_ID = 'opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1'
RUN = PROJECT / 'runs' / RUN_ID
SESSION = 'session_20261107_fixedouter_add3mid_roi36'
STAGE = PROJECT / 'artifacts' / 'git_archive_add3mid_20261107_v1'
SNAP = Path('projects/magnet_3d/snapshots') / SESSION
CAT = Path('catalog') / SESSION
PAYLOAD = SNAP / 'NGsolve_fast/runs' / RUN_ID
utc = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
read = lambda p: json.loads(p.read_text(encoding='utf8'))

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf8')

def code_closure():
    c = RUN/'code'
    roots = ['prepare24.py','check_shared_kinematics.py','pipeline24.py',
             'postprocess24.py','audit_artifacts24.py','finalize24.py','monitor_gpu.py',
             'cache_bddc_build.py','gpu_coarse_build.py','gpu_assembly_build.py',
             'gpu_resident_csr_build.py','pdf_layout24.py']
    roots += [r['name'] for r in read(RUN/'source/bootstrap.json')['unchanged_solver_files']]
    todo, seen = roots[:], set()
    while todo:
        n = todo.pop()
        if n in seen or not (c/n).is_file(): continue
        seen.add(n)
        if (c/n).suffix != '.py': continue
        for x in ast.walk(ast.parse((c/n).read_text(encoding='utf8'))):
            names = []
            if isinstance(x, ast.Import): names = [v.name.split('.')[0]+'.py' for v in x.names]
            elif isinstance(x, ast.ImportFrom) and x.module: names = [x.module.split('.')[0]+'.py']
            elif isinstance(x, ast.Constant) and isinstance(x.value, str):
                names = re.findall(r'\b[A-Za-z_][A-Za-z0-9_]*\.(?:py|cpp)\b', x.value)
                if (c/(x.value+'.py')).is_file(): names.append(x.value+'.py')
            todo.extend(n for n in names if (c/n).is_file())
    return sorted(seen)

def prepare():
    assert not STAGE.exists(), 'Unique archive preparation directory required'
    completion = read(RUN/'completion.json')
    assert completion['completed'] and completion['run_jobs_ended']
    assert not (RUN/'pipeline.lock').exists() and not (RUN/'postprocess.lock').exists()
    selected = set('code/'+n for n in code_closure())
    selected.update(['ACTIVE_WORKFLOW.txt','linux_python.sh','prepared.json',
                     'initial_evaluation.json','best_feasible.json','optimization_summary.json',
                     'pipeline_summary.json','postprocess_status.json','completion.json'])
    selected.update('config/'+n for n in ('experiment.json','case3d.json','initial_angles.json'))
    for d in ('source','validation','logs','inputs_2d'):
        selected.update(p.relative_to(RUN).as_posix() for p in (RUN/d).rglob('*')
                        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
    for d in ('eval_0032','final_cold','final_p5','final_outer'):
        for n in ('case3d.json','geometry_checks.json','result.json','Newton_history.json','total_gradients.json'):
            if (RUN/'results'/d/n).is_file(): selected.add('results/'+d+'/'+n)
    for p in (RUN/'output').rglob('*'):
        if p.is_file() and p.suffix in ('.png','.pdf','.json','.csv','.txt') and 'rendered' not in p.parts:
            selected.add(p.relative_to(RUN).as_posix())
    STAGE.mkdir()
    inventory, copies = [], []
    for p in sorted(RUN.rglob('*')):
        if not p.is_file(): continue
        assert not p.is_symlink() and p.resolve().is_relative_to(RUN.resolve())
        rel = p.relative_to(RUN).as_posix()
        st = p.stat(); digest = sha(p)
        assert (st.st_size, st.st_mtime_ns) == (p.stat().st_size, p.stat().st_mtime_ns), p
        archived = rel in selected
        row = dict(path=rel, bytes=st.st_size, SHA256=digest, archived=archived)
        inventory.append(row)
        if archived:
            dst = STAGE/PAYLOAD/rel
            assert p.stat().st_size <= (10 if p.suffix.lower() in ('.pdf','.png') else 2)*1024**2
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
            assert sha(dst) == digest
            copies.append(dict(source_relative=rel, repository_path=(PAYLOAD/rel).as_posix(),bytes=st.st_size,SHA256=digest))
    assert len(copies) == len(selected)
    for i in range(0, len(inventory), 500):
        dump(STAGE/CAT/f'source_inventory_{i//500:03}.json',
             dict(source_root=str(RUN), files=inventory[i:i+500], scope='All original run files; excluded bytes remain only on Deer'))
    dump(STAGE/CAT/'preparation.json', dict(utc=utc(),run=RUN_ID,source_root=str(RUN),
         source_files=len(inventory),source_bytes=sum(x['bytes'] for x in inventory),
         payload_files=len(copies),payload_bytes=sum(x['bytes'] for x in copies),
         current_code_modules=code_closure(),selected='eval_0032',
         secret_or_Library_management_data_included=False,new_FEM_solves=0,
         excluded='Meshes, fields, NPZ, BREP, .so, pycache, phase markers, duplicate HTML/PDF renderings, inactive inherited code, inactive D05 config templates',
         validation_note='Historical numerical and visual QA preserved; current archive checks are separate.',
         source_bytes_preserved=True))
    dump(STAGE/CAT/'source_copies.json', copies)
    (STAGE/SNAP/'README.md').write_text(README,encoding='utf8')
    shutil.copy2(Path(__file__), STAGE/CAT/'prepare_archive.py')
    print(json.dumps(dict(stage=str(STAGE),payload_files=len(copies),payload_bytes=sum(x['bytes'] for x in copies),
                         source_files=len(inventory),source_bytes=sum(x['bytes'] for x in inventory))))

README = f'''# 奥行70 mm・外側固定・内側上中段3 mm角追加の最適化

今回の採用候補は **eval_0032、30反復上限で終了、最適化収束は未認定** です。
保存された最終場は独立cold・p5・外境界拡大・ROI積分検証に合格しています。
凍結アーカイブ内で計算を実行しないでください。既存結果を上書きしません。

- [図入りPDF報告書（13ページ）](NGsolve_fast/runs/{RUN_ID}/output/pdf/fixed_outer_add3_middle_top_ROI36_report.pdf)
- [最終数値と検証](NGsolve_fast/runs/{RUN_ID}/output/FINAL_SUMMARY.json)
- [3D配置](NGsolve_fast/runs/{RUN_ID}/output/geometry_3d.png) ／ [磁化断面](NGsolve_fast/runs/{RUN_ID}/output/magnetization_sections.png)
- [全体磁場・磁束線](NGsolve_fast/runs/{RUN_ID}/output/full_field_flux.png) ／ [ROI均一度](NGsolve_fast/runs/{RUN_ID}/output/ROI_uniformity_sections.png)
- [中心Z軸の磁場と局所勾配](NGsolve_fast/runs/{RUN_ID}/output/center_axis_field_gradient.png) ／ [軸CSV](NGsolve_fast/runs/{RUN_ID}/output/center_axis.csv)
- [最終角度](NGsolve_fast/runs/{RUN_ID}/output/angles.csv) ／ [全磁石の磁化](NGsolve_fast/runs/{RUN_ID}/output/magnetization.csv)
- [GPU使用状況](NGsolve_fast/runs/{RUN_ID}/output/GPU_usage.png) ／ [ヨーク端部](NGsolve_fast/runs/{RUN_ID}/output/yoke_arc_detail.png)

## 条件と結果

外側N35H磁石30×20×70 mmの左右2個は前回採用角13°で形状・位置・磁化を固定。
内側N40は5×5×12 mmを60個、3×3×12 mmを上段と中段に計20個、全82個です。
奥行5分割は12 mm×5、間隙2.5 mm×4で全長70 mm。
上段ほど外側へ13°傾斜相当で位置を固定し、全内側の初期磁化は左向き、強度1固定。
左右と前後の対称縮約で24角度（形状と磁化を同時回転）、各角度[-π,π]です。
中段3 mm角の中心はx=±3.8 mm。±4 mmでは全角度包絡の間隙が0.397744 mmになるため、
新設中段磁石のみ0.2 mm内側へ置いて0.597744 mmを確保しました。上段はx=±4 mm。
中央ヨーク厚10 mm、R30 mm端部、スリットなし。中央上面をz=0とします。

ROIは中心(0,0,36) mm、全径15×15×3 mmの楕円体体積。
目的Jは傾斜除去後の|B|分散/平均² + 4.562227340614752e-5×||g||²/(1 T/m)²。
1 T/mはsoft目標。平均28 mT以上、非接触間隙0.5 mm以上、鋼残厚3 mm以上を維持。
材料はμr=1.05、N40 Br=1.279843943536132 T、N35H Br=1.21 T、
非線形鋼はma2015のH(B)とvacuum_c1尾部。鋼材のロット実測・不可逆減磁・製造公差は未認証です。

|同一ROI・p4|初期|採用最終|
|---|---:|---:|
|平均磁場 mT|136.020708|74.808919|
|傾斜込みraw RMS ppm|25430.578|7084.508|
|傾斜除去後RMS ppm|19624.129|4221.089|
|体積一次fit傾斜norm T/m|3.279625|0.634507|
|J|8.7581683104e-4|3.6185072475e-5|

最小非接触間隙0.570163 mm（余裕0.070163 mm）、鋼残厚3.251468 mm（余裕0.251468 mm）。
独立p5ではraw RMS 7084.385 ppm、detrended RMS 4221.289 ppm、平均74.810009 mT。
軸上局所d|B|/dzとROI体積fitの3D傾斜は異なる量です。近傍2–30 mmのピークは次数・メッシュ依存に注意してください。

最適化UTC wall timeは3756.570365秒（1時間2分37秒）、準備から検証・図QA・ローカル納品まで4732.508374秒（1時間18分53秒）。
2026-11-06 UTCに実行、run名の20261107はJSTの日付です。内部Linuxタイマー3609.596218秒とは時計定義が異なり、比較にはUTC時刻差を使用します。
RTX5090、FP64 GPU組立・CG/cuDSS再利用、CPU4・BLAS1・単一ワーカー。
CPU並列化の比較記録は継承検証であり、今回新たな高速化測定をしたものではありません。

## 再現と原本保全

実行条件の正本はconfig/experiment.json、config/case3d.json、config/initial_angles.json。
モデルはcode/model24.py、運動写像はcode/motion24.py、入口はACTIVE_WORKFLOW.txtを参照。
旧名optimize_outer6.pyを使用していますが、このrunでは外側角度は固定で内側24変数です。
source/は固定外側形状と比較元・継承CPU試験の出典であり、過去runの指標を今回の結果と混同しないでください。
未使用の継承ヘルパーと古いD05用case/geometry_templateは収録せず、実際に必要なimport・起動スクリプト・GPUビルドソースを収録しました。

1. C:/dev/NGsolve_fast/tools/manage.pyのdry-runで一意な新runを用意し、code/config/source/inputs_2dをそこへコピーします。
2. 既存のNGSolve対応Python3.11/WSL・CUDA/cuDSS環境を使用します。linux_python.shのNGSOLVE_FAST_ENV、GPUビルドのNGSOLVE_FAST_DEPSは利用環境に明示設定してください。システムやドライバの自動変更はしません。
3. code/cache_bddc_build.py、gpu_coarse_build.py、gpu_assembly_build.py、gpu_resident_csr_build.pyで必要な4共有ライブラリを新runに構築します。BDDCの安定化ソースと相対1e-12対称性ガードを維持します。
4. prepare24.py、check_shared_kinematics.pyの軽量検証後、明示的に許可された新計算でのみpipeline24.pyを実行します。既存ログ・lock・完了状態はコピーせず新規に作成し、継承CPU比較の由来を明記してください。
5. postprocess24.pyは保存済み収束場から作図します。再描画にはGit外のNPZ/メッシュ/保存場が必要です。PDF生成ソースはreport24.py、report_pdf24.py、pdf_layout24.py。

Git保存時の新規チェックは構文、24変数の形状/磁化写像、設定・結果整合、全原本とコピーのSHA256、秘密情報・サイズ・リンク検査です。磁場求解や最適化は再実行していません。
既存の数値検証と13ページ・7画像の目視QA記録は原本のまま保存しています。

原本はDeerの C:/dev/NGsolve_fast/runs/{RUN_ID} に保管。
repository catalog/{SESSION}/source_inventory_*.jsonに全原本の相対パス・容量・SHA256、payload_files.jsonにGit収録ファイルを記録。
メッシュ、保存場、NPZ、BREP、.so、キャッシュ、6004個の計時マーカー、重複HTML/PDFレンダリングはGitに収録しません。
既存manifestの除外ファイル参照・絶対パスは当時の由来を示し、Git内で存在するという意味ではありません。
Gitは完全な生データバックアップではなく、今回別媒体への複製は行っていません。
秘密鍵、認証情報、Library転送管理は収録していません。既存非公開リポジトリ以外への公開・共有は行いません。
'''

if __name__ == '__main__':
    prepare()
