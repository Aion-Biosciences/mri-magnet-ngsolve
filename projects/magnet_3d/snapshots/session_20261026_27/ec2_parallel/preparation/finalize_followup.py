"""Summarize the authorized read-only disk and environment follow-up."""
import ast,csv,difflib,hashlib,json,re,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def write_json(p,d):(ROOT/p).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def read_json(p):return json.loads((ROOT/p).read_text())
raw=(ROOT/'ec2_disk_usage.txt').read_text();detail=(ROOT/'ec2_disk_detail.txt').read_text()
sections={};section=None
for line in raw.splitlines():
    if line.startswith('==='):section=line.strip('= ');sections[section]={}
    m=re.match(r'^(\d+)\s+(/.*)$',line)
    if m and section:sections[section][m[2]]=int(m[1])
metadata=[json.loads(l) for l in detail.splitlines() if l.startswith('{')]
hardlinks,deleted=metadata
root=sections['Root one-filesystem allocated usage'];home=sections['Home allocated usage'];cache=sections['Logs and caches allocated usage']
disk={'observed_utc':'2026-10-25T17:46:59Z','root_device_bytes':8589934592,'root_partition_bytes':8587820544,
      'root_filesystem_bytes':8577331200,'df_used_bytes':8569507840,'free_bytes':7823360,'du_root_bytes':root['/'],
      'df_minus_du_bytes':8569507840-root['/'],'already_expanded_device_waiting_for_growpart':False,
      'root_directories':root,'ec2_home_directories':home,
      'cache_and_logs':{p:cache[p] for p in ['/var/log','/var/log/journal','/var/cache','/var/cache/yum','/home/ec2-user/.cache','/home/ec2-user/.cache/pip','/home/ec2-user/anaconda3/pkgs/cache']},
      'conda_hardlink_accounting':hardlinks,'deleted_open':deleted,'deleted_open_interpretation':'Only one 4 KiB shell temporary file, apparently from the inventory command; not a capacity driver',
      'operations':'Low-priority du/stat and metadata-only /proc scan; no deletion, cleanup, moves, compression, truncation or service stops on EC2'}
write_json('disk_usage.json',disk)
rows=[('Anaconda base + package store',home['/home/ec2-user/anaconda3']),
      ('Anaconda 2021 installer',570855424),('Scilab 5.5.1',home['/home/ec2-user/scilab-5.5.1']),
      ('Other home data',root['/home']-home['/home/ec2-user/anaconda3']-570855424-home['/home/ec2-user/scilab-5.5.1']),
      ('OS /usr',root['/usr']),('System logs',cache['/var/log']),('System caches',cache['/var/cache']),
      ('Other /var',root['/var']-cache['/var/log']-cache['/var/cache']),
      ('Other root directories',root['/']-root['/home']-root['/usr']-root['/var']),
      ('df minus du',disk['df_minus_du_bytes'])]
# The installer allocated size is a 4096-byte rounding estimate; logical size is directly observed.
with (ROOT/'disk_usage.csv').open('w',encoding='utf8',newline='') as f:
    w=csv.writer(f);w.writerow(['category','bytes','GiB','note'])
    for label,value in rows:w.writerow([label,value,value/2**30,'Installer allocation rounded from observed logical size; see raw log' if 'installer' in label else ''])
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig,ax=plt.subplots(figsize=(9,5.4),layout='constrained')
ordered=sorted(rows,key=lambda x:x[1]);ax.barh([r[0] for r in ordered],[r[1]/2**30 for r in ordered],color='#21668b')
for y,(_,value) in enumerate(ordered):ax.text(value/2**30+.025,y,f'{value/2**30:.2f}',va='center',fontsize=9)
ax.set_xlim(0,4.1);ax.set_xlabel('GiB (allocated usage; no double counting of conda hardlinks)')
ax.set_title('Existing EC2 root disk usage — 8 GiB device\nRead-only inventory / 2026-10-25',loc='left',fontsize=12)
ax.spines[['top','right']].set_visible(False);fig.savefig(ROOT/'disk_usage.png',dpi=160);plt.close(fig)

followup='''追加調査: ディスク容量内訳とOS据置の実行案
2026-10-25 17:46:59 UTC

現在の判断
容量の主因は既存Anacondaと過去のソフトウェア・インストール資材。
NGSolve実験のデータではない。今回の実験はリモートへ未転送、求解ジョブ0。
最新空きは7,823,360 bytes（7.46MiB）、削除・移動・圧縮・掃除・ログ切り詰めは実施していない。

ルートディスクの構造
lsblk: /dev/nvme0n1=8,589,934,592 bytes（8GiB）
partition nvme0n1p1=8,587,820,544 bytes、XFS容量8,577,331,200 bytes。
OSから見える装置自体が8GiBであり、「装置は拡張済みでpartition/XFSだけ未拡張」ではない。
AWS側の保留中変更の有無まではAPIで調べていない。現時点でgrowpartだけ実行する根拠はない。
他の永続ディスク・追加mountなし。/dev/shm、/runなどの大容量領域はtmpfs。

使用量（du -xの割当量、MiB/GiBは2進単位）
場所                                      サイズ           分類
/home                                     5.192 GiB        ユーザーデータ・既存ソフトウェア
  /home/ec2-user                          5.033 GiB
    anaconda3                            3.656 GiB        現用Python環境＋パッケージストア
    Anaconda3-2021.05-Linux-x86_64.sh       544.4 MiB        保存済みインストーラ、更新2021-05-14
    scilab-5.5.1                           539.8 MiB        既存Scilab本体、ユーザー確認が必要
    .cache                                 124.1 MiB        うちpip114.3MiB
    LIM_FreeEF2 / LIM_FreeEF3              66.8 /80.8 MiB   既存研究データ/コード
  /home/java                              162.1 MiB        別ユーザーのデータ
/usr                                      1.640 GiB        OSと共有ソフトウェア
/var                                      0.906 GiB
  /var/log                                457.4 MiB        うちjournal424.1MiB、保存方針の確認が必要
  /var/cache                              412.0 MiB        うちyum410.2MiB
  /var/lib                                 57.9 MiB        システム状態
/tmp                                      ほぼ0            主因ではない

Anacondaの重複を区別
pkgsディレクトリのduは3.339GiBだが、これ全体が独立した削除可能キャッシュではない。
inode単位の検査でpkgsと実行環境の共有実体は2,692,964,352bytes（2.508GiB）。
pkgs内だけに名前がある実体は886,784,000bytes（845.7MiB）。
このうち347個の保存パッケージアーカイブが556,691,456bytes（530.9MiB）。
インデックスcacheは97.8MiB。pkgsだけの実体にもsymlink先等の可能性があり、全削除を勧めない。
大きな例: MKL .conda=144.3MiB、Qt .conda=68.5MiB、Python .conda=50.0MiB（2021-05-13）。
同じMKL共有ライブラリがpkgsとlibに見えるが、二重の物理容量として加算しない。

整理の検討候補（実行してよいという判定ではない）
旧Anacondaインストーラ約544MiB、保存パッケージアーカイブ約531MiB、
conda index約98MiB、pip cache約114MiB、yum cache約410MiB。
合計は概算1.66GiB。ただし必要性・再取得可否・ハードリンク/参照を確認してから対象を承認する。
journal約424MiBはログ保存方針が必要。Anaconda実行環境、Scilab、研究フォルダ、別ユーザーのデータは別扱い。
これらの候補を整理できても、同版ソースビルドやコンテナの必要容量が足りるとはまだ言えない。

dfとduの差
df used=8,569,507,840bytes、du /=8,429,608,960bytes、差約133.4MiB（約1.6%）。
XFS管理領域等を含みうる差で、大規模な不明容量ではない。
削除済みopenファイルは1個4KiBのshell一時ファイルだけ。調査処理由来とみられる。
大きなdeleted-openファイルによる占有は確認されなかった。権限エラー0。

現行OSのまま実行する案の比較
案1 新しいコンテナユーザーランド＋公式NGSolve6.2.2608 wheel
  同版wheelを固定できるため、比較条件を揃えやすい候補。ホストglibcを置換しない。
  ただしDocker/Podman/Apptainer/Singularity/containerdはPATH・RPM・既知socket/serviceで未検出。
  kernel4.14.146、cgroup v1のmemory/cpu/cpuset/pids等がmount済み。
  namespace、user namespace、seccompは有効、overlayfsはmodule設定、user namespace上限1530596。
  一般的な基盤はあるが、選ぶruntimeの版・動作互換性は未検証。導入して動くと断言しない。
  公式6.2.2608専用container imageは未確認。公式Pythonベース＋公式wheelを固定する構成を候補とする。
  実行承認が必要: runtime導入と必要な永続ストレージ対応。今回は導入・pull・build・daemon起動なし。
  外部公開portsを作らず、計算時networkなし・必要ディレクトリだけbindする設計が候補。

案2 隔離conda環境だけ作り、現行AL2に公式wheelを入れる
  Pythonは隔離できるが、普通のconda env作成だけでホストglibc2.26の制約は消えない。
  現行wheelはglibc2.28以上のため、この単独案は解決にならない。
  既存conda4.10.1、envs空。base環境にはSciPyのcondaメタデータ1.6.2とPython配布情報1.7.0の不一致がある。
  baseへの追加入れは避ける。公式ngsolve conda channelの表示最新版は6.2.2201で、6.2.2608の代替にしない。

案3 専用prefixのtoolchain＋公式v6.2.2608ソースをAL2上でbuild
  ホストOS/glibcを変更せず同じソース版を保てる可能性がある。runtime追加は不要。
  公式タグは存在し、実ソースCMakeListsはCMake>=3.18、C++20を要求。
  既存gcc/g++7.3.1、make3.82、git2.17.2、cmake/cmake3/ninja未検出なので、そのままは不可。
  対応compiler、CMake、Python3.11、必要なNetgen/OCC/BLAS等を隔離して準備する必要がある。
  GUIなし・MPIなし、OCCあり（geometry3d.pyのimport依存）、tagとsubmodule固定が前提。
  build依存の量と時間は未計測。比較時はcompiler/BLAS/Netgenも記録し、再現性を先に確認する。
  今回はダウンロード・依存解決・コンパイル・導入を一切開始していない。

推奨する次の順序
まず削除対象をユーザーが指定して整理するか、容量変更を別途承認して永続領域を確保する。
容量が解決後、runtime導入を認めるなら案1の互換性検証、認めないなら案3のtoolchain検証へ進む。
OS/glibcの更新やNGSolveの無断downgradeを行わない。環境解決前に3D制約の質問を重ねない。

実施済み/保留
実施済み: SSH strict成功、サイズ調査、hardlink調査、deleted-open調査、runtime/kernel調査、
         ローカル原本コピー/hash、差分候補252件の検証、Linux対応ドラフト、日本語報告・CSV/JSON/図。
保留: 保存領域の確保、同版実行環境、Linux実行検証、EC2の全計測、短い最適化。
未承認: 削除/掃除、ストレージ変更、コンテナruntime導入。実行しなかった。
現在の実験ジョブ0、起動PIDなし。SSH調査はすべて終了コード0。拒否・不明な副作用結果なし。

一次資料
NGSolve公式wheel: https://pypi.org/project/ngsolve/6.2.2608/
公式タグのbuild要件: https://raw.githubusercontent.com/NGSolve/ngsolve/v6.2.2608/CMakeLists.txt
公式build手順: https://docu.ngsolve.org/latest/install/installlinux.html
公式build options: https://docu.ngsolve.org/latest/install/cmakeoptions.html
公式conda channelの現状: https://anaconda.org/ngsolve/ngsolve
Dockerの一般要件（個別版の動作保証ではない）: https://docs.docker.com/engine/install/binaries/
'''
(ROOT/'FOLLOWUP_JA.txt').write_text(followup,encoding='utf8')
status=read_json('status.json');status.update(latest_observed_utc=disk['observed_utc'],latest_free_bytes=disk['free_bytes'],
    disk_usage_report='FOLLOWUP_JA.txt',disk_device_already_expanded=False,container_runtime_found=False,
    pending_authorization=['Explicit cleanup targets or storage changes','Container runtime installation if container path is selected'],
    no_further_3d_constraint_question_until_environment_resolved=True)
write_json('status.json',status)
env=read_json('environment.json');env['followup']={'kernel':'4.14.146-119.123.amzn2.x86_64','cgroup_mode':'v1',
    'container_runtimes_found':[],'gcc':'7.3.1','CMake_found':False,'conda':'4.10.1','existing_conda_envs':[],
    'source_build_required_CMake':'>=3.18','source_build_CXX_standard':20,'runtime_and_source_build_validated':False}
write_json('environment.json',env)
v=read_json('portable_runner_validation.json');v['local_import_and_help_passed']=True;v['source_fixed_design_test_passed']=True
before={n.name:ast.dump(n,include_attributes=False) for n in ast.parse((ROOT/'case/code/forward3d.py').read_text()).body if isinstance(n,ast.FunctionDef)}
after={n.name:ast.dump(n,include_attributes=False) for n in ast.parse((ROOT/'case/code/forward3d_portable.py').read_text()).body if isinstance(n,ast.FunctionDef)}
for name in ['field','form','rings','evaluate','metrics']:assert before[name]==after[name]
write_json('portable_runner_validation.json',v)
entries=[]
for p in sorted(ROOT.rglob('*')):
    if p.is_file() and p.name not in ['deliverable_manifest.json','ec2_parallel_preparation.zip']:
        entries.append({'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
write_json('deliverable_manifest.json',entries)
archive=ROOT/'ec2_parallel_preparation.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for e in entries:z.write(ROOT/e['path'],e['path'])
    z.write(ROOT/'deliverable_manifest.json','deliverable_manifest.json')
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
for e in read_json('source_manifest.json'):
    assert hashlib.sha256(Path(e['source']).read_bytes()).hexdigest()==e['sha256']==hashlib.sha256((ROOT/e['copy']).read_bytes()).hexdigest()
print(json.dumps({'report':'FOLLOWUP_JA.txt','disk_used_GiB':disk['df_used_bytes']/2**30,'source_hashes_unchanged':True,'archive_bytes':archive.stat().st_size,'running_experiment_jobs':0}))
