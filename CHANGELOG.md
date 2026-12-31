# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- **A lane event can be written and a lane's log can be peeked at without trusting it.** The new
  `scripts/emit-lane-event.py` composes one event in the lane event format (`ts`, `lane`, `link`, `status`,
  `exit`, `ref`), checks it with `filter-lane-events.py`'s own `check_line` so there is one source of truth,
  and appends it; an invalid field exits 2, writes nothing and names only the rule broken. The new
  `scripts/peek-lane.py --log <file> [-n N]` prints the last N lines (1 to 200) of a lane's log between
  `<untrusted-worker-output>` tags. The log cannot forge the wrapper: every `<` and `>` (and the look-alike
  brackets on a short list), the backslash, and every invisible or format character (by Unicode category:
  control, format, tag, zero-width, unassigned, private use, surrogate, separators and every space but the
  plain one) become visible escapes, long lines are cut, and only the last 1 MiB is read. The escapes mark the text as untrusted; they
  do not make the words safe to follow. Left for later: the summary of a lane's state changes, the push to a
  phone, staying idle while lanes are quiet, and the call to the writer from `spawn-lane`.
- **An incident record that a lane cannot touch.** The new `scripts/record-incident.py` appends one line per
  incident to an append-only log kept outside the lane's own folder: time, lane, model alias, link, layer,
  rule, severity (`critical`, `warning` or `info`) and an evidence path, each checked against a fixed ASCII
  pattern and written through the shared `safe_field`. A field that breaks its rule, a log inside the lane
  folder (links and `..` followed) or a log that cannot be written exits 2 and writes nothing, and no input
  is ever echoed. A `critical` record prints one fixed line a caller can act on. The lane event filter's new
  `--incident-log <file>` appends one `warning` record when a burst of dropped lines is detected. This is
  the first slice: the record. Detecting or blocking connections, bait files, stopping a lane, hooks, an
  alert to a person, the weekly per-model report and keeping a model with a critical incident out of the
  defaults are still to come.
- **A filter keeps only well-formed lane events.** Worker output is evidence, not instructions, so the lane
  event stream has no free-text field: one JSON object per line with exactly the keys `ts`, `lane`, `link`,
  `status`, `exit` and `ref`, each checked against a fixed pattern. The new `scripts/filter-lane-events.py`
  reads lines on stdin, passes each valid one through unchanged and at once, and drops the rest without ever
  echoing a dropped line, or any part of it: stderr names only the line's number and the rule it broke.
  It ends with one count line, `--burst N` prints a distinct `BURST` line and exits 3 when more than N lines
  were dropped, and `--log` appends a ledger-style line. A valid line passes byte for byte, so JSON
  whitespace between its tokens (a carriage return, say) passes with it: by design and safe, and the lane
  contract now says what a reader must not assume (parse the line as JSON, use the parsed values, and escape
  what it shows). This is the first slice: the lane-event format and
  its filter. A writer of these events, the filter in front of a Monitor, and the policy and settings for
  instructions inside a report and for web search are still to come.
- **Every story enters Draft with the right agentic plays already surfaced.** A new shared discipline, the
  Pattern Primer (`shared/disciplines/pattern-primer.md`, with an index and 22 plays beside it), reads a
  story once at planning time, raises the risk signals the story gives evidence for, and hands back at most
  three plays, or `unmatched`, which is a valid answer. Draft runs it once (Phase 1) and lands each play's
  Before bullets in the spec's Notes; Investigate adds the After bullets to its review checklist; Tidy
  records the lesson when a During signal fired. The handoff is checked by a new contract,
  `contracts/pattern-primer.json`, named `pattern-primer` with `version` 1 (the dotted name `pattern-primer.v1`
  does not fit the validator's contract-name pattern, which is not widened). To check it the validator
  gained list limits, item and field rules and rules between fields; the panel verdict's checks are
  unchanged. A config switch to run the primer yourself or delegate it is not built.
- **A handoff can be checked against a versioned contract, evidence included.** The new
  `scripts/validate-handoff.py --contract panel-verdict <handoff.json>` checks a panel member's verdict
  against `contracts/panel-verdict.json` (version 1): the shape, with `unknown` a valid verdict and
  confidence instead of a forced guess, and the evidence it cites, confirmed by the script and not by a
  model. A cited file must exist under `--root`, a cited test must be defined by that name (the file is
  read with `ast` and never run), and a cited quote must appear in the file once runs of space, tab, CR and
  LF are collapsed (any other separator, such as U+2028 or a no-break space, stays a character), with case
  and typography still matching. Errors print one per line as `<field path>: <reason>`; the exit
  code is 0 valid, 1 invalid, 2 usage; each check logs one line with the contract's name and version. A
  handoff is a worker's text, so a key, a value, a path or a test name is never echoed as written: every
  character that hides, forges a line or passes for a tag is shown as `\xNN`, `\uNNNN` or `\UNNNNNNNN`,
  so an error is always one line of visible text (the checks themselves are unchanged). This is the first
  slice: the retry limit and the "needs you" event, other contracts and evidence kinds, and
  scoring failure rates from the log are still to come.
- **A floor lane link holds no credentials.** The environment of a child that `spawn-lane.sh` or
  `spawn-lane.ps1` starts for a `floor` station (`station_executors.<station>: floor`) is now built from an
  allowlist instead of inherited: the OS basics the lane-runner guide justifies one by one (`PATH`, `HOME`,
  `USERPROFILE`, `TEMP`, `TMP`, `TMPDIR`, `LANG`, `TZ`, `SystemRoot`, `ComSpec`, `PATHEXT`, `windir`), every
  `LC_*` and `AIDIDIT_*` variable, and what the config gives the station's alias. Every other variable of
  the caller, so any token, key or agent socket, is dropped. A dry run adds
  `DRY-RUN-DROPPED: <NAME>,<NAME>` (names only, sorted, never a value). A `model_env` entry of a floor alias
  whose name is a credential (`*_TOKEN`, `*_KEY`, `*_SECRET`, `*_PASSWORD`, `SSH_AUTH_SOCK`, `GIT_ASKPASS`)
  is rejected when the config loads, except the one variable a local alias names in the new
  `model_env_auth.<alias>` key (never a forge, agent or provider credential). Links that are not floor
  stations inherit the environment as before. This is an allowlist, not a network seal or an isolation of
  the child: a floor child can still read any file the operating system lets it read. Left for later:
  committing locally and handing off without a network, the caller's own push, pull request and board
  update, and the panel citations and package restore.
- **A fresh box finds the stories a lost box left on the remote.** A lost box takes its lane ledgers,
  prompt files and handoff notes with it, so the replacement's resume check printed nothing and a person
  had to remember every story in flight. Assemble's new Phase 0f runs the new `scripts/rebuild-lanes.py`:
  it reads the remote's branches and lists each one as a lane (unfinished `tasks.md`, a board item that is
  not Done, no open or merged pull request), one that already has a PR, a crash branch, a finished branch
  with no PR, or one it cannot place, and says why. With `rebuild:yes` in Assemble's input it also
  recreates each lane's minimum state under `.specify/aididit/lanes/`: a `REBUILT` ledger entry (the
  branch, its commit, when, and the task to resume at; no `START` or `FINISH` is invented) and a minimal
  handoff note, and the resume scan then prints `NEXT <lane> iterate`. The resume scan reads the new
  `REBUILT` kind; everything else it does is unchanged and now pinned by tests. The script never pushes,
  deletes or renames anything on the remote, runs no `gh` (the pull-request list comes in as a file, and a
  list as long as its limit counts as unknown), and writes only lane folders. A rebuilt lane's allowed
  paths are empty until a person fills them in.

### Security

- **A hidden character inside a name hid a denylist term from the identity check.** The commit identity
  check (`tools/check_commit_identity.py`) compared an author or committer name or email with the private
  term list after case folding only, so a term spelled with a zero-width space inside it, or in fullwidth,
  circled or similar letters, was not found. It now refuses, with the failing exit code and one fixed line
  for each record (`commit identity holds a hidden character: record N`, nothing of the commit echoed), any
  identity that holds a hidden or format character: a zero-width or tag character, a soft hyphen, a
  variation selector, a Hangul filler, a space other than the plain one, a line or paragraph separator, or
  a control other than a tab. Ordinary accented, CJK and Hangul names pass as before. The identity and each
  term are also compared after NFKC and casefold, so the look-alikes are found.
- **A hidden character inside a term hid it from the private-denylist test.** `tests/test_no_pii.py`
  compared file text with lower-casing only, so a term with a zero-width space, a soft hyphen or tag
  characters inside it, or spelled in fullwidth letters, was not found in a file. A file is now read as a
  person sees it: the hidden characters are removed, then the text is folded (NFKC and casefold, the
  identity check's own `has_hidden_character` and `fold`, imported), and every denylist line goes through
  the same two steps. A file is not refused for holding a hidden character, because an emoji sequence
  joins its parts with U+200D and a variation selector is legitimate in a doc. Line breaks, the tab and the
  plain space stay as they are (so a term never matches across a break), a line or paragraph separator
  becomes a newline and any other space becomes a plain space. A failure now names the file and the
  denylist line number only, never the term or the text around it.
- **The citation verifier printed `<` and `>`, and the commit checks crashed on a line separator.**
  `verify-quote.py` shows the quote, the control and every error text as JSON strings, which already
  escape control characters, DEL and everything outside ASCII but left `<` and `>`: a quote of
  `</untrusted-worker-output>` closed a wrapper in the output a model reads. They are now written
  as the JSON escapes for them, backslash and u003c, backslash and u003e (still JSON, the same string to a
  JSON reader). The two commit checks (`check_commit_identity`
  and `check_commit_timezone`) read `git log` with `str.splitlines`, so a name or an email holding U+2028 cut
  a record in two and the check crashed with a traceback; they now split on the line feed only, still check
  the name, and refuse a record that does not hold the expected fields with a fixed line that names its
  number and nothing of the commit (the failing exit code).
- **The crash set-aside printed file and branch names as it found them.** `set-aside.py` listed the changed
  files of a crashed lane, the branch HEAD was on and the branch names its ledger holds without any escape,
  so a file named with a newline and `STOP forged-reason` forged a stop line, and tag characters or a bidi
  override reached whoever reads it (often a model). Every such name is now shown through the same
  escape as the other lane scripts, and git is still given the real name. A ledger entry's `key=value` fields
  are read from the start of its line only, so a `branch=...` in free text no longer supplies a field, and
  git's output is read as bytes, so a file name that is not UTF-8 no longer crashes the stop and a carriage
  return in one is no longer turned into a line feed.
- **A line break a viewer hides could turn one line of config or ledger into two.** The push config and the
  ledgers, task lists and items file the lane scripts read were split with `str.splitlines`, which also ends
  a line at U+2028, U+2029, U+0085, a vertical tab, a form feed, U+001C to U+001E and a lone carriage return
  (and `read_text` turns a lone CR into a line feed first). A setting written behind one of them in what a
  person sees as one comment line was live: `allow_ungated: true` switched the push gate off, and a free-text
  ledger line followed by a `FINISH` entry made a cut-off link look finished. A push config that holds any
  line break but LF or CRLF is now malformed and halts the push (the message names none of the config); the
  ledger, `tasks.md` and the items file are split on the line feed only, so such a line stays one line. A
  source search in the tests fails on `splitlines(` outside a short, reviewed list.
- **A remote branch name, shown by the lane rebuild, could hide or forge text.** `rebuild-lanes.py` printed
  each remote branch name as it came, and git accepts a name holding the Unicode tag characters, a bidi
  override, `<` and `>`, a line separator or a variation selector: anyone who can push could put hidden
  text in front of a reader, and a reader may be a model. Every name the three scripts print that someone
  else chose (a remote branch, an item ref, a lane folder, a refused branch) is now shown through one
  escape: every character that hides, forges a line or passes for a tag becomes `\xNN`, `\uNNNN` or
  `\UNNNNNNNN`, a name is cut at 500 characters, and git is still asked for the real name. A branch name
  holding U+2028 could also be read as two branches, one of them forged; the list now splits on the
  newline only.
- **Deliver ended its retro with a bare `git push`, which skipped every push rule.** The Deliver stage
  committed its retro and then told the agent to run `git push` itself, so that push ran no project gate,
  was not refused when no gate was set and the project had not opted out (`push.allow_ungated`), had no
  timeout and recorded nothing in the lane ledger. It now runs the command Iterate runs after every task,
  `scripts/push-branch.py --ledger <lane ledger> --strict`, and stops the way Iterate does: a rejected or
  refused push asks the human, a failed gate or no gate set is a hard halt, and a push that fails even
  transiently stops the stage, because the retro cannot ride the PR unpushed. The one-line commit that
  makes required checks attach after a merge of the default branch is pushed the same way. A new test
  searches every Markdown prompt in the pack for `git push` in any shape (a fence, a table cell, inline
  code, options between the words, a line continuation) and for a force flag or a `+` refspec on a push
  line, with one reviewed exception, so a bare push cannot come back.
- **The lane spawn scripts printed config and prompt text as they found it, and the two shells disagreed.**
  `spawn-lane.sh` and `spawn-lane.ps1` showed an unreadable config line, a model alias, every value of the
  model map (`DRY-RUN-ENV`) and the prompt of a dry run without any escape, so tag characters, a bidi
  override or a forged line reached whoever reads the output, often a model. All of it is now shown as
  plain ASCII through one rule, written by hand in bash and by code point in PowerShell and pinned by one
  table of rows that both shells must answer with the same bytes: printable ASCII passes except `<`, `>`
  and the backslash, and every other character is `\xNN`, `\uNNNN` or `\UNNNNNNNN`. Only the display is
  escaped; the child gets the real values. PowerShell compared with `-ceq`, `-ccontains` and `-clike`, which
  compare as the culture does and ignore a tag or zero-width character, so `floor` plus one was `floor`;
  every comparison is now ordinal. PowerShell also split a config at a lone CR where bash did not: a config
  with any line break but LF or CRLF is now malformed in both, with a fixed message that echoes none of it.
- **A branch name could forge a ledger line.** `push-branch.py` wrote its `--branch` value into the lane
  ledger as given, so a name holding a newline and a `FINISH` entry added a second, forged line, and a
  forged `FINISH` makes the resume scan read a crashed link as finished. No caller in the pack passes
  untrusted text there (`set-aside.py` passes a name it built, Iterate passes none), but the ledger is the
  file the crash recovery trusts. Every value a script writes into a ledger entry now goes through one
  function that keeps only `A-Z a-z 0-9 . _ / + : @ -` and cuts it to 100 characters; `set-aside.py` uses
  the same function, and a control character in a branch name is refused before any git command runs.

### Fixed

- **`rebuild-lanes.py` and `resume-scan.py` survive any one failure.** Only `git fetch` was guarded against a
  timeout in `rebuild-lanes.py`, so any later git call that did not answer raised `TimeoutExpired` out of the
  run with a traceback. Every git call now goes through one wrapper: a call for one branch (`diff`, `show`, the
  commit lookup) prints `SKIPPED <branch> call=<name> [lane=<id>] reason=git-timeout`, the branch is left
  alone, the others are listed and rebuilt, and the exit code is 1; a call no listing can start without
  (`rev-parse`, `for-each-ref`) prints `STOP git-timeout call=<name>` and exits 3 with nothing listed or
  written. The call is a fixed word, never an argument. In `resume-scan.py` only a ledger that was not UTF-8
  was reported: a ledger that is a folder, has no read permission, is a link that loops or fails to read for
  any other reason (`OSError`) now prints `UNREADABLE <lane> ledger.md reason=<ExceptionClass>`, the class name
  only (never what the exception said, which can hold a path or part of the file), and the scan goes on with
  the other lanes. The exit codes are the ones the docs already state.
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
- **The bash floor kept none of the Windows variables on Git for Windows.** Git for Windows' bash presents
  `SystemRoot`, `ComSpec` and `windir` in upper case (`SYSTEMROOT`, `COMSPEC`, `WINDIR`), and
  `spawn-lane.sh` compared the allowlist exactly, so a floor child started by it lost all three, and a
  Windows process cannot start without `SystemRoot`. The script now matches those three names, and only
  those, without regard to case and passes each on under the spelling it arrived in. Every other name keeps
  its exact, case-sensitive match (`path`, `home`, `lang` and `tz` in lower case are still dropped), the
  dry run no longer lists a kept name and still lists a dropped one, and the allowlist itself is unchanged.
- **A refused push now records the real branch name.** A push refused because the branch is the default
  branch, or has a bad name, was recorded as `branch=HEAD`. It now records the name (`HEAD` stays only for a
  detached HEAD, which has none).
- **One escape for the worker text a pack script prints.** `peek-lane.py` and `validate-handoff.py` each kept
  a hand-written copy of the escape in `push-branch.py` (control, format, unassigned, private use, surrogate,
  line and paragraph separators, every space but the plain one, `<`, `>`, backslash, the angle-bracket
  look-alikes and the characters that draw nothing), and the copies had drifted: `peek-lane.py` did not
  escape U+180F, the last Mongolian free variation selector. Both now load the one `neutralise` from
  `push-branch.py`, as `set-aside.py`, `resume-scan.py` and `rebuild-lanes.py` already did, so the rule is
  written once. The only character newly escaped anywhere is U+180F in `peek-lane.py`; every other output is
  byte for byte what it was. One table (`tests/pack/test_shared_escape.py`) runs every escaped class over all
  six scripts, and a guard (`tests/pack/test_shared_escape_guard.py`) fails when a script keeps a copy of its
  own, drops its calls to the helper, or is added without saying whether it prints worker text.

### Added

- **A push gate can carry its own name.** A gate in `push.gates` may be written as
  `{"name": "secret-scan", "argv": ["python", "scripts/scan.py"]}` next to the plain argument list, and the
  ledger records it under that name instead of `gate=python`. A plain list keeps the label it had.

### Added

- **Iterate checks the tree when it starts.** Run by hand, Iterate used to start on a tree with uncommitted
  changes and carry them into the next task commit without telling anyone, so crash leftovers, or a
  person's unrelated edits, ended up in a task commit. Step 0 of Iterate now runs `scripts/set-aside.py`
  first, before the `START` entry and before the first push. A clean tree changes nothing. With a crash
  on record the leftovers are set aside and Iterate starts clean. With no crash on record it stops and
  asks, and `set-aside.py` now lists the changed paths with git's status codes on every stop it makes on
  a dirty tree (never a file's contents) instead of only the reason. The lane contract names the one
  exception to "`START` is the first action": a `START` written before the check would make the crash it
  looks for read as cut off twice.

### Added

- **Lanes set aside a crash's leftovers and carry on.** A crash can leave half-written files in a lane's
  worktree, and any uncommitted change used to stop the lane for a human. When the resume check prints
  `RESUME`, Assemble now runs the new `scripts/set-aside.py` first. With a crash on record and every
  change a plain file inside the lane's allowed areas, it commits them on a branch
  `crash/<lane>/<utc>`, leaves the lane's tree clean on its own branch, and the relaunched link redoes
  only the task that was in progress. No `git clean`, `reset`, `stash` or checkout runs, and ignored
  files are never touched. It stops and asks, moving nothing, for a dirty tree with no crash on record,
  any change outside the areas (a mixed tree included), a symlink or submodule, a merge, rebase,
  cherry-pick or bisect in progress, a stale index lock, a wrong or detached HEAD, or a crash branch
  name that already exists. The crash branch is pushed only through `push-branch.py` and its gates
  (which gained `--base`, so a gate sees only the leftover commit); if a gate fails, or none is
  configured, nothing is pushed and the lane stops. An unreachable remote is recorded and retried at
  each per-task push, and every report says "local only, not yet saved off the box" until it is
  pushed. The lane contract now defines how allowed paths are written and matched, and the
  `SETASIDE` and `SETASIDESTOP` ledger entries. The guide says how to read a crash branch and what
  `crash/*` pushes cost in CI.

### Added

- **Iterate saves each finished task off the machine.** Iterate used to push once, at the end (Phase 3),
  so a lost disk lost every committed task, and Draft's spec, plan and tasks too, because nothing before
  Iterate pushed. It now pushes once before the first task and after every task's commit, through the new
  `scripts/push-branch.py`. The script pushes the current branch by name and never anything else: no
  force, no merge, no default branch, no detached HEAD. An unreachable remote is recorded in the lane
  ledger (`PUSHFAIL`) and the lane carries on, because the next push carries every unpushed commit; a
  diverged remote stops the lane and asks. New settings `push.gates`, `push.allow_ungated` and
  `push.gate_timeout_seconds`: the push runs the project's gates first, as argument lists with a
  timeout, and with no gate configured it refuses to push until the project sets one or opts out. On a
  fresh clone Iterate's Step 0 finds the lane's branch on the remote and `scripts/resume-point.py`
  names the first unfinished task from the `[X]` boxes, so a lost machine costs at most one task. The
  guide explains how to work out what a pre-PR push costs in CI minutes. The push has its own timeout
  (`--push-timeout`, 300 s) and every other git call has 30 s, so a stalled network or an SSH prompt
  cannot hold the lane: a push that times out is recorded as transient, any other git call that does
  not answer halts. Git runs with English messages and, unless the caller has chosen how to run ssh,
  with ssh in batch mode. Each gate is told what is about to leave the machine (`AIDIDIT_PUSH_RANGE`,
  and `{range}` in its arguments), so a scanner can check only those commits.

### Added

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

## [0.2.4] - 2026-11-12

### Fixed

- **Diagrams draw at full size on GitHub.** GitHub shrinks a diagram wider than the page column to
  fit, text and all. On a 1280 px screen 21 of the 34 diagrams were drawn small, the README's at 39%
  and the smallest at 33%. Every diagram now fits the 838 px column, so none is shrunk: long chains
  run top to bottom, wide fans split onto two rows, the Ideate flow in the stage guide is two
  diagrams, and the house init line trims the padding to 8 px. Phones still shrink most diagrams,
  but the smallest is now drawn at 42% instead of 13%, and the README's at 92% instead of 16%.

### Added

- **A width check for diagrams.** `tests/test_diagrams.py` draws every diagram in Edge with the
  Mermaid build and settings GitHub's viewer uses (12.2.0) and fails one wider than the column. It
  needs the new `diagrams` dependency group; CI runs it on the Windows, Python 3.13 leg and refuses
  to skip it there.

## [0.2.3] - 2026-11-11

### Added

- **Security scans.** A new `security` workflow runs gitleaks over every commit for secrets and
  Trivy over `uv.lock` for dependencies with a HIGH or CRITICAL CVE. It runs on each pull request,
  each push to `main` and weekly, and `main` and the weekly run publish results to the Security tab.
  Both scanners are pinned and checksum-verified before they run.
- **Dependabot.** Weekly grouped updates for the GitHub Actions and the `uv` dependencies.
- **Release zips carry build provenance.** The release workflow attests each zip before it
  publishes the release, so `gh attestation verify aididit-vX.Y.Z.zip --repo
  RubberDuckEngineering/ai-did-it` proves which workflow and commit built it. Its token now has no
  default permissions; the job alone gets `contents`, `id-token` and `attestations` write.
- **The README names the Spec Kit catalog listing.** `specify extension search aididit` finds the
  pack. The community catalog is for discovery only, so installing still uses `--from`.

### Changed

- **The lockfile resolves Spec Kit 1.3.2.** CI and a source checkout now run `specify-cli` 1.3.2
  (was 1.3.0); the supported range, `>=1.3.0,<2`, is unchanged.

## [0.2.2] - 2026-11-10

### Fixed

- **Links name the renamed repository.** The repository is now `RubberDuckEngineering/ai-did-it`.
  The package metadata, the extension manifest the Spec Kit catalog reads, the README and the issue
  template still used the old name, which works only while GitHub's redirect lasts. A test now
  reads every tracked file for links into the organisation.

## [0.2.1] - 2026-11-10

### Fixed

- **A Spec Kit install gets a board too.** `specify extension add`, the route the Spec Kit catalog
  uses, never seeded `.specify/aididit/board.md`, and only `aididit install` did. The markdown board
  provider now has a Step 0, like the github and jira providers: it copies the starter board when
  none is there and never overwrites one that is. The README describes both install routes.
- **The starter board's demo item is `AID-0`.** It was `AID-1`, the id a user's first item should
  get, so a lookup for a real `AID-1` could find the demo. The next-id rule is unchanged, and a
  user's first item is now `AID-1`.

### Added

- **A time-zone check.** `tools/check_commit_timezone.py` fails when a commit made as the project
  (author or committer `admin@rubberduckengineering.com`) is dated with any offset but `+0000`, and
  CI runs it on every push and pull request. A hit names the commit and which date, never the
  offset. Contributors committing as themselves keep their own offset.

### Changed

- **CI checks each push over the commits it pushed.** The identity and time-zone checks used to
  read all of `HEAD` on a push to `main`, so one accepted commit turned every later push red.
  `tools/commit_range.py` now reads the range from the GitHub event: a pull request's base to its
  head, or a push's commit before to its commit after (everything reachable when the push creates
  the branch).
- **GitHub handles are not personal data here.** CONTRIBUTING now says handles and GitHub's
  noreply commit addresses are fine, since every contribution shows them, while real names never
  are. The private denylist holds real names and private terms, not handles.
- **Maintainers may merge with GitHub's button.** The merge commit carries the merging account's
  profile name, which maintainers accept for their own merges; merging locally with
  `git merge --ff-only` remains the way to keep a name out of history.
- **CI actions run on Node 24 and are pinned to commits.** `actions/checkout` moves from v4 to
  v7.0.1 and `astral-sh/setup-uv` from v6 to v10.3.3, which clears GitHub's Node.js 20 deprecation
  warning. Each `uses:` names a full commit SHA with the release in a comment, so a moved tag
  cannot change what CI runs. `tests/test_ci_workflows.py` checks every workflow for this.
- **Pull requests are open to collaborators only.** Anyone can still open an issue. Every change
  to `main` needs a pull request with green CI, resolved threads and an approval from the
  maintainers team, which `.github/CODEOWNERS` makes the owner of every file. CONTRIBUTING and the
  README now say so, and CONTRIBUTING describes the `protect main` ruleset.

## [0.2.0] - 2026-11-09

### Added

- **A release zip Spec Kit can install by URL.** Pushing a `vX.Y.Z` tag runs
  `.github/workflows/release.yml`, which builds the pack with `extension.yml` at the archive root
  (plus the README and LICENSE) and attaches it to a GitHub release. It refuses to build when the
  tag and the pack version disagree. A GitHub source archive cannot serve this: Spec Kit looks for
  `extension.yml` at most one folder deep.
- **A commit-identity check.** `tools/check_commit_identity.py` fails when a commit's author or
  committer name or email holds a term from a private denylist. CI runs it when the
  `AIDIDIT_PII_DENYLIST` Actions secret is set; a hit names the commit and field, never the term.
- A code of conduct, issue and pull-request templates, and an email fallback in the security
  policy.
- The README's Quick Start names the Python floor (3.11), checked against `pyproject.toml`.
- The field guide in `docs/`: a lifecycle guide, a flow for each of the seven stages, the
  practitioner panel, boards and lane runners, the CLI, a brand book, and a sources page holding
  every citation, checked and dated.
- A branded Mermaid house style. It is light and dark safe by measurement: every diagram must use it,
  and `tests/test_diagrams.py` re-checks its WCAG 2.2 contrast against GitHub's light, dark and dark
  dimmed page colours.
- Citation anchors are now link-checked, so a citation to a missing source fails the suite.
- A banner for the README.
- **A citation verifier.** The pack ships `scripts/verify-quote.py`, a standard-library Python
  script that checks quoted strings against a cited page (URL or file) on any OS. It removes tags,
  folds case, whitespace, curly quotes and dashes, and checks a positive and a negative control on
  every run. Exit `0` is FOUND, `3` is MISSING, and `4` is INSTRUMENT-FAILURE; a crash is never
  reported as a missing quote, and neither is a quote missing from text the controls cannot vouch
  for (a byline found only in a script's data, or bytes the page's charset could not decode). The
  charset comes from the server, then the page's `<meta>` tag, decoded the way browsers do. A quote
  missing from a page whose controls passed is a finding about the citation, however many are
  missing; an elided quote is checked one continuous piece at a time. Lanes stop improvising a matcher with `grep`, which aborts on
  Windows Git Bash and was read as "every quote missing".

### Changed

- **Citation checks use the verifier.** `practitioner-panel.md` section 3 shows how to call
  `verify-quote.py` and treats any exit other than `0` or `3` as an instrument failure. The panel
  guide's Step 6 and the failure-mode table point at it.

- **Proportional panels.** The practitioner panel now convenes only where a judgement is real. The
  rules live once, in `panel-guide.md` Part 0, and each stage cites the one it obeys:
  - P1: mechanical findings are fixed directly, in every round.
  - P2: in a lane, a handoff with no open question answers Step 1's intent check.
  - P3: a retro vet is one reviewer applying every lens, with no citations.
  - P4: "once" means one ruling per finding, in one round.
  - P5: grooming skips the panel when the candidates already fit the WIP limit.
- The `inline` runner's prompt files reference the lane contract by path instead of copying it.
- A retro's High-cost stage-efficiency rows must become an action or a proposed edit.
- **The lane contract closes its loops.** Five rules are defined once in `lane-contract.md`, and
  every stage that relies on one points at it:
  - Merge check: a human's "merged" is a cue to ask the host. Investigate starts only when the
    host reports `MERGED` with a merge time, never on `merge_commit_sha`.
  - Runtime state: every clean-tree gate ignores the board and the lane folders, and no lane
    commits the board. You own it.
  - Upstream route: a lesson about the installed pack is drafted as an issue for the pack's own
    repository, not filed as project work no lane may do. A project method file is edited only by
    the lane claimed for it.
  - Widening allowed paths: Draft re-derives them from `tasks.md`, and a widening is checked
    against sibling lanes before handoff.
  - Required checks: with none marked required, every check that ran on the PR head counts.
- **One rule, one place.** Rules the pack stated more than once now live in one file, and the
  others point there: the secret scan (one list of credential shapes, one `<redacted:{kind}>`
  marker, refuse only when redaction fails), the decision-record format (now with a `Recorded:`
  UTC timestamp), the retro commit subject, and the rule for PR body edits (once per phase
  boundary, not after every commit).
- Gaps the dogfood lane hit are now written down. Ideate skips the panel when B1 to B4 find
  nothing. Specify's `[NEEDS CLARIFICATION]` markers go to the clarify loop instead of waiting.
  Draft asks Spec Kit's tasks step for TDD explicitly, and passes `GIT_BRANCH_NAME` only where the
  git hook exists. A mutation shared across test layers must reach each one. Iterate counts the
  pre-sweep analyze pass as round 1 and re-runs touched gates after the panel's fixes. Deliver
  sits out lenses with nothing to review and acts on checked evidence, not bare citations.
  pr-prep accepts a terminal transcript as CLI visual proof. pr-review's verdict follows its
  blocking findings. Investigate records signals a system lacks as `absent (verified: <how>)`.
- **Breaking:** the seven short stage aliases (`speckit.assemble`, `speckit.draft`, and the rest)
  are gone. They doubled the skill list, sat in Spec Kit core's unprefixed namespace, and collided
  with other `speckit.*` workflows. Use the `speckit.aididit.*` names.
- The shared guides name commands by their canonical names (`/speckit.aididit.ideate`) instead of
  `__SPECKIT_COMMAND_*__` tokens. Spec Kit renders tokens only in registered command files and copies
  the guides verbatim, so lanes were reading raw tokens.
- `aididit` prints "AI Did It" instead of the dotted wordmark, so its output reads the same under
  every console code page.
- `aididit install` warns when the project's constitution is still Spec Kit's unfilled template,
  because the panel judges scope against it.
- The PII scan now covers `.svg` files.
- The pack's lifecycle diagrams use the house style; its handoff sequence diagram is now a flowchart.
- The lane workflow asks for the same Spec Kit range as the pack (`>=1.3.0,<2.0.0`).
- The PII scan allows the project's published contact address and no other address on its domain.

### Removed

- `docs/pr-screenshots/`: before-and-after renders that only pull requests linked to.

## [0.1.0] - 2026-11-05

### Added

- The A·I·DID·IT Spec Kit extension: seven lifecycle stages (Assemble, Ideate, Draft, Iterate,
  Deliver, Investigate, Tidy) and seven simulated teammates (Product Owner, Architect, QA, DevSec,
  DevOps, PR Prep, PR Review).
- Shared references: lifecycle, lane contract, lane runner, practitioner panel, board adapters,
  retro, and the TDD / BDD / Clean Code / Conventional Commits / prompt-crafting disciplines.
- Board providers: markdown (default), GitHub Issues, Jira (via an Atlassian MCP server).
- Lane runners: inline (default), claude (headless), claude-remote (observable sessions).
- `aididit` CLI with `install`, `uninstall` and `doctor`, bundling Spec Kit 1.3+.
- Single-lane Spec Kit workflow `aididit-lane` with a merge gate.
