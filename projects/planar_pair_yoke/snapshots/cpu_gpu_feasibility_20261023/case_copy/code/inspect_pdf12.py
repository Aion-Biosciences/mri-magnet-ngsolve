"""Render saved PDF pages for manual inspection; no magnetic calculations."""
import json
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[1]

def main():
    source = ROOT / 'figures' / 'angle_x_height12_report.pdf'
    with fitz.open(source) as doc:
        assert len(doc) == 7, f'Expected seven report pages, found {len(doc)}'
        records = []
        for index, name in [(1, 'report_field_render.png'), (6, 'report_summary_render.png')]:
            page = doc[index]
            target = ROOT / 'validation' / name
            page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False).save(target)
            records.append(dict(page=index+1, rendered=str(target), text=page.get_text()))
        print(json.dumps(dict(source=str(source), pages=len(doc), renderings=records), ensure_ascii=True))

if __name__ == '__main__':
    main()
