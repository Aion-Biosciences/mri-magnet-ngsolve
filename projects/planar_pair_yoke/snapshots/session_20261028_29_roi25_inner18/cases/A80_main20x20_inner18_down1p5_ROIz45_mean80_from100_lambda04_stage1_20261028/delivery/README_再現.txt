再現手順（Deerの既存NGSolve環境）
Python3.11 / NGSolve6.2.2608。2D奥行無限、N40、既存ma2015 B-H / vacuum_c1外挿。
configに全形状、ROI45mm、平均下限0.080T、強度0..1、初期は検証済み100mT採用磁化を保存。
重量データ索引からmeshes/base/mesh.volとreference/source100_cold.solを組で新規フォルダへコピーする。
同一メッシュの保存場を初期状態としてrunner.py baseline / optimize を順に実行。NGSolve8threads、BLAS1。
初期メッシュを再生成した場合は旧メッシュの場を読まず、baselineをcoldで評価するよう明示変更が必要。
prepare_validations.py の後、refined/expanded各フォルダでmeshを生成。
最終候補確定後prepare_validations.py --sync、各validationフォルダでrunner.py validate --label <label> --threads 4。
必要な場合のみrestoreで同じ80mT下限に対する微小な実行可能性余裕を設け、補正量を記録し再検証。
既存結果に書き込まず別フォルダで実行すること。重量mesh/fieldはheavy_local_files.jsonの所在とSHA256を参照。
最適化の実用終了と厳密KKT、離散化誤差は別。ルーチンのPDE数値勾配検査はユーザー方針により未実施。
