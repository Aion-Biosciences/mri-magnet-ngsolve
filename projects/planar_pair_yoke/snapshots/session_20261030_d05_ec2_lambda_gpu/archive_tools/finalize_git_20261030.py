from pathlib import Path
import hashlib,json,datetime,shutil
W=Path(__file__).resolve().parent;S=W/'git_archive_20261030'
def put(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(v if isinstance(v,str) else json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
put(S/'README.md','''# 2026-10-30 作業：D05 CPUベンチマークとLambda GPU移行・最適化

前回公開 d6616658f08e2b5f8a1b5e4bd78469a39ea90d52 以後の本セッションを保存した凍結スナップショットです。JST 10月31日未明の保存処理を含みます。計算原本・以前のスナップショットを変更していません。この保存処理では計算再実行、クラウド電源操作、環境導入を行っていません。

## 3保存単位

|保存単位|内容と扱い|
|---|---|
|benchmark_D05_newEC2_20261030|m8a.24xlargeでD05の初期場＋先頭3反復。旧m5の保存ログと比較。10角度片側有限差分、6プロセス×16スレッド、BLAS1。3反復455.887秒対1138.627秒、約2.50倍。BENCHMARK_LIMITによる打切りで収束解ではない。|
|lambda_gpu_migration_20261030|移行時点のGPUソースの凍結コピー、Linux対応差分、依存と環境、同一メッシュでCPU/GPUの場・随伴勾配照合、A100で先頭3反復。原プロジェクトのGPU開発全体の履歴ではない。|
|lambda_gpu_full40_20261030|既存3反復からwarm restartして追加28反復、合計31反復でSLSQP正常終了。独立cold/p5/外境界検証、最終図、軸と高さ走査、履歴、後処理修正と検証を保存。|

各コピー元・サイズ・SHA256は SOURCE_MANIFEST.json、保存単位別の数は CASE_INDEX.json を参照してください。実行当時の階層とログを保持しているため、評価ごとのコードコピーも含みます。元の C:/dev/NGsolve_fast の現在の別作業内容は取り込まず、今回実行に用いた移行時点のsnapshotと回収したコードだけを保存しています。同フォルダへの書込みはありません。

## 共通物理条件と実装の違い

主磁石20×20 mm、内側18個、奥行60 mm、ヨーク中央厚12 mm。中央奥行面y=0の面積楕円ROI15×3 mm、z35 mm（中央ヨーク上面z0）。体積ROIではありません。平均|B|≥28 mT、λ=.4、全磁化強度1、内側9対称角＋外側対称角。外角7～asin(.45)、外端残厚≥3 mm、意図した接触以外の実ポリゴン間隙≥.5 mm。

目的 J=(一次平面除去残差分散＋.4×一次傾斜分散)/ROI平均²。両RMSは定数平均を除き、傾斜除去の有無だけが異なります。目的RMS=√J×10⁶ ppmと通常の未除去RMSを混同しないでください。

CPU m8a版の設計勾配は10角度の片側差分で独立再メッシュ・冷間求解。Lambda GPU版は目的/平均場の2本随伴＋局所ALE形状微分です。GPUはFP64 CG/BDDC適用と随伴線形求解、CPUはメッシュ、接線組立、BDDC構築、ALE組立、SLSQPを担当。RTX5090時のCPU/GPU担当分けは維持しています。コピー元に残るFD設定や旧CPUスクリプトはGPU実行方式の根拠ではありません。実行された run_optimize.py、adjoint_runtime.py、gpu_search.py と履歴を確認してください。

Lambdaは1 GPUプロセス・CPU8スレッド・BLAS1。独立最終検証は最適化終了後にCPU3プロセス×8スレッド。A100/RTX5090比較にはCPU・OS・時計境界等の差があり、m8aとの比較には勾配アルゴリズムの差もあります。GPU単体の厳密な速度比ではありません。過去ログ比較、計時境界、未計測工程は各 README と timing.csv に明記しています。

## 最終結果と検証

独立CPU p5：中心52.438104753 mT、平均52.258800630 mT、gx=7.36063764005e-6 T/m、gz=−0.431494514601 T/m。傾斜除去後8740.286037 ppm / .456756865 mT、除去前10711.751250 ppm / .559783273 mT、目的9577.693143 ppm。外角7°、最小gap .500000025597 mm、外端厚9.562613132 mm。角度余裕補正なし。

累計31は既存3＋追加28のSLSQP major iteration数であり、すべてが受理可行点ではありません。追加フェーズの可行callback点は13。保存最良角度から再開し、SLSQP内部Hessianは引き継いでいません。ftol=1e-5正常終了、厳密KKT/大域最適は未認証。追加最適化3691.873秒、独立検証207.660秒。

cold p4/480、p5/480、p4/外境界960の全条件で28 mT・gap・非線形残差を確認。平均の最大幅.016653 mT、目的RMSの最大幅3.669233 ppm。細かい桁は再現照合用です。図のz35走査で保存場再読込による最大0.000000754 ppmの微差があり、完全一致する点/重みの保存ROIサンプルをz35だけ再利用しました。元差、修正前CSV、修正コード、失敗/復旧ログを保持。FEM再求解・精度緩和はありません。

## 原本・再実行・保存対象外

RAW_ORIGINALS_INDEX.jsonはローカル原本の所在と今回再計算したSHA256を記録します。remote_only_indicesで参照するEC2約729 MBとLambda中間場約451 MBは以前回収したハッシュ証拠であり、今回リモートに再接続して再検証したものではありません。主要なLambda初期・最終・独立検証場はDeer回収済み。Gitは生データ全体のバックアップではありません。

生メッシュ、potential/checkpoint、密なNPZ、ZIP/tar、環境バイナリ、鍵、認証情報、Library転送receipt、接続/SGの画面画像、輸送用SSHスクリプトは収録しません。電源状態のJSONは当時の履歴です。m8aベンチREADMEの『停止せず』はベンチ完了時点、その後のSTOP_VERIFIEDが停止確認の記録です。現在状態を保証するものではありません。

このsnapshot内で書込スクリプトを実行しないでください。再実行は新規runsへコピーし、元の絶対パス参照・省略した場・環境を復元してから実施してください。GPUソースの移行前snapshotとLambda上の修正後recovered/projectを区別してください。setup_remote.shのsource_bundle.tar.gzは原本に残っておりGitには含めていません。図再描画には省略NPZの復元が必要です。

## 今回の保存検査

全選別原本/コピーのSHA256、Python構文、JSON/JSONL読込、秘密情報署名を確認。隔離テストコピーで空気ROI干渉・図数値整合・最終形状/角度境界ガード、保存p5 ROIからのRMS/目的再計算と単位換算を検査。CPU/GPU受入記録の許容差適合も確認しました。新しいFEM求解やGPU速度測定ではありません。詳細はARCHIVE_TESTS.json。図の目視検証は計算終了時のfigure_and_code_review.jsonを継承しています。
''')
for name in ['curate_git_20261030.py','test_archive_20261030.py','finalize_git_20261030.py']:
    target=S/'archive_tools'/name;target.parent.mkdir(exist_ok=True);shutil.copyfile(W/name,target)
files=[p for p in S.rglob('*') if p.is_file()]
seal={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':[{'path':p.relative_to(S).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(files)]}
put(W/'git_archive_seal_20261030.json',seal)
print(json.dumps({'files':len(files),'bytes':sum(e['bytes'] for e in seal['files']),'largest':[{'path':e['path'],'bytes':e['bytes']} for e in sorted(seal['files'],key=lambda e:e['bytes'],reverse=True)[:6]]},indent=2))
