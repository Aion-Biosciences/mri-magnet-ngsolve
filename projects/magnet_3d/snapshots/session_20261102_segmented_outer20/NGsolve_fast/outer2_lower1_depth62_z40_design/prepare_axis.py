"""Prepare postprocessing only; execute after independent final fields exist."""
from pathlib import Path
import ast
P=Path(__file__).resolve().parents[1];S=P/'artifacts/axis_z50_20261102_v1';O=P/'artifacts/axis_z40_20261102_v1'
O.mkdir(exist_ok=False)
old='opt_outer2_lower1_depth62_z50_20261102_v2';new='opt_outer2_lower1_depth62_z40_20261102_v1'
for n in ('evaluate_axis.py','axis_features.py'):
 v=(S/n).read_text(encoding='utf8').replace(old,new)
 if n=='evaluate_axis.py':
  v=v.replace('50.123','40.123').replace('z_mm=50.','z_mm=40.').replace('[50.]','[40.]').replace('abs(z-50)','abs(z-40)')
  # Do not repeat the exploratory FD root finder that can mistake a FE jump for a root.
  a=v.index('  roots={}');b=v.index('  center=dict(',a)
  v=v[:a]+"  roots={'note':'Only element-local direct roots from axis_features.py are used; FD jumps are excluded.'}\n"+v[b:]
 if n=='axis_features.py':
  v=v.replace("b=min(candidates,key=lambda q:abs(q['z_mm']-a['z_mm']))", "if not candidates:continue\n b=min(candidates,key=lambda q:abs(q['z_mm']-a['z_mm']))")
 ast.parse(v);(O/n).write_text(v,encoding='utf8')
v=(S/'make_deliverables.py').read_text(encoding='utf8')
v=v.replace('50 mm','40 mm').replace('50.0','40.0').replace('48.5','38.5').replace('51.5','41.5')
v=v.replace('ax.axvline(50,','ax.axvline(40,').replace('ax.plot(50,','ax.plot(40,').replace('xy=(50,','xy=(40,')
v=v.replace("'z = 50 mm", "'z = 40 mm").replace('ROI 中心 50','ROI 中心 40')
v=v.replace("ax.set_ylim((0, 560) if row == 0 else (-600, 750))", "ax.set_ylim((0, max(float(a['magnitude_T'].max()*1000) for a in data.values())*1.08) if row == 0 else (min(float(a['direct_gradient_T_m'].min()) for a in data.values())*1.1,max(float(a['direct_gradient_T_m'].max()) for a in data.values())*1.1))")
v=v.replace("ax.set_ylim((0, 83) if row == 0 else (-6.8, .2))", "ax.set_ylim((0, max(float(a['magnitude_T'][z>=30].max()*1000) for a in data.values())*1.15) if row == 0 else (min(float(a['direct_gradient_T_m'][z>=30].min()) for a in data.values())*1.15,max(.2,max(float(a['direct_gradient_T_m'][z>=30].max()) for a in data.values())*1.15)))")
v=v.replace("'z = 40 mm\\n|B| = 30.77118 mT\\n主成分は Bx'", "f\"z = 40 mm\\n|B| = {center['cold']['B_mT']:.5f} mT\\n主成分は Bx\"")
v=v.replace("'z = 40 mm\\nd|B|/dz = −0.857966 T/m'", "f\"z = 40 mm\\nd|B|/dz = {center['cold']['direct_gradient_T_m']:.6f} T/m\"")
v=v.replace("xytext=(66, 49)","xytext=(.57,.64), textcoords='axes fraction'")
v=v.replace("xytext=(62, -3.3)","xytext=(.49,.45), textcoords='axes fraction'")
v=v.replace("axes[1, 1].text(.96, .08, '30–100 mm：確認点で勾配はすべて負\\nROI の軸上範囲：38.5–41.5 mm（緑）',", "axes[1, 1].text(.96, .08, ('30–100 mm：確認点で勾配はすべて負' if all(np.all(a['direct_gradient_T_m'][z>=30]<0) for a in data.values()) else '勾配零点候補は CSV を参照')+'\\nROI の軸上範囲：38.5–41.5 mm（緑）',")
a=v.index("readme = '''");b=v.index("(ROOT / 'README_ja.md').write_text",a)
v=v[:a]+'''readme = f"""# ROI40設計の中心Z軸磁場・勾配

source: `{evaluation['source_run']}` / 採用候補 `{evaluation['selected_candidate']}`
保存された独立cold p4場を主結果、同設計のp5場を精度比較に使用。新規求解なし。

## 中心z=40 mm
|指標|cold p4|p5|
|---|---:|---:|
|磁場強度 mT|{center['cold']['B_mT']:.10f}|{center['p5']['B_mT']:.10f}|
|磁場強度のz微分 T/m|{center['cold']['direct_gradient_T_m']:.10f}|{center['p5']['direct_gradient_T_m']:.10f}|
|Bx mT|{center['cold']['Bxyz_mT'][0]:.10f}|{center['p5']['Bxyz_mT'][0]:.10f}|
|By mT|{center['cold']['Bxyz_mT'][1]:.10f}|{center['p5']['Bxyz_mT'][1]:.10f}|
|Bz mT|{center['cold']['Bxyz_mT'][2]:.10f}|{center['p5']['Bxyz_mT'][2]:.10f}|

主成分Bxと磁場強度を区別。Z軸上で評価することはBzを評価することではない。
ROI体積フィットの3D傾斜とは別の局所微分。

## 手法と精度
z=0は中央ヨーク上面、x=y=0。z=2-100 mmを0.05 mm刻みで評価。
形状および7921点の材料検査で、差分余白1.5-100.5 mmまで空気であることを確認。
空気中のB=-mu0 grad(phi)、dB/dz=-mu0 Hessian(phi)[:,z]から要素内で直接微分。
5点中心差分のh=0.025/0.05/0.1/0.2 mmと比較。同一要素内の6点でh=0.0001 mmも比較。
H1有限要素場のBとHessianは要素境界で跳び得るため、図では要素境界を接続しない。
2-30 mmの最大p4/p5差は磁場{comparisons[0]['p4_p5_max_abs_delta_B_mT']:.6g} mT、勾配{comparisons[0]['p4_p5_max_abs_delta_direct_gradient_T_m']:.6g} T/m。
30-100 mmの最大差は磁場{comparisons[1]['p4_p5_max_abs_delta_B_mT']:.6g} mT、勾配{comparisons[1]['p4_p5_max_abs_delta_direct_gradient_T_m']:.6g} T/m。
ROI軸上38.5-41.5 mmの最大差は磁場{comparisons[2]['p4_p5_max_abs_delta_B_mT']:.6g} mT、勾配{comparisons[2]['p4_p5_max_abs_delta_direct_gradient_T_m']:.6g} T/m。
近傍の曲線・ピーク・零点候補は専用メッシュ精度検証を行っておらず、確定値と扱わない。
零点は同一要素内の直接微分に限定し、跳びを跨ぐ符号反転を除外。候補はstationary_candidates.csvに保存。

## 成果物
center_axis_field_gradient.png: 2段グラフ、全範囲と30-100 mm拡大。
center_axis_field_gradient.csv: 全成分、磁場強度、直接微分、複数刻み差分、要素番号。
method_and_source.json: ソースのSHA256、数値、手法、比較の詳細。
"""
''' +v[b:]
ast.parse(v);(O/'make_deliverables.py').write_text(v,encoding='utf8')
print(str(O))
