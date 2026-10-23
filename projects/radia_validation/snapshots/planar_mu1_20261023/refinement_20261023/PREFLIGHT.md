# 追加収束検証の事前確認

2026-10-23。親タスクの追加指示により、FEMの本番メッシュによるμr=1前進計算1回と、Radia 0.5 mmの1段だけを準備した。

- 本番 `final_cold/mesh.vol` を読み取りコピー。SHA256 `da2c412fa1dcb872a7c88f285c6c560b7ec5e20c147dc549b76df5bc11e921cc` は保存記録と一致。6磁石の最終配置、Br、非線形H(B)、40,000点ROI、外部境界を維持。
- FEM：69,668三角形、H1 P3、314,215 DOF。再メッシュなし。局所DOF対を重複込みで数えると6,966,800組。16 byte/組の行列ストレージ目安の30倍＋512 MiBを計画用の余裕として3,880,934,912 bytes（約3.61 GiB）。疎Choleskyを使い、全面密DOF行列は作らない。これは保証されたピーク上限ではない。
- Radia：maxh=0.5 mm、BDM1、2,656三角形、8,228 DOF、境界260辺、電荷見込み3,176。全面密Gram相当80,695,808 bytes（76.96 MiB）。この8倍＋512 MiBを作業領域の余裕として1,182,437,376 bytes（約1.10 GiB）。実際は圧縮ブロックと行列を明示しない反磁場作用を使う。
- メッシュとFESのみの確認は3.463秒、プロセス群RSS peak 150.344 MiBで完了。まだ行列組立・非線形求解をしていない時点の計測。
- 実行は逐次、NGSolve 8 workers、BLAS 1、BELOW_NORMAL。TaskManager外のGetNumThreadsは1、内部は8と確認。旧比較は1 workerなので速度倍率には使わない。
- 各プロセス群RSS 8 GiBまたはwall 600秒で停止。0.25 mmへの自動追加、最適化、3D実装はしない。

機械可読の値は `inputs/preflight.json` と `runs/20261023T071323148948Z_preflight/result.json`。メッシュだけの事前確認時に保存した `ngsolve_threads: 1` はTaskManager外の取得値であり、8 workerの要求値を示すものではない。求解runは内外の値を別フィールドに記録する。
