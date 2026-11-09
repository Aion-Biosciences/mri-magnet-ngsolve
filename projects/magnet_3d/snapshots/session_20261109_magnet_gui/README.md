# Magnet Studio GUI stage 1-2 archive (2026-11-09 JST)

This frozen snapshot preserves the GUI added after commit `609ed6a6`, its functional specification, an independently saved project, and the lightweight data needed by all 18 registered cases. All 286 payload files are exact copies from `C:/dev/NGsolve_fast` (43,744,541 bytes). Original files, existing archives, numerical jobs and the running GUI service were not modified.

## Entry points

- [GUI operation and limitations](NGsolve_fast/gui/README.txt)
- [Functional specification](NGsolve_fast/specs/Magnet_GUI_Functional_Spec_20261109_v1.txt)
- [Windows launcher](NGsolve_fast/Start_Magnet_GUI.cmd)
- [Saved editable project](NGsolve_fast/gui/projects/project_20261109T005540_ad989c11b8.json)
- [Previously recorded acceptance and browser checks](NGsolve_fast/gui/validation/acceptance.txt)
- [Previously recorded 18-case CAD audit](NGsolve_fast/gui/validation/catalog_audit.json)
- [Source paths and SHA-256 manifest](../../../../catalog/session_20261109_magnet_gui/source_copies.json)
- [New archive/test verification](../../../../catalog/session_20261109_magnet_gui/archive_checks.json)
- [New 18-case CAD audit](../../../../catalog/session_20261109_magnet_gui/catalog_audit_new.json)

## Scope and scientific status

The GUI reads saved results and provides condition editing, 3D inspection, geometry/collision checks, independent project saves, and comparisons. It has no FEM solve, mesh generation or optimization launch API. Edited geometry does not recompute the displayed field. Saved field results retain their original conditions, residuals, verification scope and optimization stop reasons; an iteration-limit candidate is not reported as optimization convergence.

The 18 cases include the 98-magnet ROI36/40 designs, cylindrical-magnet and earlier design families, and the D05 reference. Case definitions, selected-field result records, experiment settings, lightweight axis CSVs and allowlisted result images are kept together. See the [case index](../../../../catalog/session_20261109_magnet_gui/cases.json). These are read-only viewer dependencies, not new numerical results or complete solver workspaces.

## Safe reproduction

Never launch the GUI or run a writer inside this frozen snapshot. Copy the whole `NGsolve_fast` directory here to a new, uniquely named work folder first. Do not overlay the live `C:/dev/NGsolve_fast` folder or replace any existing project.

In that new copy:

1. Use an existing Python environment with NumPy and Netgen/Open CASCADE; set `MAGNET_GUI_PYTHON` if needed. Exact versions used for verification are in `archive_checks.json`.
2. From `gui/`, run `npm ci --ignore-scripts` to restore the pinned Three.js 0.187.0 dependency. `node_modules` is intentionally not in Git. This package restore needs network access; normal GUI use is local.
3. Start `gui/launch.ps1 -Port 8769` from PowerShell, choosing an unused port if another workspace is already running. The original launcher defaults to 8768 and rejects a different workspace on that port.
4. For lightweight checks in the work copy, run `python -B -m pytest tests -q -p no:cacheprovider` from `gui/`, then `node --test tests/frontend.test.js`. The optional `python -B validate_catalog.py` writes a new audit into that work copy.

The archive was tested in a temporary copy without reading original case data at runtime. Tests used a separate ephemeral HTTP port and temporary save directory. Browser/manual acceptance and screenshots are preserved prior evidence; they were not re-run for this Git archive. No FEM, optimization or new meshing was started.

## Exclusions

Dependencies, caches, live server logs, browser profiles, meshes, saved solution fields, NPZ/NPY/BREP binaries, large intermediates and credentials are excluded. The newly created sample under `gui/projects/` is an explicit frozen exception to the original GUI's runtime ignore rule. Source and specification files are not reformatted. The Git archive is not a full backup of the raw numerical runs. Older complete scientific code/selected evidence remain in the earlier dated snapshots and the local source folders.
