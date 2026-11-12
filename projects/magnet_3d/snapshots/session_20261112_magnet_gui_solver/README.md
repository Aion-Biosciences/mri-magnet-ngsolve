# Magnet Studio 0.4: 配列編集・GPU解析・随伴最適化

2026-11-12 JSTまでのGUI/求解コード、仕様、保存プロジェクト、検証記録と37件のGUI runを凍結保存しました。
前回のGUI保存コミット9c47639cからの追加分です。原本は C:/dev/NGsolve_fast に残し、変更していません。
**このフォルダーでアプリや書き込みスクリプトを実行しないでください。別の新規作業コピーを使用します。**

## 主な追加内容

- 対称配列の格子・型・奥行・共有角の入力、3D選択と同時編集、候補CAD検査と適用/取消、保存/再読込。
- 外側磁石の寸法/角度とヨーク追従、円弧支持、厚み指定、残厚・干渉・ROIの検査。
- 保存数値からの磁場断面表示、断面内勾配、等高線・投影流線、磁石輪郭、最適化結果の3D表示。
- ローカルGPU単発解析/SLSQP最適化、2右辺随伴、形状感度、限定的な有限差分補完、同形状時の準備情報再利用。
- ジョブ状態/中止/回復、保存メッシュの再読込残差確認、SLSQPへのC連続配列受渡し修正。
- 比較用テスト・ベンチマーク、単体/回帰テスト、過去の数値/画面検証記録。

[求解と精度の手順](NGsolve_fast/gui/SOLVER_GUIDE.txt) が現在の解析機能の説明です。
[編集GUIの説明](NGsolve_fast/gui/README.txt)には旧0.3版の「FEM実行なし」等が残っています。
原本保存のためその文言とpackage.jsonの旧版番号を変更していません。実装の__version__は0.4.0です。
[配列入力仕様](NGsolve_fast/specs/Inner_Magnet_Array_Input_Proposal_20261111_v1.txt)も収録しています。

## 計算結果の状態

37 runの内訳は、完了16、失敗3、中止2、診断16です。job.jsonの初期queuedより最終worker_status.jsonを優先して解釈してください。
磁場のNewton残差合格、物理制約、最適化収束、独立精度検証は別の状態です。GUI計算の独立p5等は未実施です。
失敗/中止/修正前の比較記録を削除したり、成功扱いへ変更していません。

### gui_20261112_174943_6f8a6aab

- [保存結果](NGsolve_fast/runs/gui_20261112_174943_6f8a6aab/output/gui_result.json) / [入力条件](NGsolve_fast/runs/gui_20261112_174943_6f8a6aab/project_input.json) / [採用配置](NGsolve_fast/runs/gui_20261112_174943_6f8a6aab/output/project.json)
- 42磁石、25反復、停止理由 iteration_limit、最適化収束認定 False。
- 平均 41.428078 mT、J=5.33270104181e-05、保存場残差 6.939e-14。

### gui_20261112_192351_ad8f8a20

- [保存結果](NGsolve_fast/runs/gui_20261112_192351_ad8f8a20/output/gui_result.json) / [入力条件](NGsolve_fast/runs/gui_20261112_192351_ad8f8a20/project_input.json) / [採用配置](NGsolve_fast/runs/gui_20261112_192351_ad8f8a20/output/project.json)
- 42磁石、25反復、停止理由 iteration_limit、最適化収束認定 False。
- 平均 42.635264 mT、J=4.16154815209e-05、保存場残差 2.876e-14。

### gui_20261112_231601_6285a2bc

- [保存結果](NGsolve_fast/runs/gui_20261112_231601_6285a2bc/output/gui_result.json) / [入力条件](NGsolve_fast/runs/gui_20261112_231601_6285a2bc/project_input.json) / [採用配置](NGsolve_fast/runs/gui_20261112_231601_6285a2bc/output/project.json)
- 42磁石、25反復、停止理由 iteration_limit、最適化収束認定 False。
- 平均 45.729896 mT、J=4.1850897026e-05、保存場残差 1.222e-13。

## 検証記録の読み方

[過去の随伴高速化検証](NGsolve_fast/gui/validation/adjoint_acceleration_20261112_v1.txt)は当時の測定です。
54磁石の2角度比較4.215倍や合成円柱比較2.981倍は、15変数全最適化への倍率保証ではありません。
有限差分の採用最良点の停留条件、曲面移動列の有限差分補完、独立p-refinementの未実施を区別します。
今回のGit保存で新しい磁場求解・GPUベンチマーク・最適化を実行していません。
新規に実行する検査は、隔離コピーでのPython/JavaScript回帰、CAD監査、構文、画像整合性、秘密情報、原本SHA-256です。
小さな合成メッシュを作る単体テストは含みます。実画面の目視QAは今回再実行していません。
新規チェック結果はリポジトリの catalog/session_20261112_magnet_gui_solver/archive_checks.json に記録します。

## Gitに保存しないデータと復元

- コード・設定・材料・入力・結果要約・勾配・反復ログ・選択した図・検証と原本台帳を保存しています。
- メッシュ.vol、保存解.sol、数値格子.npz/.npy、GPU共有ライブラリ.so、依存キャッシュ、実行制御lock/heartbeat、重複する各候補の巨大CAD診断は除外しました。原本に残っています。
- GUIの磁場断面表示には対応するNPZが必要です。3D再評価には保存メッシュ/解が必要です。Gitコピーだけではこれらの表示/再評価は完結しません。
- catalog/.../inventories/ に全37 runの元ファイル・容量・SHA-256、source_copies.jsonに収録ファイルとコピー先を保存しています。Gitは完全な生データバックアップではありません。
- テスト用に一時コピーへ補った数値格子はtest_fixtures.jsonにハッシュを記録します。Gitへは入れていません。
- 別環境で使う場合、同じハッシュの原本データを新規コピーへ復元し、既存Python/NGSolve/Three.jsとWSL/CUDA/cuDSSを確認します。依存関係の導入・GPUバイナリ構築・本計算はこの保存作業には含まれません。
- 古いPIDや制御ファイルを再利用しません。新計算には新しいrunを作り、凍結済み入力・結果を上書きしません。

## 今回の自動検査結果

Python 234件・489 subtests、JavaScript 97件、CAD 25ケース、配列移行25ケースが合格しました。
6,163収録ファイルと全37 run・6,699原本ファイルのハッシュを照合しました。
初回の2件失敗は隔離コピーにGit外ROIテストデータが無かったためで、対応する数値データと期待値を補い、コード変更なしで全件を再検査しました。初回ログも保管しています。
