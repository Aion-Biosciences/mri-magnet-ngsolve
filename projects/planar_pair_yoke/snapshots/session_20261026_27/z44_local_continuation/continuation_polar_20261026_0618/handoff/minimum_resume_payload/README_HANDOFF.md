# EC2 handoff: fixed z44 mm stage-one homogeneity

Local numerical work is stopped. The owned execution returned exit_code1 after a controlled interrupt.
Latest complete checkpoint: polar continuation8 accepted iterations/9 completed evaluations; combined with SLSQP31 iterations/33 completed evaluations.
The next request began Newton iteration0 and was interrupted. It is not a completed result and is not in the resume state.
Latest RMS38808.43848674015ppm,mean51.848106730505144mT,center50.79159784417981mT.
Projected polar gradient infinity norm9.767356791329137e-5 exceeds the1e-6 target: NOT CONVERGED.
Saved nonlinear residual8.271620486749444e-15. All strengths3 to floating-point precision;disk violation1.33e-15 below1e-12 tolerance.
The best.sol/best.json pair was saved before interruption and verified byte-for-byte after process exit.

## Validation already completed / still required

Independent cold,refined mesh,and enlarged boundary validation was completed for the earlier projected candidate:
base RMS39000.567229,mean49.799957mT;
refined RMS39000.441123,mean49.800291mT;
expanded RMS38985.075886,mean49.816103mT.
The latest38808.438487 candidate has a converged same-mesh warm state and exact source bounds,
but has NOT yet received independent cold/refined/boundary validation. Redo those on the final EC2 candidate.
Original starting fixed-ROI RMS56284.347517ppm,mean97.186058mT,center96.328183mT.

## Unchanged physical specification

2D infinite-depth A80,outward15deg fixed20x20mm main magnets,12mm yoke and same-steel wedges.
42fixed3mm squares,21 LR source pairs. Right angle theta,left=-theta;Mx even,Mz odd.
21angles plus21strengths0..3 only. Bodies and positions do not move.
ROI center(0,44)mm relative to sample-facing central iron-yoke surface z0;
full-width10mm/full-thickness2mm ellipse,40000 uniform-area quadrature points.
Objective variance(|B|)/mean(|B|)^2;reported RMS/CVppm. No linear detrending,field floor,or point-stationarity constraints.
SameN40 recoil mur1.05,Hc969969A/m,Br1.279843943536T;virtual source multipliers do not imply manufacturableN40 grades.
Same ma2015PCHIP H(B),1.91T endpoint,vacuum_c1 high-field extension,0.05T transition.
Same full-domain p3H1,676060DOF,external halfwidth960mm,relative nonlinear tolerance2e-14.

## Transfer and execute in the existing EC2 environment

1. Copy minimum_resume_payload.zip to the user-authorized existing EC2 and extract into a NEW writable run directory.
   It contains source,config,base mesh,exact warm solution,original comparison solution,validation evidence,and hashes.
   No credentials/cloud clients are included. No cloud command has been run on Deer.
2. Check FILES_SHA256.json against extracted files. Use the already-installed NGSolve environment.
   Deer usedPython3.11.9/NGSolve6.2.2608;check the binary mesh/sol compatibility and676060DOF.
   If binary reuse fails,do not force it:use the same mesh to cold-evaluate the saved source vector.
3. Run python run_ec2.py --mode check-start --threads 1.
   This is a representative forward+42tangent-gradient check from the saved state.
   It excludes Python startup and result serialization but includesFES/ROI preparation.
4. Limited safe parallel comparison:one check-start with an existing benchmark-approved thread count,
   e.g.--threads8,then compareRMS,mean,gradient,residual andwall time to1thread.
   BLAS remains1;NGSolve uses explicitTaskManager. Do not run multiple heavy candidates concurrently.
   The wrapper is syntax/help tested on Deer;itsEC2 performance is NOT measured or guaranteed.
5. After successful reproduction,use python run_ec2.py --mode optimize --threads <verified_count>.
   L-BFGS-B restarts from the exact physical checkpoint;its internal limited-memory history is NOT restored.
   It usesboundedstrengths0..3,periodicangles,gtol1e-6,ftol1e-11,constantJ/J_original scaling.
   Default cap20additionaliterations and45minute evaluation-boundary guard;record actual stop reason.
   Create STOP_REQUESTED in the run directory for cooperative stop after the current evaluation.
   RUNNING.lock prevents accidental concurrent entry;do not remove a lock without confirming its owner exited.
6. At final candidate,run check-start --cold only as a resume-state check if needed;
   final-statevalidation uses:
   python run_ec2.py --mode validate --case base --threads <verified_count>
   Extract optional_validation_meshes.zip into the run directory,then--case refined and--case expanded sequentially.
   These solve fromzero withthe selected final parameters,not the initial resume source.
   Keep component/ppm residuals,ROI quadrature,steel high-field sampling andpeak memory.
7. code/plot_results.py and code/build_final_report.py are provided for saved-output plots/report;
   visually verify them and review cumulative-stage descriptions before delivery.

No OS/security/driver/install changes are required by this handoff.
Independent 1thread coldFP64 Deer verification remains possible with the same files.
The current source-sensitivity gradient is42linearRHS with1factorization,not1adjoint;do not claim adjoint-speed scaling.
Do not weaken residual tolerance or change material/ROI to obtain apparent speedup.
