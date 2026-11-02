# 2026-11-02: segmented outer magnets, ROI studies and catalog

Private archive for Aion-Biosciences/mri-magnet-ngsolve. Frozen evidence: never run writers inside this snapshot. Copy the required sources to a separate workspace and prepare unique runs.

## Start here

- [13-page Japanese design catalog](NGsolve_fast/catalog/outer20_segmented_20261102_v1/output/pdf/segmented_outer20_design_catalog.pdf)
- [Catalog comparison CSV](NGsolve_fast/catalog/outer20_segmented_20261102_v1/comparison.csv)
- [ROI32 calculation report](NGsolve_fast/runs/opt_outer3_slit_depth62_z32_20261102_v1/output/REPORT_ja.md)
- [Lower row -1 mm / ROI50 calculation report](NGsolve_fast/runs/opt_outer2_lower1_depth62_z50_20261102_v2/output/REPORT_ja.md)
- [Lower row -1 mm / ROI40 calculation report](NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/output/pdf/magnet_optimization_ROI40_report.pdf)
- [ROI40 illustrated PDF](NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/output/pdf/magnet_optimization_ROI40_report.pdf)
- [ROI50 center-axis plot](NGsolve_fast/artifacts/axis_z50_20261102_v1/center_axis_field_gradient.png)
- [ROI40 center-axis plot](NGsolve_fast/artifacts/axis_z40_20261102_v1/center_axis_field_gradient.png)

## Adopted status, not optimality certificates

ROI32: 30 iterations, iteration limit. ROI50: original v1 stopped at the CAD angle limit after 3 iterations; validated inward remeshed finite differences completed the missing sensitivity, and v2 continued for 27 iterations (30 total), ending at the iteration limit. ROI40: boundary sensitivity h/h2 mismatch 5.633% exceeded the unchanged 3% guard at iteration28; converged feasible evaluation153 was independently validated and adopted. No precision or physical constraints were relaxed. Existing prior slit ROI36 was already archived at e330e935; the catalog reuses its light evidence and figures for comparison, without duplicating its full run.

All three new adopted fields passed saved cold/p5/outer-boundary/ROI checks and geometric/contact checks. These are existing numerical validation results, not freshly rerun solves. New archive checks cover static angle reduction/geometry/ROI invariants, syntax, evidence consistency, content/size/privacy and exact staged bytes. The previous matrix-symmetry issue and ROI40 boundary-gradient stability issue remain unresolved; no certified optimum is claimed.

## Retention and reproducibility

Full meshes, potentials, large worker arrays, compiled binaries and repeated intermediate files remain in C:/dev/NGsolve_fast. SHA256, size and relative source location are indexed under repository catalog/session_20261102_segmented_outer20/source_inventory_*.json. Git is not a complete backup of raw data. General file cap is 2 MiB; explicitly requested final PDFs and compact catalog/axis plot NPZs are retained up to 10 MiB so the documents and figures remain reproducible. Restore omitted originals by their hashes before rerunning field extraction; plot-only regeneration uses the retained catalog arrays.

The original source manifests and reports are frozen provenance and can reference omitted local material. The archive preparation/payload index is authoritative for this Git snapshot. Original numerical source bytes are preserved; any Library identifier redactions in archival copies are listed in preparation.json. Credentials, Library transfer helpers/identities/receipts and upload bookkeeping are excluded. No new optimization, full-field solve, Space write, repository visibility change or unrelated disk/Fusion study is part of this commit.
