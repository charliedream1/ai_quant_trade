# Workspace Access and Experiment Scope

Date 2026-11-28 (UTC+08:00).

## Workspace sign-in

Use the existing access middleware for the dedicated sign-in page. Browser
visits to the protected workspace enter the configured token sign-in flow.
The workspace header offers sign-in in local mode and sign-out in token mode.
Local mode continues to apply its loopback access policy. The browser page
uses the current configured access credential, cookie lifetime, and origin
checks. REST and CLI callers receive the existing authentication responses.

## Tenant architecture

The current deployment shares one administrative identity, SQLite database,
and data directory. Task leases and bounded workers currently limit work by
task category across processes. Several browsers can share this deployment
under one administrator's authority.

For distinct organizations, independent application processes, databases,
directories, and provider credentials form an immediate deployment boundary.
Each instance retains its own task admission and process limits.

The isolated deployment assigns each tenant its own Docker Compose project,
loopback port, named application data volume, private credential directory,
and browser session namespace. CPU, memory, and process limits apply per
container. A tenant-wide ceiling for active work is acquired within the same
SQLite transaction as task lease admission. Scheduler leadership and other
infrastructure leases have their own controls. Deployments own capacity planning
across containers on the same Docker host.

A shared multi-tenant service should derive tenant membership from authenticated
user sessions. Scope users, roles, runs, files, caches, model credentials, and
audit events to that tenant. PostgreSQL row-level security provides a second
check for tenant-owned rows. Tenant context should be transaction-scoped in
pooled connections. A dedicated tenant-aware storage layer must authorize
artifacts, private datasets, and cached results.

Queue long-running Qlib, strategy, and model tasks separately from interactive
HTTP requests. Use per-tenant admission limits and fair dispatch beneath a
global capacity ceiling. Assign CPU, memory, and provider-rate budgets per
worker class. Persist idempotency, leases, cancellation, retry limits, and job
state with the tenant and user identity. Test mixed tenant loads, long jobs,
retries, quota exhaustion, and queue recovery. Measure interactive tail latency,
queue wait time, and resource use before selecting deployment capacity.

[SQLite WAL concurrency](https://www.sqlite.org/wal.html) · [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

## Experiment scope

Qlib lists the market region and actual instrument pools available for each
registered dataset. Show the calendar coverage, offer editable suggested
training, validation, and test ranges, and validate ordering and coverage.
The independent portfolio backtest reuses the selected training run's saved
out-of-sample predictions. Its evaluation dates must stay within that run's
prediction scope.

The graphical workshop places the market, named pool or manual symbols, and
evaluation dates next to the execution action. A segmented comparison selects
one of the declared ordered periods for each run and records the chosen period
with the run. Training remains available through Qlib for model experiments.
Existing configurations, frozen versions, and older API callers continue to
use their documented execution entry points.

[Qlib dataset segmentation](https://qlib.readthedocs.io/en/latest/component/data.html)

Windows acceptance used two native Python application processes with separate
data directories and environment files. The processes accepted their own
tokens, rejected the other tenant's token, and created private resource pools.
One active lease consumed the research tenant's task quota while the execution
tenant still admitted a task. Both processes were terminated and their ports
were released. Docker Compose validation also passed. Docker Desktop was
starting during this run, so image startup remains a separate container check.
