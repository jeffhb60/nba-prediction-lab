# Monitoring and troubleshooting

| Symptom | Safe response |
| --- | --- |
| Windows git apply pauses or directory deletion fails | Close PyCharm and Explorer handles. Check git status and git apply --reverse --check before retrying. Do not discard local files or blindly reapply. |
| Windows CI short-path mismatch (RUNNER~1 vs runneradmin) | Normalize the checkout root before relative path calculation; linked descendants remain forbidden. No artifact checksums or training code need changes. |
| pytest WinError 6 in tuning progress output | Unified runner uses --capture=sys, also configured for direct pytest. Do not change checksummed tuning source just for stdout capture. |
| Optional tests skipped | In a fresh or confirmed compatible test environment install missing requirements; full acceptance expects no offline skips. Do not sync over original model versions. |
| Missing input/dependency | Use notebook dry run and verify existing prerequisites. Never auto-retrain or refresh a protected partition. |
| Cache invalidated after source/config or registry update | Expected conservative invalidation; use models verify/artifacts verify instead of rerunning notebooks just to refresh receipts. |
| Lock exists | Check whether an execution is still active. Only remove a stale lock after confirming the writer has stopped. Keep incomplete journals and archives. |
| Registry/model/checksum or source lineage mismatch | Stop; preserve original bytes and receipts, inspect known environment and original backup. Never rewrite checksums to hide changes. |
| Archive verification or restore conflict | Stop; preserve conflicting copies, restore only missing verified files, do not overwrite. |
| Reproduce FAIL or missing/ambiguous run | Read the private report/state; compare semantics and environment. Do not widen tolerances or delete historical runs. An interrupted clean rebuild requires a new isolated checkout. |
| HTTP 401 | Check private Hub API key. |
| HTTP 429 | Wait at least a minute; do not repeatedly retry immediately. |
| HTTP 503 or TLS error | Check Docker reader availability, trusted certificate and configured local CA. Never disable certificate validation. |
| Monitoring INVESTIGATE or drift flags | Human review only, retain original reports. Do not promote, retrain, or treat a replay as prospective prediction. |

See [monitoring](monitoring.md), [production](production.md),
[artifact recovery](artifacts.md), and [installation](../development/installation.md).
