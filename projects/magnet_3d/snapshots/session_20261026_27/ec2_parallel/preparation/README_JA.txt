EC2 NGSolve 並列性能実験・初期調査／再開用パッケージ
2026-10-25

最新の容量内訳とOS据置案の比較は FOLLOWUP_JA.txt を先に参照。

成果と現在の状態
SSH接続・ホスト照合は成功。EC2での基準計算、並列比較、有限差分のPDE計算、最適化は未開始。
永続ディスク空き7.50 MiBと、同一版NGSolveの公式wheelのAL2非互換性が障害。
実測高速化率はない。reference_timing.csv と図は既存Deer計算の値である。
詳細は REPORT_JA.txt、機械可読状態は status.json を参照。

保存内容
- ec2_preflight.txt / preflight_status.json: 成功した読み取り専用SSH調査。
- source_manifest.json: 変更しない原本24ファイルのSHA256、コピーとの一致。
- case/: 必要な3Dコード・物性・設計・厳密に同じメッシュ。
- reference/: 既存p4結果、p3結果、2D最適化の目的と変数定義の根拠。
- baseline_contract.json: 同条件の比較対象と暫定の再現判定基準。
- fd_plan.py / fd_plan.json: 実設計の42 Cartesian磁化成分に対する差分候補。
- preparation_validation.json: 252候補の対称性・強度制約・差分公式検証。
- case/code/forward3d_portable.py: 計測・監視のLinux対応ドラフト。
- portable_runner.diff: 原本からの差分。物理式・ROI積分の関数ASTは同一。

ドラフトの制限
Linux上では未検証。EC2に転送・インストールしていない。
パーサ・import、入力・幾何・ROI積分の軽量テストはDeerの既存NGSolve環境で通過。
--warm-from は同一メッシュ・同じ次数・同じDOF順序の状態にだけ使う。自動互換性検証は未実装。
必ずcold再現とcold/warm品質比較後にwarm計測を採用する。
接線組立＋自動BDDC更新は現在も合同の計測ブロック。分離値を報告してはいけない。
プロセス一括管理、Linuxの外部タイムアウトとグループ終了、切断耐性を備えた起動手順、
全候補の結果収集・勾配誤差検証、3D制約・短い最適化の接続は今後の実装項目。
コード中の監視は0.5秒周期、1タスク24 GiB、ホスト空き64 GiB、出力空き2 GiB、7200秒。
LinuxピークRSSはサンプリング値で厳密なOS高水位ではない。/usr/bin/time -v等で補完する。
設定値は計測用の保守的な初期案であり、性能結果ではない。

再開手順（自動実行しない）
1. ユーザーが許可した手段で永続ディスク空きを確保。既存ファイルを勝手に削除しない。
2. AL2内の専用prefixにPythonと同じ版NGSolveを準備できるか確認。
   現行wheelの強制導入、OS/glibcの置換、システムPython変更はしない。
3. freshな実験フォルダにcaseとコードだけ転送し、転送後のhashを照合。
4. 軽量テスト後、同一メッシュ・p4・cold・1スレッドを2回。1回目の実測で残り時間を再見積り。
5. 1/2/4/8スレッド、BLAS=1の比較。cold PDEと新規メッシュ生成を別扱いにする。
6. 少数候補とP=1/2/4から差分品質・メモリを検証。妥当ならP×Tを段階的に拡大。
7. 3D制約の選択後、同じ初期値・摂動幅・制約・許容誤差で短い最適化を比較。

将来の単発コマンド例（互換環境・外部timeout・保存先確認後にのみ使う）
python -B case/code/forward3d_portable.py --tag baseline_p4_t1_r1 --order 4 --threads 1 --mesh-from reference_mesh
タグの再利用は禁止。cold基準には保存済みpotential.solを渡さない。
fd_plan.py --emit-candidate 0 v00_+1 candidate.json はその候補の設定だけを出力する。
高さを変えるだけなら同じPDE解を再評価する。43番目のPDE求解を増やさない。

制約判断を親へ返す事項
既存2Dの高さ上限は90 mm、採用3D設計のz90でgzは約40.867 microT/mmであり未実行可能。
95.80819 mmの根候補は上限外。上限や初期値を勝手に変更しない。
案A: gz=0を等式、gx/gyを独立検証・受入判定（対称構造を踏まえた継承）。
案B: gx=gy=gz=0の3等式（メッシュノイズとほぼ従属する制約のランク評価が必要）。
いずれも高さ最大化を維持し、CV最小化へ変更しない。
