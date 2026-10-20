"""Verify archived bytes and execute regression tests from a fresh extraction."""
from pathlib import Path
import json,tempfile,zipfile,subprocess,sys,time,hashlib,xml.etree.ElementTree as ET
BASE=Path(__file__).resolve().parent
archive=BASE/'deliverables/D100_H35_T8_45steel_reproducible_bundle.zip'
target=Path(tempfile.mkdtemp(prefix='ngsolve_D100_T8_bundle_check_')).resolve()
start=time.perf_counter()
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for name in z.namelist():
        candidate=(target/name).resolve()
        if not candidate.is_relative_to(target):raise RuntimeError('Archive member escaped extraction target')
    z.extractall(target)
manifest=json.loads((target/'deliverables/content_manifest.json').read_text())
for row in manifest['files']:
    p=target/row['path'];assert p.stat().st_size==row['bytes']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'],row['path']
with (target/'clean_test.log').open('w',encoding='utf-8') as log:
    result=subprocess.run([sys.executable,'-m','pytest','-q','--junitxml=clean_tests.xml'],cwd=target,stdout=log,stderr=subprocess.STDOUT)
suite=ET.parse(target/'clean_tests.xml').getroot().find('testsuite')
receipt={'archive':str(archive),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'extracted_to':str(target),'manifest_files_verified':len(manifest['files']),'returncode':result.returncode,'tests':suite.attrib,'wall_s':time.perf_counter()-start,'log':str(target/'clean_test.log')}
(BASE/'deliverables/bundle_validation.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))
raise SystemExit(result.returncode)
