# Local telemetry candidate

Requires the resource guard from the parent branch. This is a read-only local adapter, not an installed service or a kill switch. Bind a trusted in-process control reader returning (mode, available workers, monotonic control revision), then sample CPU, physical memory and a configured fixed local volume. Use a monotonic clock. Recheck the returned revision and resource policy under the actual scheduler's claim lock; a successful admission is not proof of process control. The caller must increment the revision for every control change, including PLAY -> STOP -> PLAY. Never accept control or telemetry from arbitrary network/Drive input.

Windows native sampling uses GetSystemTimes, GlobalMemoryStatusEx and GetDriveTypeW. Multi-group CPU systems and non-fixed volumes are rejected; native Windows execution still requires acceptance on an authorized Windows host. Unit tests use synthetic samples; no actual host is inspected by the test suite. No network, shell, credentials, dependencies, writes or process termination. No production rollout.

Reference: https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes
