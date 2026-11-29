"""Adapt output labels and provenance to the approved geometry; never solves."""
from pathlib import Path
import ast
R=Path(__file__).resolve().parents[1]/'runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1'
C=R/'code'
oldpdf='fixed_outer_add3_middle_top_ROI36_report.pdf'
newpdf='yoke11p5_outer16_innerup0p5_ROI36_report.pdf'
for name in ('pdf_layout24.py','report24.py','report_pdf24.py','plot24.py','audit_artifacts24.py','finalize24.py'):
    p=C/name;t=p.read_text(encoding='utf8')
    t=t.replace(oldpdf,newpdf).replace('outer13deg','outer16deg').replace('fixed13deg','fixed16deg').replace('outer 13deg','outer 16deg')
    t=t.replace('外側13°','外側16°').replace('外側角13°','外側角16°').replace('外角13°','外角16°')
    if name=='report24.py':
        t=t.replace('initial_q_rad=[0.]*24',"initial_q_rad=read(R/'config/initial_angles.json')['q']")
        t=t.replace('inner_volume_old_mm3=18000','inner_volume_old_mm3=20160')
        t=t.replace("scope='Same ROI/objective/p4; positions shifted,20 smaller magnets added and outer fixed. Not a single-factor comparison. Both optimization stop reasons retained.'", "scope='Same ROI/objective/p4 and82magnet count. Yoke10to11.5mm downward,outer13to16deg fixed,all80inner magnets up0.5mm. Same inner volume20160mm3. Not a single-factor comparison.'")
        t=t.replace("('previous_62magnets_p4',19,18000,", "('previous_yoke10_outer13_p4',24,20160,")
        t=t.replace('new_82magnets_initial_p4','new_geometry_initial_p4').replace('new_82magnets_selected_p4','new_geometry_selected_p4')
        lines=t.splitlines()
        for i,l in enumerate(lines):
            if l.startswith('conditions='):
                lines[i]="conditions='内側N40・5×5×12 mmが60個、3×3×12 mmが20個。奥行12 mm×5、間隙2.5 mm×4、全長70 mm。内側全80個を前回から+z0.5 mm移動しx/yは不変。5 mm角中心z=4.55/12.15/19.75 mm、x絶対値=8.3/15.9、10.054598/17.654598、11.809197/19.409197 mm。3 mm角は中段x=±3.8,z=12.15、上段x=±4,z=19.75 mm。外側N35H・30×20×70 mmが2個、底面内側辺(±20,0)を軸に16°固定。ヨーク中央厚11.5 mm（下面へ1.5 mm追加）、上面z0、真円弧R30、スリットなし。'"
            elif l.startswith('initialnote='):
                lines[i]="initialnote='初期24角度は前回opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1の採用eval_0032を継承。全左向きへリセットしていない。内側の列配置の傾き13°は維持し、外側のみ16°固定。8左右ペア×中央/隣接/最外端の3奥行群＝24形状・磁化角度。左右鏡映、前後対称、強度1。'"
        t='\n'.join(lines)+'\n'
        t=t.replace('内側3mm角追加・外側固定 計算報告書','ヨーク増厚・内側上昇 計算報告書').replace('中・上段3 mm角追加型82磁石・24変数','ヨーク11.5 mm・外側16°・内側+0.5 mm')
    elif name=='report_pdf24.py':
        t=t.replace('中・上段3mm角追加／外側固定／ROI36','ヨーク増厚・内側上昇／外側16度／ROI36')
        t=t.replace("page('中・上段に3 mm角磁石を追加'", "page('ヨーク増厚・内側磁石の上方移動'")
        t=t.replace('z=4.05','z=4.55').replace('z=11.65','z=12.15').replace('z=19.25','z=19.75')
        t=t.replace('30×20×70 mm、13°固定','30×20×70 mm、16°固定').replace('中央厚10 mm','中央厚11.5 mm')
        t=t.replace('外側の位置・形状・磁化とヨークは前回eval_0033から変更なし。内側は全て形状0°・磁化−xから開始。','ヨーク下面を1.5 mm下げ、外側は16°固定。内側は全80個を+z0.5 mm移動、x/y不変。初期角度は前回82磁石の採用eval_0032を継承。')
        t=t.replace('内側-ヨーク0.514466','内側-ヨーク1.014466')
        t=t.replace('前回の連続R30形状を固定して使用。','R30を維持し中央厚11.5 mm・外側16°に変更して固定。')
        t=t.replace("'前回62個','今回82個'","'前回82個','今回82個'")
        t=t.replace('ただし、中心配置変更、3 mm角20個追加、外側固定が同時に入っているため、単一要因の効果ではありません。内側体積18,000→20,160 mm³（12%増）。前回も30反復上限の候補。','ヨーク厚10→11.5 mm、外側固定角13→16°、内側全体+z0.5 mmを同時に変更した比較です。単一要因の効果ではありません。内側体積20,160 mm³・磁石数82は同じです。前回は30反復上限の候補。')
    elif name=='plot24.py':
        t=t.replace('yoke10mm','yoke11.5mm').replace('yoke10 mm','yoke11.5 mm')
        t=t.replace('(-13,46)','(-15,46)').replace('(-12,23)','(-14,23)')
        t=t.replace('(-10.6,E[1]+3)','(-12.1,E[1]+3)')
        t=t.replace('(E[0]+1,-10)','(E[0]+1,-11.5)').replace('(-10+E[1])/2','(-11.5+E[1])/2').replace('10+E[1]','11.5+E[1]')
    elif name=='audit_artifacts24.py':
        t=t.replace("'Stop reason is30iteration limit; no convergence/global optimum claim; all independent validation passed.'", "f'Stop reason {S[\"optimization\"][\"stop_reason\"]}; convergence flag {S[\"optimization\"][\"success\"]}; no global optimum claim.'")
    elif name=='finalize24.py':
        t=t.replace("'add3_midtop_roi36_20261107_v1'","'yoke11p5_outer16_innerup0p5_roi36_20261107_v1'")
    ast.parse(t);p.write_text(t,encoding='utf8')
print('Report and plotting provenance updated; syntax passed. No solve performed.')
