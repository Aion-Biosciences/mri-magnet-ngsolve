"""Compile observed preflight findings; never fabricate EC2 performance results."""
import ast,csv,difflib,hashlib,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def load(p):return json.loads((ROOT/p).read_text(encoding='utf-8-sig'))
def dump(p,x):(ROOT/p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
raw=(ROOT/'ec2_preflight.txt').read_text()
lines=raw.splitlines();timestamp=lines[lines.index('=== UTC ===')+1]
memline=next(l for l in lines if l.startswith('Mem:')).split()
diskline=[l for l in lines if l.startswith('/dev/nvme0n1p1')][-1].split()
packages=[json.loads(l) for l in lines if l.startswith('{')]
env={
    'observed_utc':timestamp,'OS':'Amazon Linux 2','glibc':'2.26','CPU':'Intel Xeon Platinum 8259CL @ 2.50 GHz',
    'logical_CPUs':96,'physical_cores':48,'sockets':2,'cores_per_socket':24,'SMT_threads_per_core':2,'NUMA_nodes':2,
    'NUMA_CPUs':{'0':'0-23,48-71','1':'24-47,72-95'},
    'RAM_bytes':int(memline[1]),'available_RAM_bytes':int(memline[-1]),'swap_bytes':0,
    'persistent_root_capacity_bytes':int(diskline[1]),'persistent_free_bytes':int(diskline[3]),
    'persistent_disks':1,'other_large_mounts_are_tmpfs':True,
    'dependencies':packages,'observed_compute_jobs':'No heavy ec2-user compute jobs observed in snapshot; no new jobs started',
    'source':'ec2_preflight.txt'}
dump('environment.json',env)
dump('compatibility.json',{'package':'ngsolve','version':'6.2.2608','official_source':'https://pypi.org/project/ngsolve/6.2.2608/',
    'checked_date':'2026-10-25','requires_python':'>=3.10','linux_x86_64_wheel_platform':'manylinux_2_28_x86_64',
    'local_EC2_python':'3.8.8','local_EC2_glibc':'2.26','direct_wheel_compatible':False,
    'installation_attempted':False,'same_version_source_build_or_other_official_distribution_feasibility':'not yet established; persistent storage must be resolved first'})
status={'status':'blocked_before_first_EC2_solve','observed_utc':timestamp,'SSH':'success','host_key_verification':'strict_success',
    'blocks':[
      {'action':'Create durable experiment directory, isolated Python environment and checkpoints','target':'EC2 /home/ec2-user on /dev/nvme0n1p1',
       'reason':'Only 7868416 bytes free on the sole 8 GiB persistent disk','state':'pending_environment_resolution','denied':False,'uncertain':False},
      {'action':'Install same-version NGSolve 6.2.2608 from official Linux wheel','target':'Existing AL2 glibc 2.26 / Python 3.8.8',
       'reason':'Official wheel needs glibc >=2.28 and Python >=3.10','state':'not_attempted_incompatible','denied':False,'uncertain':False},
      {'action':'Run short 3D height optimization','target':'3D stationary-point constraint definition',
       'reason':'Need gz-only plus transverse checks versus full three-component equality choice and validated discretization/FD quality; height upper bound remains 90 mm',
       'state':'pending_definition_and_baseline','denied':False,'uncertain':False}],
    'EC2_experiment_directories_created':0,'EC2_packages_installed':0,'EC2_PDE_solves_started':0,'EC2_running_experiment_jobs':[],
    'EC2_job_PID':None,'first_EC2_baseline_start_ETA':None,'EC2_speedup_measured':False,
    'completed':['Read-only host inventory','24 immutable source copies and SHA256 checks','Exact p4 mesh baseline contract','252 feasible FD candidates with mapping/stencil tests','Portable instrumentation draft; local import/help and lightweight tests only'],
    'remaining':['Persistent storage decision','Same-version AL2 environment feasibility','Linux portability and instrumentation validation','Cold reproducibility','Thread scaling','FD quality and throughput','3D constraint decision','Short optimizer comparison'],
    'security':'No credentials copied or printed; no host-key bypass; no EC2 configuration, OS, system Python, network or credential changes; no commit/push'}
dump('status.json',status)
with (ROOT/'scaling_results.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(['stage','processes','threads_per_process','seconds','speedup','state'])
    for t in [1,2,4,8]:w.writerow(['single_cold',1,t,'','','not_started'])
    for p,t in [(1,1),(2,1),(4,1),(12,4),(24,2),(32,1)]:w.writerow(['FD',p,t,'','','not_started'])
original=(ROOT/'case/code/forward3d.py').read_text();portable=(ROOT/'case/code/forward3d_portable.py').read_text()
ast.parse(portable)
(ROOT/'portable_runner.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),portable.splitlines(True),fromfile='original/forward3d.py',tofile='draft/forward3d_portable.py')),encoding='utf8')
ref=load('reference/p4/result.json');t=ref['timing_s'];wall=ref['Python_entry_total_s']
values=[t['linear_CG'],t['tangent_and_BDDC_refresh'],t['tangent_only_reusing_BDDC'],sum(t[n] for n in ['initial_source_residual','nonlinear_residual','line_search_residual'])]
values.append(wall-sum(values))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig,ax=plt.subplots(figsize=(10,4.8),layout='constrained')
labels=['Linear CG','Tangent + BDDC (combined)','Tangent / reuse BDDC','Residuals + line search','All other time']
ax.barh(labels[::-1],values[::-1],color=['#74879a','#74879a','#20608b','#b47728','#20608b'])
for y,v in enumerate(values[::-1]):ax.text(v+5,y,f'{v:.1f} s',va='center')
ax.set_xlim(0,max(values)*1.17);ax.set_xlabel('Wall time (seconds)');ax.spines[['top','right']].set_visible(False)
ax.set_title('Original Deer baseline — NOT an EC2 measurement\np4 / 1,113,497 DOF / one thread / loaded reference mesh + cold PDE',loc='left',fontsize=12)
fig.savefig(ROOT/'reference_phase_times.png',dpi=170);plt.close(fig)

report=f'''EC2 NGSolve並列性能実験 初期調査報告
観測日時: {timestamp}

結果
SSH接続と厳格なホスト照合は成功した。実機仕様を確認したが、EC2上の求解は開始していない。
永続ディスク空き7.50 MiBと、同一版NGSolve wheelのAL2非互換性により基準計算の前で保留した。
高速化率、EC2での所要時間、有限差分勾配の品質、短い最適化の結果はまだない。
現在この実験のリモート実行ジョブ・PIDはない。承認拒否・不明な実行結果もない。

実機と既存環境
CPU: Xeon Platinum 8259CL、2 socket ×24 physical cores ×2 SMT=96 logical CPUs。
NUMA: 2。node0=0-23,48-71、node1=24-47,72-95。96物理コアではない。
RAM: {env['RAM_bytes']/2**30:.2f} GiB、観測時available={env['available_RAM_bytes']/2**30:.2f} GiB、swapなし。
OS: Amazon Linux 2、kernel4.14.146-119.123.amzn2.x86_64、glibc2.26。
Python: 既存Anaconda Python3.8.8。NGSolve・Netgenはfind_specでも未検出。
NumPy1.20.1、SciPy1.7.0、psutil5.8.0、threadpoolctl2.1.0、MKL2021.2-Product。
読み取りプローブのBLAS/OpenMPは1スレッド。これは既存シェルの永続設定変更ではない。
調査時loadはほぼ0、ec2-userの重い計算プロセスは見当たらなかった。2つの既存SSH/bash接続は残っている。
唯一の永続ディスクは8GiB、root XFS使用率100%、最終空き7,868,416 bytes。
大容量の/dev/shmや/runはtmpfsであり、永続保存先として数えていない。

障害と再開判断
1. 対象: EC2 /home/ec2-user（/dev/nvme0n1p1）。専用環境・入力・checkpointを安全に保存する空きがない。
   状態: 環境解消待ち。無断削除やディスク構成変更はしていない。
   選択が必要: ユーザーが不要と確認したファイルの整理、または別途許可した永続ストレージ対応。
   この調査では削除対象を決定していない。
2. 対象: 現行AL2へのNGSolve6.2.2608導入。
   公式PyPIの同版はPython>=3.10、Linux x86_64 wheelはmanylinux_2_28。
   現行Python3.8.8/glibc2.26への通常wheel導入は互換でない。インストールを試行していない。
   同じ版をAL2の専用prefixへソースビルド、または別の公式配布で用意できるかは未確認。
   OS/glibc/システムPythonの変更や、版の無断引き下げは行わない。
   公式根拠: https://pypi.org/project/ngsolve/6.2.2608/
3. 対象: 3D短期最適化の制約。gz=0＋gx/gy検証か、3等式かを親へ返す。
   後者は対称性でほぼ従属する制約とメッシュノイズのランク評価が必要。
   この定義待ちは再現計算・単発スケーリング・診断差分バッチを妨げない。

原本と基準
入力はA80_3D_depth80_fixed42_upper90_20261025_134020。
24ファイルを明示的に選択し、コピー前後と終了時のSHA256一致を確認。原本を変更していない。
case/config/case3d.jsonと材料則は完全コピー。42内側磁石＋2主磁石、80mm奥行き、12mmヨーク・くさび、15度傾斜を保持。
ma2015 H(B)のPCHIPとvacuum_c1外挿、虚構強度係数を維持。古い約49.8万DOF実装は使っていない。
p4基準: 1,113,497 DOF、104,070要素、L=480mm、scale1.6、1 thread。
元計算: center={ref['center_Bnorm_mT']:.12f}mT、ROI mean={ref['ROI90']['mean_mT']:.12f}mT、CV={ref['ROI90']['CV_ppm']:.8f}ppm。
元wall={wall:.6f}秒、peak private={ref['memory']['peak_private_bytes']/2**30:.3f}GiB。
重要: このp4計時は同じメッシュをロードしてPDE初期値を0にしたcold求解。
新規メッシュ生成のcold時間とは区別する。reference_phase_times.pngもDeer既存値のみ。

独立して完了した準備
- exact reference mesh、入力・材料則、2D目的/変数の根拠をDeerの新規フォルダに保存。
- baseline_contract.jsonに同一版・同一メッシュ・同一問題と暫定の再現診断閾値を定義。
- 元の入力テストで44磁石、鋼体積、Br、40000点面積重み付き10×2mm楕円ROIを検証。
- 21対の実内部変数qx[21],qz[21]を確認。元2Dの43番目はz_mm/10。
- 保存済みCartesian成分からのBr復元誤差は最大1.021e-15T未満。
- h=1e-3,3e-4,1e-4の3候補幅、各84求解分、計252候補を生成。
  現在の初期点は全て中央差分可能。境界では投影せず内向き2次片側式を使う実装を検証。
  全候補が強度disk qx^2+qz^2<=9を満たし、意図した1対のみが変わることを検証。
  これは差分公式と入力検証であり、PDE勾配精度検証ではない。
- Linux優先度/RSS監視/壁時計/ディスク/メモリguard、thread指定、別runログを持つドラフトを作成。
  物理式・field・ROIの関数AST同一、構文・import/help確認済み。Linux実行は未検証。

計測と実装の残り
まずcold1threadを2回再現。次に1/2/4/8thread、BLAS=1。
同一メッシュを使い、geometry/mesh生成、mesh load、FES/forms、residual、接線、線形CG、ROI、I/Oを区別する。
現行自動BDDC登録は接線組立中に更新されるため、tangent_and_BDDC_refreshは合同時間。
独立タイマーで分離を確かめるまでは組立・前処理別の数値を捏造しない。
公式仕様: https://docu.ngsolve.org/latest/how_to/howto_preconditioners.html
warm開始は各候補に同一の収束済みbase状態を用い、coldとの差分・反復数・実残差を照合する。
非線形接線は各反復・各候補で再組立する。無条件使い回しはしない。
高さだけの変更は同じ解をサンプルし直す。高さ差分で新しいPDE解を作らない。
raw点勾配の半幅0.025/0.05/0.1/0.2mmと設計差分hを別管理し、離散化ノイズと区別する。
P=1/2/4から実測。12×4、24×2、32×1は候補であり未承認済みの実測設定ではない。
P×(実測ピーク×1.3)+64GiB<利用可能RAMを初期の保守的目安とする。
Deerの8.12GiBを単純代入すると32並列は約338GiB＋reserve64GiBで余裕が足りない。
よって96vCPUを埋めるためだけに32プロセスを開始しない。
外部timeout・プロセスグループ終了・切断耐性の起動/再開・全体メモリ監視は未接続。

最適化の科学的条件
元2Dの目的は非ゼロで滑らかな高い停留枝の高さ最大化。ROIのCV最小化ではない。
元2Dではrecovered gz=0、gxを監視、native FEMのgx/gzも検証。強度0..3、高さ10..90mm。
初期となる採用3D解はz90mmでgz約40.867microT/mmであり制約可行点ではない。
診断根95.80819mmは高さ上限90mmの外。上限拡張や初期点変更を自動で行わない。
同じz90での短いfeasibility段階から比較し、3Dの全勾配と点半幅/mesh依存を確認する必要がある。
高い枝の負の軸方向曲率、低磁場cusp除外、原本の材料・境界・離散化の留保を保つ。
最初から長時間の本番最適化を動かさない。

時間の見込み
保存先と互換環境が未解決なので、初回基準の開始予定は出せない。
Deerの約25分/評価は参考値でありEC2予測ではない。
84本の差分ならDeerの同じcold時間を単純に掛けると35時間/幅となるため、最初は小さな代表バッチで校正する。
EC2初回の実測t1とメモリを得た後、反復・線形求解・各phaseを見て全体時間を再見積りする。

安全・状態
既存秘密鍵はOpenSSH認証のみに使用。中身の表示・コピー・アップロードなし。
known_hostsを厳格照合、鍵追加なし。認証・セキュリティ・ネットワーク設定変更なし。
EC2起動/停止/型変更、OS更新、システムPython変更、料金契約、commit/pushなし。
EC2へのプロジェクト転送・実験フォルダ作成・依存導入・求解開始はまだ行っていない。
SSHインベントリはexit0。全リモート操作は読み取り調査、実験の動作中ジョブは0。
本フォルダのコードは再開準備であり、基準再現や並列実験が完了したことを示さない。
'''
(ROOT/'REPORT_JA.txt').write_text(report,encoding='utf8')
entries=[]
for p in sorted(ROOT.rglob('*')):
    if p.is_file() and p.name not in ['deliverable_manifest.json','ec2_parallel_preparation.zip']:
        entries.append({'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
dump('deliverable_manifest.json',entries)
archive=ROOT/'ec2_parallel_preparation.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for e in entries:z.write(ROOT/e['path'],e['path'])
    z.write(ROOT/'deliverable_manifest.json','deliverable_manifest.json')
print(json.dumps({'status':status['status'],'artifact_files':len(entries),'archive_bytes':archive.stat().st_size,'report':str(ROOT/'REPORT_JA.txt')}))

if __name__=='__main__':pass
