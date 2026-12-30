# Dispatch map

Built from the plays' front matter and checked by a test. Do not edit by hand: after editing a
play, run `python -m tests.pack.primer_index` from the repository root.

## Signals

| Signal | Fires when |
| --- | --- |
| `unknowns` | Key facts, causes or requirements are not known yet |
| `irreversible` | A step cannot easily be undone: data, merges, money, public posts |
| `many-items` | Many similar pieces of work share one pattern |
| `many-steps` | A long sequence where later steps depend on earlier ones |
| `outside-facts` | The answer depends on facts from outside sources |
| `delegating` | Work is handed to an agent, subagent or person |
| `options` | Several viable paths with conflicting criteria |
| `quality-bar` | "Done" needs evidence, not a feeling |
| `long-running` | The work spans sessions, hand-offs or days |
| `broken` | Something fails or behaves oddly and the cause is unclear |
| `mixed-inputs` | Inputs vary enough that one path will not fit all |
| `cost` | Tokens, time or money are a real constraint |
| `agent-design` | The task is designing an agent system itself (gates the agent plays) |

## Signal to plays

- **unknowns:** ask-early, check-the-source, explore-before-exploit, map-the-route, reuse-the-tools, show-the-reasoning, write-it-down
- **irreversible:** ask-early, connect-by-protocol, fence-the-risk, plan-for-failure, review-your-own
- **many-items:** chain-the-steps, fan-out-fan-in, learn-and-lock-in, measure-the-work, plan-for-failure, rank-the-work, reuse-the-tools, spend-to-stakes
- **many-steps:** aim-and-track, chain-the-steps, map-the-route, rank-the-work
- **outside-facts:** brief-without-bias, check-the-source, explore-before-exploit
- **delegating:** agree-the-handshake, brief-without-bias, connect-by-protocol, fence-the-risk, measure-the-work, sort-then-send, split-the-crew
- **options:** ask-early, brief-without-bias, explore-before-exploit, rank-the-work, show-the-reasoning, spend-to-stakes
- **quality-bar:** aim-and-track, measure-the-work, review-your-own
- **long-running:** aim-and-track, fan-out-fan-in, learn-and-lock-in, write-it-down
- **broken:** check-the-source, learn-and-lock-in, map-the-route, plan-for-failure, show-the-reasoning, write-it-down
- **mixed-inputs:** sort-then-send
- **cost:** sort-then-send, spend-to-stakes
- **agent-design:** agree-the-handshake, connect-by-protocol, split-the-crew

## Station to plays (+1 when the station is given)

- **ideate:** brief-without-bias, check-the-source, explore-before-exploit, map-the-route
- **draft:** aim-and-track, chain-the-steps, map-the-route, measure-the-work, rank-the-work, sort-then-send
- **iterate:** chain-the-steps, plan-for-failure, reuse-the-tools, review-your-own
- **deliver:** fence-the-risk, measure-the-work, review-your-own
- **investigate:** check-the-source, measure-the-work, show-the-reasoning
- **tidy:** learn-and-lock-in, write-it-down

## Plays

| Play | Family | Signals | Stations |
| --- | --- | --- | --- |
| agree-the-handshake | agent-systems | agent-design, delegating | - |
| aim-and-track | shape-the-work | many-steps, long-running, quality-bar | draft |
| ask-early | get-unstuck | unknowns, irreversible, options | - |
| brief-without-bias | keep-context-clean | delegating, outside-facts, options | ideate |
| chain-the-steps | run-the-work | many-steps, many-items | draft, iterate |
| check-the-source | keep-context-clean | outside-facts, unknowns, broken | ideate, investigate |
| connect-by-protocol | agent-systems | agent-design, delegating, irreversible | - |
| explore-before-exploit | get-unstuck | unknowns, options, outside-facts | ideate |
| fan-out-fan-in | run-the-work | many-items, long-running | - |
| fence-the-risk | prove-the-work | irreversible, delegating | deliver |
| learn-and-lock-in | keep-context-clean | long-running, broken, many-items | tidy |
| map-the-route | shape-the-work | many-steps, unknowns, broken | ideate, draft |
| measure-the-work | prove-the-work | quality-bar, many-items, delegating | draft, deliver, investigate |
| plan-for-failure | get-unstuck | irreversible, many-items, broken | iterate |
| rank-the-work | shape-the-work | many-steps, many-items, options | draft |
| reuse-the-tools | run-the-work | many-items, unknowns | iterate |
| review-your-own | prove-the-work | quality-bar, irreversible | iterate, deliver |
| show-the-reasoning | get-unstuck | options, broken, unknowns | investigate |
| sort-then-send | shape-the-work | mixed-inputs, cost, delegating | draft |
| spend-to-stakes | shape-the-work | cost, options, many-items | - |
| split-the-crew | agent-systems | agent-design, delegating | - |
| write-it-down | keep-context-clean | long-running, broken, unknowns | tidy |
