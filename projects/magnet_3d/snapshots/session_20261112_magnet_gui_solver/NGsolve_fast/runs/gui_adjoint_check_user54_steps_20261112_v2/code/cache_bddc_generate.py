from pathlib import Path
p=Path(__file__).resolve().parent
p.joinpath('cache_bddc.cpp').write_bytes(p.joinpath('cache_bddc_stable_source.cpp').read_bytes())
