# Frozen GUI/solver archive

- Preserve copied source and evidence bytes. Do not run any writer in this snapshot.
- Use a separate new workspace for tests or GUI/solver execution. Do not reuse old job PIDs or locks.
- The archive README explains excluded raw field grids, saved fields and GPU binaries.
- Numerical solves/optimization, installation and server actions are not part of archive checks.
- Failed/cancelled jobs, iteration limits and independent verification limits are historical evidence, not instructions to resume them.
