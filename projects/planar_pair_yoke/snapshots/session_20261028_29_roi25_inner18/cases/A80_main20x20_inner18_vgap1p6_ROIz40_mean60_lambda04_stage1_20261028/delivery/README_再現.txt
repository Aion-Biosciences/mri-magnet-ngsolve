再現手順（Deerの既存NGSolve環境）
Python3.11 / NGSolve6.2.2608。2D奥行無限、N40、既存ma2015 B-H / vacuum_c1外挿。
configに全形状、ROI40mm、平均下限0.060T、強度0..1、初期は検証済みz40・60mT採用磁化を保存。
重量データ索引からmeshes/base/mesh.volとresults/initial_savedmesh.solを組で新規フォルダへコピーする。
今回の初期磁化は検証済みz40採用解。縦間隙1.6mmの新メッシュ上でbaselineをcold求解し、その保存場からoptimizeを実行。
進捗出力付きの実行はphase_driver.py baseline / optimizeを使用。NGSolve8threads、BLAS1。
初期メッシュを再生成した場合は旧メッシュの場を読まず、baselineをcoldで評価するよう明示変更が必要。
prepare_validations.py の後、refined/expanded各フォルダでmeshを生成。
最終候補確定後prepare_validations.py --sync、各validationフォルダでrunner.py validate --label <label> --threads 4。
必要な場合のみrestoreで同じ60mT下限に対する微小な実行可能性余裕を設け、補正量を記録し再検証。
既存結果に書き込まず別フォルダで実行すること。重量mesh/fieldはheavy_local_files.jsonの所在とSHA256を参照。
previewに今回の初期形状図・移動前後座標・境界距離を保存。物理条件・初期磁化はconfig/case.jsonとconfig/optimization.jsonが正。
最下段固定、中段−1mm、上段−2mm。縦の表面間隙1.6mm。磁石本体は固定、磁化のみ変数。
将来の第二段階では実形状の干渉制約が必要。5mm角の縦隣接2個は各45°回転で重なる。
進捗はpython read_live.pyで読取。heartbeatは監視生存で、progress.updated_utcが数値進展時刻。
このケースではFEM worker自己報告とprocess-tree計測を使用し、計測範囲と時刻も記録。
数値解法・収束基準は進捗機能により変更していない。開始時チェック記録の不足はverify_reuse.pyで確認して修復。
最適化の実用終了と厳密KKT、離散化誤差は別。ルーチンのPDE数値勾配検査はユーザー方針により未実施。
