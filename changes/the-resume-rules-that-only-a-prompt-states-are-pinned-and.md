section: Fixed

- **The resume rules that only a prompt states are pinned, and the resume file is read.** Four rules had
  no test that would notice a rewording: Assemble acts on every resume-scan line without asking, Iterate
  takes the first unfinished task and does not redo a finished one, the caller of `resume-scan.py` must
  pass `--max-parallel` (without it the batch is not capped by the project's limit: now said plainly in the
  Assemble prompt, the config template and the script's docstring, and the script still does not read the
  config), and `ORCHESTRATOR-RESUME.md`. That file was written by Assemble and every report, and read only
  by Draft's widening check; Assemble's resume check (Phase 0e) now reads it too, after the scan, as data
  and for three things only: the queue order, the serialized groups and the `BLOCKED` reasons. Lanes write
  the file, so a lane's allowed paths and the merge conditions are never taken from it (they come from the
  handoff note, the persisted kickoff and `delivery.merge`); a difference prints one
  `RESUME-FILE-MISMATCH <lane-id> <field>` line, never the file's text, and the sources are used. A
  `BLOCKED` mark never releases or relaunches a lane, the ledgers decide, a missing or stale file is no
  error, and an existing file is never deleted or edited there. The retro persistence row and the CI-dispatch rule, which said "push" without a
  command, now name `scripts/push-branch.py`.
