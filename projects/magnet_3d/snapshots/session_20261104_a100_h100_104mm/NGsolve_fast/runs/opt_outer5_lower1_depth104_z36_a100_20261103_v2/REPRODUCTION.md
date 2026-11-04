# ROI36・104 mmの追加最適化（phase2）

前回run `opt_outer5_lower1_depth104_z36_a100_20261103_v1` の独立検証済み採用評価52の30角度を初期値とする。前回30反復後、SLSQP履歴をリセットし、追加上限30反復。条件・目的関数・精度・数値対称性基準の変更なし。

初期場と完了済み感度は同じ点・同じコード・同じA100環境からハッシュ検証後に再利用。初期Taylor等の新規実行は主張しない。正確な継承検証は validation/continuation_invariants.json、source/continuation_history.json に記録。初期値は source/initial_angles.csv、config/experiment.json。ログは phase2 と通算反復を併記する。

このrunを上書きして再実行しない。再現は tools/manage.py prepare で新runを用意し、コード・設定・初期値とlinux_python.shを複製。保存場を利用できなければ新しい初期場と必要な精度検証を行う。今回の正確な再開手順は artifacts/lambda104_z36_20261103_continuation/ の準備ドライバーと outer5_lower1_depth104_z36_a100_continuation_design/verify_continuation.py を参照。

最適化後は finalize.py の cold/p5/外境界/ROI積分を実行。Deer回収後 local_finalize.py で保存場から図を作る。中心軸図は artifacts/axis_depth104_z36_a100_20261103_v2。報告書・図は実画像を確認し、seal_results.py は必要な検証合格時のみcompletion.jsonを作る。

単一GPU UUIDに固定。別の8GPU検証へ干渉しない。既存結果・環境・認証設定を変更しない。元runの再現説明も併せて参照。
