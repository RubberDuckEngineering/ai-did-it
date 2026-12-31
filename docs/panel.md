# ⚖️ The Panel: Proof, Please

> "In God we trust. All others must bring data." (Often credited to W. Edwards Deming, though nobody
> has found where he said it, which is a citation problem the panel would reject on sight.) The
> panel's version: every member brings a source, and the source has to resolve.

When a lane hits a judgement call, it does not page you. It convenes a **practitioner panel**:
one fresh persona per practitioner in `panel.practitioners`, each arguing from what that person
actually published, each with a citation the orchestrator checks. This page draws how a ruling
gets made. The agent-facing rules are in
[`shared/practitioner-panel.md`](../src/aididit/pack/shared/practitioner-panel.md) and
[`shared/panel-guide.md`](../src/aididit/pack/shared/panel-guide.md).

## 🪑 Who Sits on It

| Practitioner | Lens | Start reading |
|---|---|---|
| Kent Beck | TDD, YAGNI, the simplest thing that could work, tidying | [XP Explained](sources.md#beck-2004), [TDD by Example](sources.md#beck-2002), [Tidy First?](sources.md#beck-2023), [Test Desiderata](sources.md#beck-desiderata) |
| Martin Fowler | refactoring, evolutionary design, the economics of quality | [Refactoring](sources.md#fowler-2018), [Is quality worth the cost?](sources.md#fowler-quality), [Continuous Integration](sources.md#fowler-ci) |
| Dave Farley | continuous delivery, testability, empirical engineering | [Continuous Delivery](sources.md#humble-farley-2010), [Modern Software Engineering](sources.md#farley-2021) |
| Udi Dahan | service boundaries, messaging, autonomy | [Clarified CQRS](sources.md#dahan-cqrs) |
| Robert C. Martin | clean code, SOLID, boundaries | [Clean Code](sources.md#martin-2008), [The Clean Coder](sources.md#martin-2011), [Clean Architecture](sources.md#martin-2017) |

These are search seeds, not citations. A member must find, fetch and quote its source in the round
that uses it. A persona is a simulation of a published position, and nobody on this list has
reviewed or endorsed AI Did It.

## 🗳️ How a Ruling Gets Made

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    Q(["a judgement call:<br/>2 or 3 concrete options"]):::link --> SUM[["summon FRESH members,<br/>one per practitioner, in parallel"]]:::panel
    SUM --> POS(["each returns a verdict,<br/>3 to 6 sentences, citations"]):::persona
    POS --> VER{"Orchestrator verifies<br/>every citation"}:::gate
    VER -->|"locator dead"| FAB(["fabrication:<br/>discard the vote"]):::stop
    VER -->|"words not theirs"| ATT(["attribution failure:<br/>discard the vote"]):::stop
    VER -->|"no citation"| INF(["labelled Inference:<br/>recorded, does not vote"]):::note
    VER -->|"verified"| VOTE(["counted vote"]):::ok
    FAB ~~~ INF
    ATT ~~~ VOTE
    VOTE --> GR{"At least two<br/>verified votes?"}:::gate
    FAB --> GR
    ATT --> GR
    INF --> GR
    GR -->|"no"| RETRY(["grounding retry loop"]):::gate
    GR -->|"yes"| MAJ{"Strict majority?"}:::gate
    MAJ -->|"yes"| WIN(["the majority's option"]):::ok
    MAJ -->|"tie"| TIE(["most directly grounded<br/>side wins; dissent<br/>recorded word for word"]):::ok
    MAJ -->|"split, weakly<br/>grounded"| REV(["the most<br/>reversible option"]):::ok
    WIN --> LOG[/"decisions.md and the<br/>artifact it changes"/]:::note
    TIE --> LOG
    REV --> LOG
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef panel fill:#5B3F8C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef stop fill:#B3261E,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef ok fill:#1E7B34,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef note fill:#FFF4D6,color:#1B2A41,stroke:#1B2A41,stroke-width:1px
    classDef persona fill:#1F5FA8,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
```

**Why fresh members every time?** A panel that remembered its earlier rulings would anchor on
them. An early number or verdict drags later judgements toward it
([Tversky & Kahneman](sources.md#tversky-kahneman-1974)). Members also never see each other's
positions before giving their own: a crowd's judgement is only wise when its members judge
independently ([Surowiecki](sources.md#surowiecki-2004)).

**Why authentic voices?** If two members' positions could swap names without anyone noticing, the
panel has collapsed into one reviewer wearing several badges. Beck's spare, question-led style
should not read like Martin's principle-named one.

## 🔬 Checking a Quote: One Instrument, Two Controls

A resolving URL is not a verified quote, so the orchestrator checks every quoted string against the
page with the pack's own verifier, `scripts/verify-quote.py`. It is plain standard-library Python, so
it behaves the same on Windows, macOS and Linux. Each run checks two controls: the page's byline must
be found, and a fresh nonsense phrase must not be. The verifier exits `0` when every quote is found,
`3` when one is missing, and `4` when the instrument itself failed.

The two controls exist because an instrument can fail in a way that looks like a result. In a
dogfood run, `grep` on Windows Git Bash aborted on minified HTML. The check read the abort as "no
match" and marked every quote missing. A failed control, or any exit other than `0` or `3`, means the
check measured nothing, and no vote is discarded on its word. The exact call is in section 3 of the
pack's `practitioner-panel.md`.

## 🧾 Checking a Handoff: a Contract and an Evidence Check

A panel member's return can also be written as a handoff that a script checks, with
`scripts/validate-handoff.py --contract panel-verdict <handoff.json>`. The contract is versioned and
lives in the pack's `contracts/panel-verdict.json`: the member, a verdict (a letter, `ABSTAIN`, or
`unknown`), a confidence (`high`, `medium`, `low`, or `unknown`), the reasoning, and the evidence. A
verdict that names an option must cite at least one piece of evidence; `unknown` and `ABSTAIN` need
none, so an agent that cannot answer says so instead of guessing.

A contract checks shape, not truth. The truth comes from the evidence, and a script confirms it, never
a model:

- a `file` entry names a file that exists under `--root` (a path that climbs out, an absolute path or a
  link that points out is refused);
- a `test` entry names `<file>::<test>` (or `<file>::<Class>::<test>`) and the file must define it: the
  script reads the file with `ast` and never runs it, so a `def` in a string or a comment does not count;
- a `quote` entry names a file and the exact words: they must appear in the file character for character
  once runs of space, tab, CR and LF are collapsed (any other separator stays a character), so a different
  case or a curly quote for a straight one fails
  (`verify-quote.py` is looser on purpose, because it reads web pages).

The errors come out one per line as `<field path>: <reason>`, in a fixed order. A handoff is a worker's
text, so a key, a value, a path or a test name is never echoed as written: every character that hides
(a control or format character, a private-use or unassigned one, a line separator, any space but the
plain one, a variation selector), that looks like an angle bracket, or is `<`, `>` or a backslash is shown
as `\xNN`, `\uNNNN` or `\UNNNNNNNN`. A key with a newline, a bidi override or hidden tag characters
cannot forge a second line or smuggle text to the reader. Escaping covers what the validator prints; the
evidence checks are unchanged. The exit code is `0` for a valid handoff, `1` for an invalid one, `2`
for a usage problem, and `3` for an invalid one on the last try (below). Every check also prints one log
line, and appends it to `--log` when that is given, naming the contract and its version (never anything the
handoff said):

```text
- 2026-12-29T14:44Z HANDOFFCHECK contract=panel-verdict version=1 result=failed errors=2
```

**A retry limit, and a "needs you" event.** The caller counts its tries from 1 and passes
`--attempt <n>`; the limit is `--max-attempts` (default 3). An invalid handoff below the limit exits `1`
with its errors: send it back and check it again as the next try. On the last try it exits `3` with its
errors, and with `--events <file> --lane <lane-id>` (in a lane,
`.specify/aididit/lanes/<lane-id>/events.jsonl`) it appends one `needs-human` event through
`emit-lane-event.py` and the caller stops: a human has been told. The event holds fixed words (link
`handoff-check`, exit `3`), the lane, and the handoff's path (relative, as given), and nothing the handoff
said. A try above the limit, an `--attempt` that is not 1 to 99, a lane or path that could not be an event,
or an event that cannot be written exits `2`, so a confused caller never writes a second event. The log
line then ends `attempt=<n> max=<m>`. Without `--attempt` nothing changes.

**Scoring the log.** `score-handoffs.py --log <file>` (repeatable) reads those log lines and prints, for each
contract and version, how often its check failed, then one footer line:

```text
contract=panel-verdict version=1 checks=12 failed=3 rate=25.0%
summary: pairs=1 checks=12 failed=3 malformed=0 unreadable=0 overflow=0
```

The rate is **per check, retries included**, not a share of handoffs: a handoff sent back twice and then
accepted is three checks, two of them failed, so a contract that is retried a lot reads as failing a lot even
when every handoff passes in the end. The log line holds no lane and no handoff, so handoffs cannot be
counted, and a handoff that kept failing is told to a human by the needs-you event, not here. Only lines
that are exactly what the validator writes are counted; any other line that holds the word `HANDOFFCHECK` is
counted as `malformed` and never shown, and the rest of a shared ledger is ignored. `checks` and `failed` in
the footer are the sums of the lines shown; `overflow` counts valid check lines left out because the list
stops at 500 contract and version pairs. A run that exits `2` (a usage error or a crash) writes no line, so it
is in no rate, and the log is not authenticated: anyone who can write to the file can add or remove lines.
The exit code is `0` whenever the score is printed, however high the rate, and `2` when it could not run.

This is the first slice. Still to build: other contracts, other kinds of evidence, and wiring the check into
the panel steps.

## 🔁 When Nobody Can Cite: the Grounding Retry Loop

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    A1(["attempt 1"]):::link --> G{"Grounded?"}:::gate
    G -->|"yes"| RULE(["apply the decision rule"]):::ok
    G -->|"no"| N{"Attempts used:<br/>5 yet?"}:::gate
    N -->|"no"| CH(["change the approach: rephrase, try another book,<br/>widen the search, re-frame the question"]):::link
    CH --> A1
    N -->|"yes"| ESC{{"stop and ask a human:<br/>decide, supply a source,<br/>re-frame, or defer reversibly"}}:::human
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef human fill:#C2185B,color:#FFFFFF,stroke:#FFD23F,stroke-width:3px
    classDef ok fill:#1E7B34,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
```

Repeating a failing search five times is one attempt made five times, so each retry has to change
something. With no web access at all there is nothing to retry: the panel escalates at once. The
alternative, a verdict built from remembered citations, is worse than no verdict. It enters the spec,
the ADR and the code with the same authority as a real one, and it looks just as rigorous.

## 💸 Proportional Panels: Spend the Seats Where They Count

A panel member is a fresh sub-agent, and its bill is set by the context it loads, not by the size of
its question. In a dogfood run, every member cost about the same whether it ruled on a design fork
or on a typo. Intent checks ran in four stages and never changed a plan, and retro wording vets
cost five members per stage. So the pack now asks, before every round, whether the round could change
anything. The rules live once, in the pack's `panel-guide.md` Part 0, and every stage cites the
one it obeys.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    Q(["a question reaches<br/>a decision point"]):::duck --> FACT{"Can it be measured?"}:::gate
    FACT -->|"yes"| MEASURE(["measure it:<br/>facts are not voted on"]):::ok
    FACT -->|"no"| MECH{"One correct fix,<br/>no trade-off?"}:::gate
    MECH -->|"yes: P1"| FIX(["fix it directly and<br/>log one line"]):::ok
    MECH -->|"no"| INTENT{"Intent check the<br/>handoff already settled?"}:::gate
    INTENT -->|"yes: P2"| PROCEED(["proceed, per handoff"]):::ok
    INTENT -->|"no"| VET{"A retro wording vet?"}:::gate
    VET -->|"yes: P3"| ONE[["one reviewer,<br/>every lens, labelled"]]:::panel
    VET -->|"no"| GROOM{"Grooming that already<br/>fits the WIP limit?"}:::gate
    GROOM -->|"yes: P5"| ORDER(["promote in order"]):::ok
    GROOM -->|"no"| ROUND[["cited decision round:<br/>one per triage (P4)"]]:::panel
    MEASURE ~~~ FIX ~~~ PROCEED ~~~ ONE ~~~ ORDER
    classDef duck fill:#FFD23F,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef panel fill:#5B3F8C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef ok fill:#1E7B34,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
```

When a case only nearly meets a rule, the panel convenes. The rules drop rounds that cannot change
an outcome, never rounds that might. This is the lean idea of removing waste, not value: work that
adds nothing the customer would pay for is the first thing to cut
([Poppendieck & Poppendieck](sources.md#poppendieck-2003)).

## 🚫 What the Panel Can Never Decide

- **Whether to meet a quality bar.** Test first, coverage, killable assertions and required checks
  are not up for a vote. The panel decides only how to meet them.
- **Anything irreversible or outward-facing.** Publishing, deleting, spending money and changing
  access stay with a human.
- **The merge**, unless `delivery.merge: auto` is set.
- **Facts.** The panel rules between options; it cannot audit the premises it was handed. A
  measured fact beats a unanimous vote.

## 🥡 Takeaways

- No citation, no vote; fewer than two verified votes, no ruling.
- Fresh, independent members every round, so no anchoring and no echo chamber.
- Five changed attempts, then a human. Never a fabricated fallback.
- The panel picks how, never whether.
- Proportional: no seat for a fact, a typo, a settled intent or a set that already fits.
