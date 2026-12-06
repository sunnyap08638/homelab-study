# Clio automatic repairs

Authorized by Sunny on December 5, 2026. This is a separate Ubuntu repair worker,
not an extra clipping/upload schedule and not the unrelated Kairos repair agent.
The existing diagnostic chat remains a read-only inbox. Its observer also sends
repair outcomes into the same **Clio error reports** chat.

`clio-repair.timer` checks delivered and pending Clio diagnostic events every five
minutes. Explicitly enable it with private `~/.local/state/clio-repair/config.json`:

```json
{"enabled": true, "since": 0}
```

Use an actual activation cutoff (the first activation covers the last 24 hours),
not zero. The private `state.json`, `triage/` and `runs/` hold report IDs, diagnoses,
source branches, test logs and deployment/rollback receipts. They never enter Git.
There is one process lock, at most three distinct error families per diagnosis,
30 minutes between new model dispatches, and no repeated diagnosis of the same
failure family against the same source commit. Repair-result reports cannot
feed back into the repair queue. An interrupted run is preserved and quarantined,
not replayed. New unrelated work can continue. Disable the timer or set enabled
false to stop future repairs; an already-running operation completes or rolls back.

## What can happen automatically

1. Known login/age/permission blocks are marked needs-user-action; quota and
   provider availability are external; normal language/quality rejections stay
   rejected. Other diagnostics receive a bounded Codex investigation.
2. Codex edits an isolated Clio source worktree using workspace-write, ordinary
   on-request approvals, no user plugins, and no approval/sandbox bypass flags.
   It can propose code and synthetic tests; it cannot deploy, post, send mail,
   obtain cookies, change accounts, modify quota or replay old jobs.
3. The controller verifies the permitted method-body boundary. Existing tests,
   validators, module-level constants/prompts, signatures, publication/auth/
   permission/approval/receipt code and scheduler settings cannot be changed by
   this worker. Out-of-bound fixes remain needs-attention, never silently expanded.
4. New regression tests must assert-fail against the old code, then pass against
   the patch alongside the existing protection suites. Tests use disposable
   networkless read-only containers, no production data, one CPU, 768 MiB RAM,
   1 GiB RAM+swap and bounded temporary storage. Resource pressure defers work.
5. The controller waits for an idle media/upload window and holds Clio's shared
   daily-preparation lock. It checks live/source bytes against the tested base,
   preserves images/resource bounds and code backups, builds from each exact
   current runtime, atomically updates future fleet subprocesses, and recreates
   only the main service. Running live captures are never restarted. Divergent
   fleet implementations require review, not an overwrite.
6. A successful deployment requires matching installed hashes and a healthy
   loopback endpoint. Verified source and synthetic tests are pushed to a private
   repair branch and the shared homelab-sync branch, never force-pushed. Concurrent
   edits or Git errors stop/rollback the deployment and preserve the patch.
   Failure before completion restores code and image tags under the guard.

`fixed_verified` means a reproducible code defect passed its regression and
protection checks and the deployed hashes/health were verified. It is not proof
that a failed video was retried, a clip was published or an external service was
repaired. Normal native workers continue with their existing fresh-source,
Pause, quota, deduplication, permission, approval and publication controls.

## Limits and operation

The allowed modules/methods are deliberately explicit in `clio_repair.py:ALLOW`.
Higher-risk changes (publishing, auth, permission, scheduling, policy, validator,
new dependency, infrastructure or a distinct fleet implementation) are reported
for review. No secrets are copied into repair prompts. Reports and bounded
runtime logs remain untrusted data. Model-generated output is not a deployment
receipt; the controller independently tests, compares and checks deployment.

Install the supplied user service/timer with systemctl --user. No sudo or public
listener is required. Inspect:

```sh
systemctl --user status clio-repair.timer clio-repair.service
cat ~/.local/state/clio-repair/health.json
python3 ~/codex-workspace/projects/homelab/scripts/clio_repair.py --dry-run
```

Run `python3 scripts/test_clio_repair.py` and existing error-report tests before
rollout. Verify a real initial diagnostic run and its visible result, without
injecting a production fault or replaying a failed publication.
