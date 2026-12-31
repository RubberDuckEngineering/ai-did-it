section: Added

- **Lanes resume on their own after a restart.** A reboot or crash used to leave lanes half-done
  until someone noticed. Assemble now starts every run by reading each lane's ledger with the new
  `scripts/resume-scan.py` (Phase 0e), before it claims any new item. A link that started and never
  finished is relaunched from its existing prompt file. A link that finished whose next link never
  began is started exactly once. Lanes come back `lanes.resume_batch_size` at a time (new setting,
  default 2, never above `lanes.max_parallel`), and the next batch starts when every link of the
  previous one has written its own `START` entry. A link cut off twice in a row is not retried: Assemble
  records `ASKED` and tells the human. The report and the resume file name every lane resumed and what
  was redone. The ledger gains four defined entry lines (`START`, `FINISH`, `SPAWNED`, `ASKED`) in the
  lane contract. A link counts as still running only if its `SPAWNED` entry carries the current
  boot's marker (`resume-scan.py --boot-id`) and its pid is alive, because after a reboot the old pid
  can belong to an unrelated process; the liveness check uses a real probe on each OS, not signal 0
  on Windows. The batch size and the 10-minute wait are starting values, not measurements.
