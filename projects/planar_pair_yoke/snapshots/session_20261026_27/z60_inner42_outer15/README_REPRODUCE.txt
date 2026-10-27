z60 ROI: absolute center (0,60) mm, ellipse full10x2 mm. Geometry/materials unchanged from z44.
Existing environment: /mnt/ngsolve/experiments/ec2_parallel_20261025
Set PYTHONPATH to install/lib/python3.11/site-packages; LD_LIBRARY_PATH to install/lib:env/lib. BLAS/OMP/MKL/NUMEXPR=1.
Copy this folder into a fresh run directory. run_ec2.py --mode validate --case base --threads 8 reproduces final cold validation; use refined/expanded in separate directories.
For optimizer restart from initial z44 source, use the preserved payload archive and run check-start first, then copy successful baseline into a fresh optimization directory. Do not overwrite finished optimization.
Full checkpoints, parameters, meshes, results and original z44 references are retained. No credentials included.
