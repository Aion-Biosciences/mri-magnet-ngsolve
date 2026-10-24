"""Render the new saved PDF with existing Poppler, without numerical analysis."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import time

R = Path(__file__).resolve().parents[1]


def main():
    pdf = R / 'stationary_height_trial_report.pdf'
    executable = shutil.which('pdftoppm.exe')
    assert executable, 'Existing Poppler is required; no installation is attempted'
    assert pdf.is_file()
    output = R / 'results/pdf_render'
    revision = 1
    while output.exists():
        revision += 1
        output = R / f'results/pdf_render_v{revision}'
    output.mkdir()
    started = time.perf_counter()
    command = [executable, '-r', '100', '-png', str(pdf), str(output / 'page')]
    subprocess.run(command, check=True, cwd=R)
    pages = sorted(output.glob('page-*.png'))
    assert len(pages) == 7, f'Expected seven report pages, found {len(pages)}'
    record = dict(renderer=executable, source_pdf='stationary_height_trial_report.pdf',
                  source_sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),
                  pages=[p.relative_to(R).as_posix() for p in pages],
                  dpi=100, elapsed_s=time.perf_counter()-started,
                  independent_rerender_performed=True,
                  visual_inspection_record='results/visual_QA.json')
    (R / 'results/pdf_rendering.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    with (R / 'results/pdf_rendering_history.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(record) + '\n')
    print(json.dumps(record), flush=True)


if __name__ == '__main__':
    main()
