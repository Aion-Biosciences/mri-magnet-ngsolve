20×20 mm主磁石の3D磁場カタログ

主対象は3Dの保存場を持つ独立設計・奥行き条件です。20×10 mm薄型磁石、10×10 mm主磁石、2Dのみのケースは含みません。
旧42個配置の60/80 mmは同じ2D設計の3D固定評価です。今回18個配置のz40初期評価、z40最適化、z35最適化とは条件が異なります。
現在の cases.json は最終値が揃ったカードのみです。pending.json が空でない場合、PDFはDRAFTであり未確定ケースを含みません。

ROIは奥行き中央面y=0上の楕円。旧ケースは全幅10×全高2 mm・中心z90 mm、今回ケースは全幅15×全高3 mmです。
z=0は中央ヨーク上面。旧くさび形状では左右の支持部のみz=5.17638 mmまで上がっています。ROI90はこの支持部からの高さではありません。
b=|Bxyz|。平均と一次平面フィットは同じ物理面積重みで評価します。
除去なしRMS=sqrt(<(b-<b>)^2>)。傾斜除去RMS=sqrt(<(b-a-gx*x-gz*(z-zROI))^2>)。
ppmは各ROI平均bで正規化。mTは絶対RMSです。両者とも定数平均を除き、一次傾斜の除去だけが異なります。
目的RMS=sqrt(残差分散+lambda*一次傾斜分散)/平均b。旧設計には新しいlambdaを遡って割り当てていません。
一次フィット係数gx/gzと中心軸の局所微分は別物です。

図は|Bxyz|、流線は中央面への(Bx,Bz)投影。3D空間をたどる流線そのものではありません。
共通色軸1～3000mT対数。範囲外は端色。形状の等アスペクト比を維持し、図のz表示範囲は各図内に記載します。
資料作成だけのFEM求解・メッシュ再生成・再最適化は実施していません。旧場の不足図は保存mesh/potentialから読み出して評価しました。
旧原本と今回の原成果は変更していません。source_hashes.jsonにSHA256と原本の所在があります。

再利用素材:
cards/Dxx.png、Dxx.pdf: 各ケースの独立した高解像度マップ。
catalog_metrics.csv/json: 数値、条件、元ケースの対応。
data/Dxx/config.json、metrics.json、検証記録: 対応する採用設計と保存精度。
data/Dxx/map.npz: 保存場から得たプロット用x,z規則格子と3成分B[T]。大きいため別ZIPへ分けます。
prepare_catalog.py: 元データの収集と旧ROI点の面積加重一次フィット。
export_old_saved.py: 旧保存mesh/fieldの後処理のみ。元ケースのコード・NGSolve環境が必要。
plot_cards.py: 格子データから共通スタイルの図を生成。
make_catalog.py: ReportLabでA4のPDFと数値CSVを生成。日本語フォントはWindowsの游ゴシック。

環境の例:
科学処理 C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe
PDF組版 C:/Users/shiro/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe
PDF目視用レンダリング pdftoppm -png -scale-to 1800 <PDF> <prefix>

数値桁数は表示精度であり、物理的精度の保証ではありません。材料同定・加工強度・厳密KKT・大域最適は本カタログで追加検証していません。
