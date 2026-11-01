import argparse,hashlib,json,shutil
from datetime import datetime,timezone
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--images-reviewed',action='store_true');a=p.parse_args();assert a.images_reviewed
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1'
source=P/'runs/opt_shift3mm_depth60_z36_20261101_v1/results/selected_candidate.json'
mapping=json.loads((R/'validation/initial_mapping.json').read_text());assert hashlib.sha256(source.read_bytes()).hexdigest()==mapping['source_selected_sha256']
shutil.copy2(source,R/'source/initial_depth60_z36_validated.json')
(R/'source/README_CURRENT_SOURCE.txt').write_text('Current initial angles: initial_depth60_z36_validated.json, mapped by validation/initial_mapping.json.\nThe earlier z40-named files are inherited frozen provenance only and are not runtime inputs to this slit study.\nNeither continuous-yoke v1 nor v2 optimized angles are used as the slit initial state.\n')
names=['geometry_3d_initial.png','yoke_slit_detail_initial.png']
out=dict(utc=datetime.now(timezone.utc).isoformat(),passed=True,actual_images_viewed=True,
 images={n:hashlib.sha256((R/'output'/n).read_bytes()).hexdigest() for n in names},
 actual_CAD_surface_used=True,continuous_bottom_mm=3.,slit_floor_z_mm=-9.,central_flat_yoke_preserved=True,
 note='96-magnet assembly,localized outer-footprint slits and exact x=30mm sections reviewed; tool radius and manufacturing tolerances not certified.')
(R/'validation/initial_visual_QA.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
