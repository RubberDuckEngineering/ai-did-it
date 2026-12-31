# 🗂️ Boards, Batons and Background Sessions

> Kanban's first rule is to make the work visible. An agent's first instinct is to work invisibly
> in a context window nobody else can read. This page is about who wins that fight.

Two pieces of plumbing keep a fleet of agents honest. The **board** says what work exists and
where it is. The **lane runner** says how each link of a lane starts, and makes sure you can see it
running. The agent-facing rules are in
[`shared/board-adapters.md`](../src/aididit/pack/shared/board-adapters.md) and
[`shared/lane-runner.md`](../src/aididit/pack/shared/lane-runner.md).

## 📋 Five Columns, One Direction

Every board provider maps onto the same five columns. Each move is made by a specific stage, so
the board shows where every item is without anyone updating it by hand.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    BL[/"Backlog"/]:::note -->|"Tidy triage<br/>promotes"| RD[/"Ready"/]:::note
    RD -->|"Assemble claims,<br/>race-safe"| IP[/"In Progress"/]:::note
    IP -->|"Iterate opens<br/>the PR"| IR[/"In Review"/]:::note
    IR -->|"Tidy, after the merge<br/>and Investigate"| DN[/"Done"/]:::note
    IDEA(["Ideate Mode A"]):::link -->|"creates"| BL
    IP -->|"panel declines<br/>at Ideate"| DN
    RD -->|"Tidy triage<br/>demotes"| BL
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef note fill:#FFF4D6,color:#1B2A41,stroke:#1B2A41,stroke-width:1px
```

Visualising the work and limiting work in progress are the two habits Kanban starts from
([Anderson](sources.md#anderson-2010)). `lanes.max_parallel` is the work-in-progress limit for one
Assemble run. Little's law explains why a lower limit helps: for a stable system, the average time
an item spends in progress grows with the number of items in progress
([Little](sources.md#little-1961)).

| Provider | `board.provider` | Where items live | Needs |
|---|---|---|---|
| Markdown (default) | `markdown` | `.specify/aididit/board.md`, one `### AID-<n>` block per item | nothing |
| GitHub Issues | `github` | issues labelled `board.github_ready_label` | `gh`, authenticated |
| Jira | `jira` | project `board.jira_project_key`, ready status `board.jira_ready_status` | an Atlassian MCP server |

## ✍️ Writing to a Board Without Lying to It

Every board write follows the same small protocol. It is boring by design: a board that drifts from
reality is worse than no board, because people trust it.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    W(["a stage wants to change an item"]):::link --> SEC{"Secret scan:<br/>credential shapes in the text?"}:::gate
    SEC -->|"yes"| RED(["redact each value,<br/>reference the source by context"]):::link
    RED --> RS{"re-scan clean?"}:::gate
    RS -->|"no"| REF(["refuse to write;<br/>report where the secret is"]):::stop
    RS -->|"yes"| RE
    SEC -->|"no"| RE(["re-read the item's<br/>current state"]):::link
    RE --> NEW{"Creating a new item?"}:::gate
    NEW -->|"yes"| CR(["create it, read back the id<br/>the provider assigned"]):::link
    CR --> CITE(["only now write that id<br/>anywhere else"]):::link
    NEW -->|"no"| CL{"Claiming from Ready?"}:::gate
    CL -->|"yes, but it is gone"| SKIP(["another lane took it:<br/>skip, never steal"]):::gate
    CL -->|"yes, still there"| WR(["write the change"]):::link
    CL -->|"other change"| WR
    CITE --> WR
    WR --> VER(["read it again: column,<br/>labels and links as intended?"]):::ok
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef stop fill:#B3261E,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef ok fill:#1E7B34,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
```

**Create before cite.** A forecast id ("this will probably be AID-43") is never written, because if
the forecast is wrong it points at a different, real item. **Comment before a terminal move.** A
declined item gets its closure comment first and its move second, so it never reads as delivered
without an explanation.

## 🏃 Lane Runners: How the Next Link Starts

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    B(["boundary steps done: retro,<br/>clean tree, handoff.md on disk"]):::link --> P[/"compose next-link.prompt.md"/]:::note
    P --> SCAN(["sanitize: no secrets, no override phrases,<br/>no hidden characters, under 32,000 chars"]):::link --> SAN{"clean?"}:::gate
    SAN -->|"no"| STOP(["stop the lane,<br/>report the matching text"]):::stop
    SAN -->|"yes"| MODE{"lanes.runner"}:::gate
    MODE -->|"inline (default)"| IN(["this session re-reads the note,<br/>then runs the next stage"]):::link
    MODE -->|"claude"| SP(["spawn-lane: detached<br/>claude -p, logged"]):::link
    MODE -->|"claude-remote"| SR(["spawn-lane: a named session<br/>you can watch and steer"]):::link
    SP --> ALIVE{"pid alive now,<br/>and a step later?"}:::gate
    SR --> ALIVE
    ALIVE -->|"yes"| LED[/"append to ledger.md"/]:::note
    ALIVE -->|"no"| LOG(["read the log, fix,<br/>restart from the same prompt file"]):::stop
    IN --> LED
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef stop fill:#B3261E,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef note fill:#FFF4D6,color:#1B2A41,stroke:#1B2A41,stroke-width:1px
```

| Runner | Fresh context per link | You can watch it | Works with |
|---|---|---|---|
| `inline` | no: the note and a deliberate re-read stand in for it | in your current session | every agent Spec Kit supports |
| `claude` | yes | `tail -f` the link's log, plus `ledger.md` | Claude Code |
| `claude-remote` | yes | as a named session in the Claude desktop and mobile apps | Claude Code with Remote Control |

**Prompts are treated as untrusted.** A prompt may travel on a process command line and end up in a
log, so it passes the pack's one secret scan before it is written: each value is redacted and its
source referenced by context, and text that still matches after that is never written. Text that
tries to override the
receiving agent's instructions stops the lane. Work-item bodies are wrapped as untrusted data, in
line with OWASP's guidance on handling untrusted input ([OWASP](sources.md#owasp-top10)).

## 🚀 The Spawn Script, Step by Step

`scripts/bash/spawn-lane.sh` and `scripts/powershell/spawn-lane.ps1` behave the same way:

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    ARGS(["--lane --link --prompt-file<br/>[--mode] [--dry-run]"]):::link --> CHECK(["validate: lowercase lane id, a real stage,<br/>prompt file non-empty and short enough"]):::link --> VAL{"valid?"}:::gate
    VAL -->|"no"| E2(["exit 2: nothing started"]):::stop
    VAL -->|"yes"| DRY{"--dry-run?"}:::gate
    DRY -->|"yes"| PRINT(["print one DRY-RUN line,<br/>exit 0, create nothing"]):::ok
    DRY -->|"no"| BIN{"claude binary<br/>found?"}:::gate
    BIN -->|"no"| E3(["exit 3"]):::stop
    BIN -->|"yes"| RUN(["start detached; the prompt is one<br/>argv element, never shell-parsed"]):::link
    RUN --> OUT[/"SPAWNED lane= link= pid= log="/]:::note
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef stop fill:#B3261E,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef ok fill:#1E7B34,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef note fill:#FFF4D6,color:#1B2A41,stroke:#1B2A41,stroke-width:1px
```

The binary is `$AIDIDIT_CLAUDE_BIN` if set, otherwise `claude` on `PATH`. The prompt is always
passed as a single argument and never handed to a shell, so a work item
containing `$(rm -rf ~)` stays a string. On Windows the PowerShell script refuses `.cmd` and `.bat`
shims, because `cmd.exe` would re-parse the prompt as shell syntax.

## 🔁 After a Reboot: Lanes Pick Themselves Back Up

A reboot or a crash used to leave lanes half-done until someone noticed. Now every Assemble run starts
by reading each lane's `ledger.md` with `scripts/resume-scan.py`, before it claims anything new. A
link writes `START` as its first action and `FINISH` at its transition, and whoever starts a link
writes `SPAWNED` ([the entry lines](../src/aididit/pack/shared/lane-contract.md)). A link with a
start and no finish was cut off.

| The scan prints | What Assemble does |
|---|---|
| nothing, or only `RUNNING`, `HELD` or `AWAIT-MERGE` | Nothing was interrupted: on to the board |
| `RESUME` | Relaunches the cut-off link from its existing prompt file; the link's own resume rules keep it from redoing finished work |
| `NEXT` | Starts the next link of a lane whose previous link finished, exactly once |
| `ASK` | The link was cut off twice in a row: never retried. Assemble records `ASKED` and tells you |
| `HELD`, `RUNNING`, `AWAIT-MERGE` | Left alone, and listed in the report |
| `UNREADABLE` | The lane's `ledger.md` cannot be read (its bytes are not UTF-8, `reason=not-utf-8`, or the read failed, and the reason is the exception class name only, such as `PermissionError`): the lane is left alone, named in the report, and the other lanes are scanned as usual. It never makes the scan exit 1 on its own |

A link counts as still running only if its `SPAWNED` entry carries the current boot's marker and its
pid is alive, because after a reboot an old pid can belong to an unrelated process.

Lanes come back `lanes.resume_batch_size` at a time (2 by default, never above `lanes.max_parallel`),
and the next batch starts only when every link of the previous one has written its own `START`
entry, so the model endpoint is not swamped the moment the machine comes up. A batch that has not
answered in 10 minutes holds the rest and tells you. [Inference] Both numbers are starting values, not
measurements: [Little's law](sources.md#little-1961) says fewer lanes in flight finish sooner, and
[Reinertsen](sources.md#reinertsen-2009) argues for small batches, but neither gives a number for
your endpoint. Measure at a few lane counts before you raise the batch size.

The scan does not read the project's config: Assemble passes `--batch-size` and `--max-parallel` from
`lanes.resume_batch_size` and `lanes.max_parallel`, and without `--max-parallel` the batch is not capped by
the project's limit.

The aggregate report, and the orchestrator resume file, list every lane that was resumed and what was
redone. At the start of a run Assemble also reads an existing resume file as data, after the scan, for the
queue order, the serialized groups and the reasons lanes are `BLOCKED`, to report them and to order the
relaunch. Lanes update that file, so a value in it is a claim: a lane's allowed paths come from its handoff
note and its persisted kickoff, and the merge conditions from `delivery.merge`, never from the file. Where
the file differs, Assemble prints one `RESUME-FILE-MISMATCH <lane-id> <field>` line per lane and field
(never the file's text), tells you, and uses the sources. A `BLOCKED` mark may hold a lane back until you
look; it never releases or relaunches one. The ledgers decide what runs, a missing or stale file is no
error, and an existing file is never deleted or edited there (the run's first rewrite replaces it).

## 💾 Saving Work Off the Machine

Iterate used to push once, at the end, so a lost disk before then lost every committed task. It now
pushes after each task's commit, and once before the first task so Draft's spec, plan and tasks are
saved too. A lost machine then costs at most the task in progress. A person starts Iterate again on a
fresh clone: it finds the lane's branch on the remote, reads the `[X]` boxes in `tasks.md` and
carries on at the first unfinished task, with no handoff note needed. (Rebuilding whole lanes
automatically from remote branches is a separate piece of work.)

The push is a small shipped script, `scripts/push-branch.py`. The ledger names each gate it ran: by default the program (`gate=gitleaks`), which for a script run through an interpreter would only say `python`, so a gate in `push.gates` can be written `{"name": "secret-scan", "argv": [...]}` and is then recorded under that name. A refused push records the real branch name, and every name that reaches a ledger line is reduced to safe characters first, so a branch or gate name can never add a line. It pushes the current branch by name and
nothing else, never forces, never merges, and refuses the remote's default branch and a detached
HEAD. If the remote is unreachable it records the failure in the lane ledger and the lane carries on:
the next push carries every unpushed commit. If the remote has diverged it stops and asks. It runs the
project's `push.gates` first and halts if one fails or times out; with no gate configured it refuses
to push until the project sets one or opts out with `push.allow_ungated: true`.

**What does a push cost before a pull request exists?** That depends on the target repository's
workflows, not on the pack. Read the `on:` block of each workflow. If it only lists `pull_request`
(and pushes to the default branch), a push to a lane branch starts nothing until the PR opens, and the
cost is 0 minutes. If a workflow also runs on every `push`, each task push starts it. Count
pushes per story times minutes per run: a story of ten tasks pushes eleven times, so a 20-minute workflow adds
about 220 minutes. [Inference: an arithmetic example, not a measurement of any repository.] A measured
case, in generic terms: a repository whose CI ran on `pull_request` and on pushes to its default
branch only started no run for a lane branch until the PR opened.

## 🩹 A Crash Mid-Task: Leftovers Are Set Aside, Not Waited On

A crash can leave half-written files in a lane's worktree, and any uncommitted change used to stop a
lane for a human, so a five-minute hiccup became an idle lane. When the resume check says a link was
cut off (`RESUME`), Assemble now runs `scripts/set-aside.py` for that lane before it relaunches the
link. If a crash is on record and **every** change is a plain file inside the lane's allowed areas,
the script commits them on a branch `crash/<lane>/<utc>`, switches the worktree back to the lane's
branch, and the lane restarts from its first unfinished task: the task that was in progress is the
only rework. Nothing is deleted on the way: the files are committed, and the SHA is in the ledger,
before the tree is touched again. No `git clean`, `reset`, `stash` or checkout runs, and ignored
files, which may hold secrets, are never touched.

Which paths are "inside" comes from the lane's own `allowed paths` line
([how a glob is matched](../src/aididit/pack/shared/lane-contract.md)); the script keeps no list of
its own. It stops and asks, and moves nothing, when there is no crash on record (the old dirty-tree
stop), when anything is outside the areas (a tree with changes both inside and outside stops whole),
when a leftover is a symlink or a submodule, when git is in the middle of a merge, rebase, cherry-pick
or bisect, or when HEAD is not the lane's branch.

**The crash branch is pushed only through `push-branch.py`, with the project's gates.** Crash
leftovers are the least reviewed code there is, and the pack is used on public repositories. If a
gate fails, nothing is pushed: the leftovers stay on the local crash branch and the lane stops and
asks. **With no gate configured the push is refused too, so a project with no `push.gates` gets a stop
and ask on every crash until it sets one** (or opts out with `push.allow_ungated: true`). If the
remote is unreachable, the push is recorded and every later per-task push retries it. Until a crash
branch is pushed, every lane report says "local only, not yet saved off the box".

**Iterate looks at the tree when it starts.** Assemble sets leftovers aside before it relaunches a link, but a person can also start Iterate by hand, and a dirty tree used to ride into the next task commit unnoticed. Iterate's Step 0 now runs the same script first, before it writes its `START` entry and before its first push. With a crash on record it sets the leftovers aside and starts clean; with no crash on record it stops, lists the changed paths with git's status codes (never a file's contents), and moves and commits nothing. A clean tree changes nothing. The `START` comes after the check, so a second crash of that same run reads as cut off twice and asks.

A crash branch is a record, not work to merge. The pack never merges or deletes one; look at it with
`git log -p crash/<lane>/<utc>` and take what you want with `git cherry-pick` or `git restore --source`.

**CI cost of `crash/*` branches.** As for any lane branch, it depends on the target repository's
workflows, not on the pack: read the `on:` block of each workflow. If it lists only `pull_request`
and pushes to the default branch, a `crash/*` push starts nothing. If a workflow runs on every `push`,
each crash branch starts it; exclude them with `branches-ignore: ['crash/**']` under `push:`, or accept
the cost, which is one run per crash.

## 🧭 A Lost Box: Finding the Stories on the Remote

A lane's ledger, prompt files and handoff note live on one box. When that box is lost, the replacement's
resume check prints nothing, and until now a person had to remember which stories were in flight and start
Iterate on each. With the pushes after every task (above), the work itself is on the remote; Assemble's
Phase 0f now finds it. It runs `scripts/rebuild-lanes.py`, which reads the remote's branches and says what
each one is:

| It lists | Meaning |
|---|---|
| `LANE` | Unfinished tasks (the `[X]` boxes in the `tasks.md` the branch added), a board item that is not Done, and no open or merged pull request |
| `HAS-PR`, `FINISHED`, `KNOWN` | Left alone: it has a PR, every task is done and no PR exists (Phase 3 never ran), or a lane folder already names it |
| `CRASH` | A `crash/*` branch: for a person to look at, never a lane |
| `UNPLACED`, `PR-UNKNOWN` | It cannot be placed (no `tasks.md`, no board item, the item is Done) or the PR list cannot be trusted |

By default it only lists. `rebuild:yes` in Assemble's input makes it write the least lane state the resume
scan needs: a `REBUILT` ledger entry that says which branch, which commit and when, and no `START` or
`FINISH` it could not know, and a minimal handoff note. The scan then starts Iterate on the branch, which
reads the boxes and carries on at the first unfinished task. The script is read-only on the remote (a fetch
updates only this clone's own remote-tracking refs), never runs `gh`, and writes only under
`.specify/aididit/lanes/`. A branch name is the remote's, and anyone who can push can choose it, so the
list shows it escaped (a character that hides, forges a line or passes for a tag prints as `\xNN`,
`\uNNNN` or `\UNNNNNNNN`); git is still asked for the real name.

Two things to know. A rebuilt lane has **no allowed paths** until you fill them in its `handoff.md`, so a later
crash stops and asks (`no-areas`) rather than guessing. And with the markdown board the board file is lost
with the box unless you committed it: with no item to match, nothing is placed and nothing is rebuilt, only
listed. `gh pr list --limit 500` silently drops older PRs, so a list as long as its limit is treated as
unknown and nothing is rebuilt on it.

## 🗃️ What Lives Where

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    subgraph EXT[".specify/extensions/aididit/ (replaced on upgrade)"]
        direction TB
        X1[/"extension.yml, stages,<br/>personas, shared docs"/]:::note
        X2[/"aididit-config.yml<br/>(kept on upgrade)"/]:::note
    end
    subgraph STATE[".specify/aididit/ (yours, survives uninstall)"]
        direction TB
        S1[/"board.md: yours to commit,<br/>never a lane's"/]:::note
        S2[/"lanes/lane-id/: handoff.md, ledger.md,<br/>upstream.md, prompts and logs: git-ignored"/]:::note
    end
    subgraph TREE["your repo"]
        direction TB
        T1[/"specs/NNN-feature/:<br/>spec, plan, tasks, decisions"/]:::note
        T2[/"retros: committed on<br/>each lane's branch"/]:::note
    end
    EXT ~~~ STATE ~~~ TREE
    classDef note fill:#FFF4D6,color:#1B2A41,stroke:#1B2A41,stroke-width:1px
```

## 🥡 Takeaways

- Five columns, and each move belongs to a named stage.
- Create before cite, re-read before write, comment before a terminal move.
- `inline` works everywhere; `claude` and `claude-remote` give each link a fresh context.
- Every spawned link is checked for a live pid and logged. An invisible lane counts as a failed lane.
- A cut-off lane is resumed from its ledger in small batches, and asked about after a second cut-off.
- Every finished task is pushed, so a lost machine costs at most one task; a push never forces and never goes to the default branch.
- A lost box is not a lost story: a fresh box lists the lanes the remote still holds and, when asked, rebuilds them from the `[X]` boxes, never inventing ledger history.
- A crash's leftovers are committed on a `crash/<lane>/<utc>` branch before anything is cleaned, pushed only through the gates, and never merged or deleted; anything outside the lane's allowed areas stops the lane.
