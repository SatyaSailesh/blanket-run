# Tests required for implementation
Starter offline tests validate schema and sample shape, not running APIs or AWS. Run actual API contract comparison and browser integration as each slice lands.
- All 12 cases in MASTER_CODEX_PROMPT.md; 2 simultaneous requests for 30 from 50, concurrent demand on different centres, one available volunteer claimed twice, same idempotency key replay vs payload conflict, multiple allocations partial success/retry.
- Donation verify twice; pickup twice; completion twice; zero/negative qty; wrong owner and unapproved volunteer; population sum mismatch; no suitable capacity; cancelled after pickup; reservation expiry racing pickup; no backup; weather timeout and stale forecast; route failure with no valid cache.
- Verify centre physical=available+reserved, shelter committed + unallocated demand accounting, custody conservation and audit IDs after every mutation.
- User workflows on desktop and mobile, form errors, map legends, simulation indicator, auth expiry, 409 refresh/retry, offline/slow API.
- Reproducible performance benchmark with fixed seed, fair baseline and actual metrics; deploy smoke test from separate device. AWS transaction test must use real authorized DynamoDB environment or clearly label local emulator test.
