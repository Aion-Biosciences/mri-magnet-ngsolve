from pathlib import Path
p=Path(__file__).with_name('build_report.py');s=p.read_text(encoding='utf8')
lines=s.splitlines()
ids=[i for i,l in enumerate(lines) if l.startswith('add(') and 'h=0.25' in l];assert len(ids)==1
lines[ids[0]]="add('外側角がCAD形状の境界に到達した列だけ、前回検証済みの独立再メッシュ片側2次差分を使用。使用した境界勾配はh=0.25度とh/2の差が従来3%以内。不合格の最終勾配は除外し、停止診断を保存しました。その他は随伴感度。閾値の緩和・無条件対称化なし。','SmallJP')"
p.write_text('\n'.join(lines)+'\n',encoding='utf8')
