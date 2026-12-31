# 🎯 The Kill-Test Ledger: Guards, Gunned Down

> A test that has never failed is a rumour. A test you have watched fail, then pass, is evidence.

Every guard in this repo must be able to **fail** and must be able to **pass**. Failing means it goes
red under a named mutation applied outside the guard itself. Passing means it goes green on the
unmutated tree. A row needs both observations: one without the other is an uncontrolled experiment.

The idea is mutation testing's: judge a test suite by the faults it can detect
([DeMillo, Lipton & Sayward](sources.md#demillo-1978)). Coverage proves a line ran. A kill row proves
an assertion would notice if that line were wrong.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "15px", "primaryColor": "#FFF4D6", "primaryTextColor": "#1B2A41", "primaryBorderColor": "#1B2A41", "textColor": "#1B2A41", "lineColor": "#7C8BA1", "edgeLabelBackground": "#FFF4D6", "clusterBkg": "#1B2A41", "clusterBorder": "#FFD23F", "titleColor": "#FFD23F"}, "flowchart": {"diagramPadding": 8}}}%%
flowchart TB
    G(["a guard:<br/>a test that protects something"]):::link --> C{"Control: run it on<br/>the clean tree. Green?"}:::gate
    C -->|"no"| BAD1(["the guard cannot pass:<br/>fix the guard"]):::stop
    C -->|"yes"| M(["apply ONE named mutation,<br/>outside the guard's own file"]):::link
    M --> R{"Run it again. Red?"}:::gate
    R -->|"no: it survived"| BAD2(["the guard cannot fail,<br/>or the mutation missed:<br/>find out which"]):::stop
    R -->|"red, but 'did not run'"| BAD3(["not a kill: the mutation<br/>disabled the test itself"]):::stop
    R -->|"red: assertion failed"| OK[/"record the row:<br/>control green, mutated red"/]:::note
    OK --> RESTORE(["restore the tree<br/>before the next row"]):::ok
    classDef link fill:#0F6B5C,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef gate fill:#F5A142,color:#1B2A41,stroke:#1B2A41,stroke-width:2px
    classDef stop fill:#B3261E,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef ok fill:#1E7B34,color:#FFFFFF,stroke:#FFD23F,stroke-width:2px
    classDef note fill:#FFF4D6,color:#1B2A41,stroke:#1B2A41,stroke-width:1px
```

**How these were measured.**

- Rows 1 to 19 were first measured at the initial commit (v0.1.0) on Windows with Python 3.11,
  Spec Kit 1.3.0, Git Bash and PowerShell 7.
- Row 20 was found by CI.
- Rows 21 to 31 were added with the docs overhaul on 2026-11-05. In the same run, rows 1 to 18 and
  20 were re-measured and all held. Row 19 was re-measured on its own, because its test file was
  rewritten to add anchor checks.
- Rows 32 to 41 were added with the dogfood fixes on 2026-11-06. In the same run, rows 1 to 31
  were all re-measured and all held; row 20 was measured through its unit test for the flag.
  Rows 34, 38 and 41 drive the real Spec Kit.
- Rows 42 to 45 were added with proportional panels on 2026-11-06. In the same run, rows 1 to 41
  were all re-measured and all held.
- Rows 46 to 57 were added with the lane-contract fixes on 2026-11-06. In the same run, rows 1 to
  45 were all re-measured and all held.
- Rows 58 to 65 were added with the one-rule-one-place fixes on 2026-11-06. In the same run, rows 1
  to 57 were all re-measured and all held.
- Rows 66 to 99 were added with the citation verifier on 2026-11-06, each through a scripted
  harness that ran the control, applied the mutation, ran it again and restored the file from a
  byte copy, checking its hash. Rows 1 to 65 were not re-measured in that run; the full suite,
  e2e included, was green on the same tree.
- Rows 100 to 103 were added on 2026-11-06 with the review fixes to the verifier, through the same
  kind of harness: control green, mutation red, file restored byte-exact. Rows 1 to 99 were not
  re-measured in that run; the full suite was green on the same tree.
- Rows 104 and 105 were added on 2026-11-06 with the second round of review fixes, through the same
  harness. Row 70 was re-measured in that run, because its test lost a redundant assertion, and
  held. Rows 1 to 69 and 71 to 103 were not re-measured; the full suite was green on the same tree.
- Rows 106 to 120 were added on 2026-11-09 with the pre-publication fixes, through the same kind
  of harness. A mutated run counted as red only when pytest reported an assertion failure, not
  a collection error. Rows 1 to 105 were not re-measured; the full suite, e2e included, was
  green on the same tree.
- Rows 121 to 124 were added on 2026-11-10 when the workflows' actions were pinned to commits,
  through the same kind of harness. Each mutation edits a workflow file, never the test. Rows 1 to
  120 were not re-measured; the full suite was green on the same tree.
- Rows 125 to 132 were added on 2026-11-10 with the time-zone check, through the same kind of
  harness. Each mutation edits `tools/check_commit_timezone.py`, never a test. Rows 112 to 117 were
  not re-measured after their tests moved to the shared `tests/tools/git_history.py` helper, a
  change to how the tests build commits, not to what they assert; their ten tests stayed green.
- Rows 133 to 135 were added on 2026-11-10 with CODEOWNERS, through the same kind of harness. Each
  mutation edits `.github/CODEOWNERS`, never the test.
- Rows 136 to 142 were added on 2026-11-10 when CI started checking each push over only the
  commits it pushed, through the same kind of harness. Rows 136 to 140 edit
  `tools/commit_range.py`; rows 141 and 142 edit `ci.yml`. No mutation edits a test. Rows 1 to 135
  were not re-measured; the full suite was green on the same tree.
- Rows 143 to 149 were added on 2026-11-10 with the markdown board's Step 0 and the `AID-0` demo
  item, through the same kind of harness. Rows 143 to 147 edit `shared/board-adapters.md`; rows
  148 and 149 edit `templates/board.md`. No mutation edits a test. Rows 1 to 142 were not
  re-measured; the full suite was green on the same tree.
- Rows 183 to 220 were added on 2026-12-18 with the lane resume check, through a scripted harness: each mutation edits `resume-scan.py`, a pack prompt, the config template or the README, never a test; the control ran green, the mutation ran red on an assertion failure (no collection error), and the file was restored from a byte copy and its hash checked (row 219 goes red through the uncaught `ValueError` the guard exists to prevent, not through an `assert`). The harness turns bytecode caching off, because a same-length mutation (`==` to `!=`) otherwise left a stale compiled copy that failed the next control. Rows 1 to 182 were not re-measured; the full suite was green on the same tree.
- Rows 221 to 276 were added on 2026-12-18 with the push after each task, through the same scripted harness: each mutation edits `push-branch.py`, `resume-point.py`, the Iterate prompt, the lane contract, the config template, the README or the board guide, never a test; the control ran green, the mutation ran red, and the file was restored from a byte copy and its hash checked. Rows 221 to 276 were first measured against the first version of the tests, and 7 mutations survived it (a branch name starting with a dash, git's terminal prompt, a remote-side rejection, a comment at the left edge of the push section, task order, the exit 3 row's wording, and one equivalent change to the branch-switch command, which is not a guard and has no row). The tests were then strengthened and those mutations re-measured red; the other rows were not re-run after that. Rows 221 to 276 that go red through an uncaught exception instead of an `assert` are the ones whose guard is the handler itself: a gate that times out or cannot start, a push that times out, a missing tasks file, a detached HEAD, a settings line that is not JSON. Rows 1 to 220 were not re-measured; the full suite was green on the same tree.
- Rows 277 to 297 were added on 2026-12-18 with the review fixes to the push (a timeout on the push and on every git call, git run in English with ssh in batch mode, and the commit range told to each gate), measured the same way. One more mutation was tried and survived: dropping the `returncode == 0` check on the upstream lookup changes nothing with the git installed on the measuring box, because that git prints nothing to stdout when a branch has no upstream. The check stays as a guard against a git that echoes its argument, and has no row. Row 277: with the push timeout removed, the test's stand-in ssh sleeps 20 seconds and then exits, so git reports the remote unreadable and the push is recorded as unreachable instead of transient; the test goes red on that, after the wait. These rows were measured on Linux only; whether a stalled ssh child is also cut off on Windows is checked by the CI matrix and by the reviewer's own drill, not here.
- Rows 298 to 370 were added on 2026-12-18 with the crash-leftover set-aside, measured the same way: 78 mutations (76 in the main run, 2 more of the `--base` check afterwards) of `set-aside.py`, `push-branch.py`, the lane contract, the Assemble and Iterate prompts, and the board guide, each applied alone, never to a test. The control ran green once per run of mutations (the five test files it runs, for these guards, then had 216 passing tests) and each mutated run stopped at its first failure, so the test named is the first one that went red. Eight mutations were first measured as surviving or turned out to change nothing. Three were real gaps and are closed: the per-path reason for a lane with no areas, the per-path reason for a nested repository, and the guide's wording on a project with no gate; their tests were strengthened and the mutations re-measured red. Five have no row because they change no behaviour: `.*` for `*` inside one name (a name never holds a `/`); leaving `--literal-pathspecs` off the commit (git matches an exact name first and every change inside the areas is listed anyway; the flag stays as defence); removing the temporary worktree through git (the folder is deleted and pruned anyway); the `not base` half of the `--base` check (git rejects an empty revision too); and the leading-dash half of it (every value is followed by `^{commit}`, so git never reads it as an option). The two halves stay as defence. Row 370 was measured on its own afterwards. The measurement was interrupted twice by the background time limit; after each interruption every mutated file was compared with its original text and found restored, and the interrupted mutations were measured again from a clean tree. These rows were measured on Linux only; Windows and macOS run the same tests in CI, and the symlink tests skip where the platform cannot create one.
- Rows 371 to 389 were added on 2026-12-18 with the start check in Iterate, measured the same way: 19 mutations of `set-aside.py`, the Iterate prompt, the lane contract and the board guide, each applied alone, never to a test; the control ran green once, each mutated run stopped at its first failure, and every file was restored from a byte copy and its hash checked. All 19 went red on the first measurement. The drills in `tests/pack/test_iterate_start_check.py` have no row of their own: they run the documented start (the check, then START, then the start push) with the real scripts, and the only new pack behaviour they depend on is the path listing, which rows 371 to 374 cover. The order itself (the check before START and before the start push) is prose, so rows 375 to 377 guard the words, not an execution of Iterate. These rows were measured on Linux only.
- Rows 390 to 414 were added on 2026-12-18 with the ledger-name fixes (safe ledger fields, the real branch name on a refusal, named gates), measured the same way: 26 mutations of `push-branch.py`, `set-aside.py`, the lane contract, the config template, the README and the board guide, each applied alone, never to a test; the control ran green once, each mutated run stopped at its first failure, and every file was restored from a byte copy and its hash checked. 25 went red on the first measurement. One has no row because it changes no behaviour: dropping the `or 'HEAD'` fallback in the ledger writer, which no caller reaches with an empty name (an empty `--branch` is refused first and recorded as `HEAD` by the refusal itself); the fallback stays as defence. These rows were measured on Linux only.
- Rows 415 to 458 were added on 2026-12-18 with the lane rebuild from remote branches, measured the same way: 44 mutations of `rebuild-lanes.py`, `resume-scan.py` (the new `REBUILT` kind), the Assemble prompt, the lane contract and the board guide, each applied alone, never to a test; the control ran green once, each mutated run stopped at its first failure, and every file was restored from a byte copy and its hash checked. All 44 went red on the first measurement, after four tests were added that I expected the mutations to need (a branch is not blamed for what the default branch did after it left; an item id does not claim a longer-numbered branch; a branch deleted on the remote is not listed; a lane for a branch with odd characters is known the second time). The scan's behaviour before the new kind is pinned by a table of 13 ledger shapes that ran green before the scan changed. The prose rows guard wording, not an execution of Assemble. These rows were measured on Linux only.
- Rows 459 to 471 were added on 2026-12-31 with the changelog fragments, measured the same way: 13 mutations of `tools/fold_changelog.py`, each applied alone to a throwaway copy of the tree and never to a test, the guarding tests being `tests/tools/test_fold_changelog.py` and `tests/test_changelog_unreleased.py`; the control ran green before and after, and each file was restored with a byte compare. 11 went red on the first measurement. Two survived it: dropping the empty-entry check and dropping the empty-bullet check, because the empty-fragment rows only asserted that the fragment was refused and a second rule refused it anyway. The rows now name the rule that must fire, and both mutations went red. The real-state test of `CHANGELOG.md` stays green under row 470 (it is the vacuous case), which is why the synthetic rows exist and why row 470 is recorded against them. Dropping the section key of the read order (row 459) is caught only by the read-order row: the fold groups by section itself, so its output does not change.
- Rows 472 to 480 were added on 2026-12-31 with the placeholder key for a local floor alias, measured the same way: 9 mutations, each applied alone to a throwaway copy and to ONE spawn script at a time (so 18 runs: `spawn-lane.sh` and `spawn-lane.ps1`), never to a test; the control ran green before and after each group and each file was restored with a byte compare. All 18 went red on the first measurement, with the same guard in both scripts.
- Each mutation was applied alone, the guarding tests were run, and the tree was restored before
  the next row.

| # | Guard | Mutation (applied outside the guard) | Control | Mutated |
|---|---|---|---|---|
| 1 | `tests/test_no_pii.py::test_private_denylist_terms_are_absent` | a private denylist term appended to README.md | green | red |
| 2 | `tests/test_no_pii.py::test_no_real_looking_ticket_keys` | a made-up ticket key (`XYZ-` plus four digits) appended to README.md | green | red |
| 3 | `tests/test_no_pii.py::test_no_email_addresses` | a personal-domain email appended to the Draft stage | green | red |
| 4 | `tests/test_no_pii.py::test_no_home_directory_paths` | a Windows home-directory path appended to the Draft stage | green | red |
| 5 | `tests/pack/test_pack_contract.py::test_every_runtime_path_points_at_a_file_in_the_pack` | Draft references `.specify/extensions/aididit/shared/nope.md` | green | red |
| 6 | `tests/pack/test_pack_contract.py::test_every_command_token_resolves` | Draft uses an unknown `__SPECKIT_COMMAND_…__` token | green | red |
| 7 | `tests/pack/test_pack_contract.py::test_every_config_key_mentioned_exists_in_the_template` | Draft mentions an undefined `lanes.*` key | green | red |
| 8 | `tests/pack/test_pack_contract.py::test_every_command_file_in_the_pack_is_registered` | a new persona command file not added to `extension.yml` | green | red |
| 9 | `tests/pack/test_pack_contract.py::test_versions_agree_across_package_manifest_and_pyproject` | `extension.yml` version bumped alone | green | red |
| 10 | `tests/pack/test_pack_contract.py::test_each_command_is_well_formed` | an `allowed-tools` key added to Draft's frontmatter | green | red |
| 11 | `tests/features/install` | `specify init` skipped for a non-Spec Kit folder | green | red |
| 12 | `tests/features/install` | the existing-board check removed (board overwritten) | green | red |
| 13 | `tests/features/install` | `.specify/aididit/.gitignore` written without `lanes/` | green | red |
| 14 | `tests/features/install` | a failed `specify extension add` returns exit 0 | green | red |
| 15 | `tests/test_specify_locator.py` | the bundled `specify` next to the interpreter ignored | green | red |
| 16 | `tests/features/doctor` | git downgraded from required to optional | green | red |
| 17 | `tests/scripts -k bash` | `spawn-lane.sh` lane alphabet widened to upper case | green | red |
| 18 | `tests/scripts -k pwsh` | `spawn-lane.ps1` lane match made case-insensitive | green | red |
| 19 | `tests/test_doc_links.py::test_relative_links_resolve` | README link to `docs/walkthrough.md` renamed to a missing file | green | red |
| 20 | `tests/features/install` and `tests/e2e` run with no `claude` on PATH | `--ignore-agent-tools` absent from `specify init` (the shipped v0.1.0 tree, which failed CI) | green | red |
| 21 | `tests/test_diagrams.py::test_every_diagram_starts_with_the_house_init_line` | one diagram's `lineColor` nudged by one hex digit | green | red |
| 22 | `tests/test_diagrams.py::test_every_class_def_comes_from_the_house_palette` | one diagram's `stop` class recoloured by one hex digit | green | red |
| 23 | `tests/test_diagrams.py::test_every_class_a_diagram_uses_is_defined_in_it` | a panel node tagged `:::nope` | green | red |
| 24 | `tests/test_diagrams.py::test_no_diagram_paints_with_ad_hoc_styles` | a `style S fill:#000000` line added to a diagram | green | red |
| 25 | `tests/test_diagrams.py::test_every_diagram_is_a_flowchart` | a walkthrough diagram switched to `sequenceDiagram` | green | red |
| 26 | `tests/test_diagrams.py::test_house_text_is_readable_on_every_class` | the brand book's `ok` text turned green-on-green | green | red |
| 27 | `tests/test_diagrams.py::test_house_nodes_stand_out_on_every_github_theme` | the brand book's `link` outline set to its own fill colour | green | red |
| 28 | `tests/test_diagrams.py::test_house_lines_labels_and_groups_read_on_every_github_theme` | the brand book's `lineColor` faded to `#B0B8C4` | green | red |
| 29 | `tests/test_diagrams.py::test_every_stage_has_a_flow_in_the_stage_guide` | the Tidy heading in the stage guide renamed | green | red |
| 30 | `tests/test_doc_links.py::test_anchors_resolve` | a citation to `sources.md#no-such-source` | green | red |
| 31 | `tests/test_no_pii.py::test_no_email_addresses` | an email inside `docs/assets/banner.svg` | green | red |
| 32 | `tests/test_cli.py::test_everything_the_cli_prints_is_ascii` | the install message prints the dotted wordmark again | green | red |
| 33 | `tests/pack/test_pack_contract.py::test_no_command_claims_a_name_outside_the_packs_namespace` | `aliases: ["speckit.assemble"]` put back on Assemble | green | red |
| 34 | `tests/e2e/test_install_e2e.py::test_no_skill_is_created_outside_the_packs_namespace` | row 33's mutation, measured through a real install | green | red |
| 35 | `tests/pack/test_pack_contract.py::test_reference_files_name_commands_without_tokens` | the lane contract's link 1 written as a raw command token again | green | red |
| 36 | `tests/pack/test_pack_contract.py::test_every_canonical_command_name_is_a_real_command` | `/speckit.aididit.ideate` misspelt in the lifecycle guide | green | red |
| 37 | `tests/pack/test_pack_contract.py::test_spec_kit_renders_every_token_as_a_registered_command` | dogfood F-14's rename: `PR-PREP` changed to `PR_PREP` in Iterate | green | red |
| 38 | `tests/e2e/test_install_e2e.py::test_installed_guides_carry_no_raw_command_tokens` | row 35's mutation, measured through a real install | green | red |
| 39 | `tests/features/install/test_install.py::test_given_the_constitution_is_still_the_template_when_install_then_warns_to_write_it` | the template mark misspelt `[PROJECT NAME]` | green | red |
| 40 | `tests/features/install/test_install.py::test_given_a_written_constitution_when_install_then_no_constitution_warning` | the template check dropped, so any constitution warns | green | red |
| 41 | `tests/e2e/test_install_e2e.py::test_a_fresh_project_is_told_its_constitution_is_unwritten` | row 39's mutation, against the constitution `specify init` really writes | green | red |
| 42 | `tests/pack/test_proportional_panels.py::test_the_panel_guide_defines_each_proportionality_rule_exactly_once` | the `P5.` id dropped from its heading in the panel guide | green | red |
| 43 | `tests/pack/test_proportional_panels.py::test_every_pointer_to_a_rule_resolves` | Tidy's grooming step pointed at a rule `P6` that does not exist | green | red |
| 44 | `tests/pack/test_proportional_panels.py::test_every_panel_step_cites_the_rule_that_decides_it` | the `P3` citation removed from the retro's vet step | green | red |
| 45 | `tests/pack/test_proportional_panels.py::test_the_inline_runner_hands_off_the_contract_by_path` | the inline runner told to copy the lane contract into the prompt again | green | red |
| 46 | `tests/pack/test_contract_loops.py::test_the_contract_defines_each_term_in_the_section_its_pointers_name` | the merge check's definition renamed to `**Merge rule.**` | green | red |
| 47 | `tests/pack/test_contract_loops.py::test_every_pointer_to_a_contract_term_names_its_section` | Deliver's pointer to required checks changed from §7 to §6 | green | red |
| 48 | `tests/pack/test_contract_loops.py::test_every_traced_passage_points_at_the_term_that_closes_its_loop` | Investigate's pointer to the merge check removed | green | red |
| 49 | `tests/pack/test_contract_loops.py::test_pack_changes_go_upstream_and_project_files_go_to_a_claimed_lane` | upstream drafts sent to the handoff note instead of `upstream.md` | green | red |
| 50 | `tests/pack/test_contract_loops.py::test_no_rule_leaves_a_pack_change_to_a_later_lane` | the retro guide told again that a later lane applies a pack change | green | red |
| 51 | `tests/pack/test_contract_loops.py::test_the_merge_check_reads_the_host_not_the_message` | the merge check reads `mergeCommit` instead of `mergedAt` | green | red |
| 52 | `tests/pack/test_contract_loops.py::test_every_merged_message_goes_through_the_merge_check` | the lifecycle guide lets the human's "merged" start Investigate again | green | red |
| 53 | `tests/pack/test_contract_loops.py::test_merge_commit_sha_is_never_read_as_proof` | Investigate takes the merge SHA from `merge_commit_sha` | green | red |
| 54 | `tests/pack/test_contract_loops.py::test_every_clean_tree_gate_ignores_runtime_state` | Iterate's clean-tree gate stops ignoring runtime state | green | red |
| 55 | `tests/pack/test_contract_loops.py::test_lanes_never_commit_the_board_and_one_owner_does` | the contract lets lanes commit the board | green | red |
| 56 | `tests/pack/test_contract_loops.py::test_a_widening_is_checked_against_sibling_lanes_before_handoff` | the resume file's lane table drops allowed paths | green | red |
| 57 | `tests/pack/test_contract_loops.py::test_required_checks_are_never_an_empty_set` | an empty set of required checks treated as green | green | red |
| 58 | `tests/pack/test_one_rule_one_place.py::test_credential_shapes_are_listed_once` | the lane runner lists a credential shape (`AKIA`) of its own again | green | red |
| 59 | `tests/pack/test_one_rule_one_place.py::test_one_redaction_marker` | the secret rule redacts as `[REDACTED:<category>]` instead | green | red |
| 60 | `tests/pack/test_one_rule_one_place.py::test_the_secret_rule_redacts_first_and_refuses_only_when_that_fails` | the secret rule writes text that still matches after redaction | green | red |
| 61 | `tests/pack/test_one_rule_one_place.py::test_every_secret_scan_points_at_the_one_rule` | the board adapter scans by its own rule, not the secret scan | green | red |
| 62 | `tests/pack/test_one_rule_one_place.py::test_the_decision_record_carries_a_timestamp_not_a_date` | the decision record's `Recorded:` timestamp put back as a `Date:` | green | red |
| 63 | `tests/pack/test_one_rule_one_place.py::test_every_decision_recorder_points_at_the_one_format` | Ideate points at the panel guide for the decision-record format again | green | red |
| 64 | `tests/pack/test_one_rule_one_place.py::test_every_retro_commit_subject_has_the_one_shape` | Iterate's retro commit subject names the feature instead of the item | green | red |
| 65 | `tests/pack/test_one_rule_one_place.py::test_deliver_refreshes_the_body_by_pr_preps_rule` | Deliver refreshes the PR body after every commit again | green | red |
| 66 | `tests/scripts/test_verify_quote.py::test_every_quote_on_the_page_is_found` | the verifier's all-found branch reports MISSING | green | red |
| 67 | `tests/scripts/test_verify_quote.py::test_a_quote_that_is_not_on_the_page_is_missing` | the verifier reports every quote found | green | red |
| 68 | `tests/scripts/test_verify_quote.py::test_a_missed_positive_control_is_an_instrument_failure_even_when_quotes_match` | a missed positive control is not recorded as a failure | green | red |
| 69 | `tests/scripts/test_verify_quote.py::test_a_matched_negative_control_is_an_instrument_failure` | a matched negative control is not recorded as a failure | green | red |
| 70 | `tests/scripts/test_verify_quote.py::test_the_negative_control_is_fresh_nonsense_on_every_run` | the negative control is a fixed phrase | green | red |
| 71 | `tests/scripts/test_verify_quote.py::test_the_exit_codes_are_distinct_and_none_is_a_crash_code` | MISSING shares exit 1 with an uncaught Python exception | green | red |
| 72 | `tests/scripts/test_verify_quote.py::test_quotes_dashes_and_case_are_normalised` | the curly-quote and dash fold table is not applied | green | red |
| 73 | `tests/scripts/test_verify_quote.py::test_each_typographic_variant_folds_to_its_plain_form` | NFKC runs before the fold table, so a double prime becomes two primes | green | red |
| 74 | `tests/scripts/test_verify_quote.py::test_whitespace_is_normalised` | only runs of spaces collapse, not newlines or other whitespace | green | red |
| 75 | `tests/scripts/test_verify_quote.py::test_normalise_folds_every_variant_to_one_form` | leading and trailing whitespace kept | green | red |
| 76 | `tests/scripts/test_verify_quote.py::test_inline_markup_does_not_split_a_quote` | `em` treated as a block tag | green | red |
| 77 | `tests/scripts/test_verify_quote.py::test_block_tags_separate_words` | `p` dropped from the block tags | green | red |
| 78 | `tests/scripts/test_verify_quote.py::test_every_block_tag_separates_the_words_either_side` | `li` dropped from the block tags | green | red |
| 79 | `tests/scripts/test_verify_quote.py::test_an_inline_tag_joins_the_text_either_side` | `span` treated as a block tag | green | red |
| 80 | `tests/scripts/test_verify_quote.py::test_a_stray_closing_script_tag_does_not_hide_the_rest_of_the_page` | a stray closing tag drives the hidden depth negative | green | red |
| 81 | `tests/scripts/test_verify_quote.py::test_script_and_style_are_not_page_text` | `style` content counted as page text | green | red |
| 82 | `tests/scripts/test_verify_quote.py::test_a_json_ld_byline_counts_as_the_positive_control` | the control is matched against visible text only | green | red |
| 83 | `tests/scripts/test_verify_quote.py::test_a_control_written_with_an_entity_matches_the_decoded_text` | the control is matched against raw markup only | green | red |
| 84 | `tests/scripts/test_verify_quote.py::test_a_fetched_page_is_verified` | an `http://` source is read as a file path | green | red |
| 85 | `tests/scripts/test_verify_quote.py::test_the_served_charset_decodes_the_page` | the served charset is ignored | green | red |
| 86 | `tests/scripts/test_verify_quote.py::test_a_failed_fetch_is_an_instrument_failure_not_a_missing_quote` | `main` maps an unreadable source to MISSING | green | red |
| 87 | `tests/scripts/test_verify_quote.py::test_a_refused_connection_is_an_instrument_failure` | `main` maps an unreadable source to MISSING | green | red |
| 88 | `tests/scripts/test_verify_quote.py::test_an_unreadable_file_is_an_instrument_failure` | `main` maps an unreadable source to MISSING | green | red |
| 89 | `tests/scripts/test_verify_quote.py::test_a_pdf_is_an_instrument_failure_because_the_matcher_cannot_read_it` | a PDF is decoded as text | green | red |
| 90 | `tests/scripts/test_verify_quote.py::test_an_unexpected_crash_is_an_instrument_failure_never_missing` | only expected failures are caught, so a crash escapes `main` | green | red |
| 91 | `tests/scripts/test_verify_quote.py::test_a_quote_is_required` | `--quote` made optional | green | red |
| 92 | `tests/scripts/test_verify_quote.py::test_a_blank_phrase_is_a_usage_error_because_it_matches_every_page` | blank phrases accepted by both `--control` and `--quote` | green | red |
| 93 | `tests/scripts/test_verify_quote.py::test_a_real_process_returns_the_documented_exit_code[found]` | quotes printed as raw Unicode | green | red |
| 94 | `tests/scripts/test_verify_quote.py::test_a_real_process_returns_the_documented_exit_code[missing]` and `[instrument-failure]` | the script's entry point drops the exit code | green | red |
| 95 | `tests/pack/test_citation_verifier.py::test_the_panel_verifies_quotes_with_the_shipped_verifier` | the panel's section 3 shows a grep call instead of the verifier | green | red |
| 96 | `tests/pack/test_citation_verifier.py::test_a_non_verdict_exit_is_an_instrument_failure_wherever_the_panel_says_so` | the panel's section 7 failure row put back to its old wording | green | red |
| 97 | `tests/pack/test_citation_verifier.py::test_the_documented_exit_codes_match_the_script` | the script's MISSING code changes and the contract's does not | green | red |
| 98 | `tests/pack/test_citation_verifier.py::test_the_panel_guide_points_at_the_verifier_instead_of_restating_it` | the panel guide's Step 6 put back to its old wording | green | red |
| 99 | `tests/e2e/test_install_e2e.py::test_the_installed_citation_verifier_runs_where_the_panel_says_it_is` | the script shipped as `verify_quote.py` | green | red |
| 100 | `tests/scripts/test_verify_quote.py::test_a_control_found_only_in_markup_cannot_vouch_for_a_missing_quote` | a byline found only in a script's data lets a missing quote report MISSING | green | red |
| 101 | `tests/scripts/test_verify_quote.py::test_a_latin_1_label_decodes_as_windows_1252_the_way_browsers_read_it` | an `iso-8859-1` label decodes as Python's latin-1, not windows-1252 | green | red |
| 102 | `tests/scripts/test_verify_quote.py::test_a_charset_declared_in_the_page_decodes_a_file` | a charset declared in a `<meta>` tag is ignored | green | red |
| 103 | `tests/scripts/test_verify_quote.py::test_undecodable_bytes_cannot_vouch_for_a_missing_quote` | undecodable bytes in the page text let a missing quote report MISSING | green | red |
| 104 | `tests/pack/test_citation_verifier.py::test_a_missing_quote_under_passing_controls_is_a_verdict_however_many_are_missing` | the panel's section 7 row calls every quote missing an instrument failure again | green | red |
| 105 | `tests/pack/test_citation_verifier.py::test_a_missing_quote_under_passing_controls_is_a_verdict_however_many_are_missing` | section 3 calls a missing quote under passing controls a hypothesis, not a finding about the citation | green | red |
| 106 | `tests/tools/test_build_pack_zip.py::test_the_manifest_and_every_pack_file_sit_at_the_zip_root` | the zip nests the pack under an `aididit/` folder | green | red |
| 107 | `tests/tools/test_build_pack_zip.py::test_the_readme_and_licence_travel_with_the_pack` | the README and LICENSE are left out of the zip | green | red |
| 108 | `tests/tools/test_build_pack_zip.py::test_python_bytecode_never_ships` | the bytecode filter is removed, so `__pycache__` ships | green | red |
| 109 | `tests/tools/test_build_pack_zip.py::test_a_tag_that_disagrees_with_the_pack_version_builds_nothing` | a mismatched tag is reported but the zip is built anyway | green | red |
| 110 | `tests/tools/test_build_pack_zip.py::test_a_matching_tag_builds_the_zip_where_asked` | the tag's leading `v` is no longer stripped before comparing | green | red |
| 111 | `tests/e2e/test_install_e2e.py::test_spec_kit_installs_the_release_zip` | the zip nests the pack two folders deep, which the real Spec Kit rejects | green | red |
| 112 | `tests/tools/test_check_commit_identity.py::test_a_denylist_term_in_any_identity_field_is_a_leak` | the committer email is no longer compared | green | red |
| 113 | `tests/tools/test_check_commit_identity.py::test_a_denylist_term_in_any_identity_field_is_a_leak` | identity fields are compared without folding case | green | red |
| 114 | `tests/tools/test_check_commit_identity.py::test_a_leak_names_the_denylist_line_without_echoing_the_term` | a hit prints the matched term | green | red |
| 115 | `tests/tools/test_check_commit_identity.py::test_an_empty_denylist_refuses_to_pass` | an empty denylist passes | green | red |
| 116 | `tests/tools/test_check_commit_identity.py::test_only_commits_in_the_range_are_read` | the range is replaced by `--all` | green | red |
| 117 | `tests/tools/test_check_commit_identity.py::test_a_clean_history_passes_through_main` | a blank denylist line is treated as a term, which matches every field | green | red |
| 118 | `tests/pack/test_pack_contract.py::test_lane_workflow_asks_for_the_same_spec_kit_range_as_the_pack` | the lane workflow's Spec Kit range drops its `<2.0.0` cap | green | red |
| 119 | `tests/test_readme.py::test_the_quick_start_names_the_python_floor_before_the_install_command` | the README names Python 3.10 | green | red |
| 120 | `tests/test_no_pii.py::test_no_email_addresses` | the code of conduct names another address on the project's domain | green | red |
| 121 | `tests/test_ci_workflows.py::test_the_workflows_use_actions_at_all` | `release.yml` is renamed `release.yaml`, out of the guard's sight | green | red |
| 122 | `tests/test_ci_workflows.py::test_every_action_is_pinned_to_a_commit_with_its_release_named` | one `setup-uv` step goes back to the movable tag `@v10.3.3` | green | red |
| 123 | `tests/test_ci_workflows.py::test_every_action_is_pinned_to_a_commit_with_its_release_named` | one `setup-uv` step loses its `# v10.3.3` comment | green | red |
| 124 | `tests/test_ci_workflows.py::test_one_action_runs_the_same_commit_everywhere` | `release.yml` checks out with v6.1.0's commit while `ci.yml` uses v7.0.1's | green | red |
| 125 | `tests/tools/test_check_commit_timezone.py::test_a_project_date_with_a_local_offset_is_a_leak` | the committer date is no longer checked | green | red |
| 126 | `tests/tools/test_check_commit_timezone.py::test_project_commits_dated_in_utc_pass` | the offset is read as the whole raw date, so no project date is ever UTC | green | red |
| 127 | `tests/tools/test_check_commit_timezone.py::test_only_the_project_side_of_a_commit_is_held_to_utc` | a project address on either side holds both dates to UTC | green | red |
| 128 | `tests/tools/test_check_commit_timezone.py::test_a_contributor_keeps_their_own_time_zone` | every address counts as the project's | green | red |
| 129 | `tests/tools/test_check_commit_timezone.py::test_the_project_address_matches_in_any_letter_case` | the address is compared without folding case | green | red |
| 130 | `tests/tools/test_check_commit_timezone.py::test_a_hit_fails_without_printing_the_offset` | a hit prints the offset it found | green | red |
| 131 | `tests/tools/test_check_commit_timezone.py::test_a_clean_history_passes_through_main` | `main` fails even when nothing was found | green | red |
| 132 | `tests/tools/test_check_commit_timezone.py::test_only_commits_in_the_range_are_read` | the range is replaced by `--all` | green | red |
| 133 | `tests/test_codeowners.py::test_every_file_is_owned_by_the_maintainers_team` | the catch-all `*` rule becomes `/src/` | green | red |
| 134 | `tests/test_codeowners.py::test_every_owner_is_a_team_of_the_organization` | a person is added as an owner | green | red |
| 135 | `tests/test_codeowners.py::test_every_owner_is_a_team_of_the_organization` | an email address is added as an owner | green | red |
| 136 | `tests/tools/test_commit_range.py::test_a_pull_request_runs_from_its_base_to_its_head` | a pull request is checked from its head alone | green | red |
| 137 | `tests/tools/test_commit_range.py::test_a_push_runs_from_before_it_to_after_it` | a push is checked over all of `HEAD` again | green | red |
| 138 | `tests/tools/test_commit_range.py::test_a_push_that_creates_the_branch_runs_over_everything_it_reaches` | a push that creates the branch starts at the all-zeros commit | green | red |
| 139 | `tests/tools/test_commit_range.py::test_main_prints_the_range_of_the_event_file` | `main` ignores the event's last commit and prints a range ending at `HEAD` | green | red |
| 140 | `tests/tools/test_commit_range.py::test_a_commit_already_on_the_branch_is_not_judged_again` | a push is checked over everything its last commit reaches | green | red |
| 141 | `tests/test_ci_workflows.py::test_the_identity_job_checks_only_the_commits_the_event_brought` | the `identity` job goes back to setting its own range, `HEAD` on a push | green | red |
| 142 | `tests/test_ci_workflows.py::test_the_identity_job_checks_only_the_commits_the_event_brought` | the step that reads the range is removed | green | red |
| 143 | `tests/pack/test_board_setup.py::test_every_board_provider_states_its_step_0[markdown]` | the markdown provider's Step 0 is removed | green | red |
| 144 | `tests/pack/test_board_setup.py::test_every_board_provider_states_its_step_0[github]` | the github provider's Step 0 loses its label | green | red |
| 145 | `tests/pack/test_board_setup.py::test_every_board_provider_states_its_step_0[jira]` | the jira provider's Step 0 loses its label | green | red |
| 146 | `tests/pack/test_board_setup.py::test_the_markdown_step_0_seeds_a_missing_board_from_the_starter_template` | Step 0 copies from a template path that is not the starter board | green | red |
| 147 | `tests/pack/test_board_setup.py::test_the_markdown_step_0_seeds_a_missing_board_from_the_starter_template` | Step 0 no longer forbids overwriting an existing board | green | red |
| 148 | `tests/pack/test_board_setup.py::test_a_users_first_item_on_the_starter_board_is_aid_1` | the demo item goes back to `AID-1` | green | red |
| 149 | `tests/pack/test_board_setup.py::test_a_users_first_item_on_the_starter_board_is_aid_1` | a second demo item `AID-1` is added beside `AID-0` | green | red |
| 150 | `tests/test_repo_links.py::test_every_organisation_link_names_a_current_repository` | the package's Homepage goes back to the pre-rename repository name | green | red |
| 151 | `tests/test_repo_links.py::test_every_organisation_link_names_a_current_repository` | a link to an unknown repository is added to `CONTRIBUTING.md`, a file that never held one | green | red |
| 152 | `tests/test_security_workflow.py::test_the_secrets_job_reads_the_whole_history_and_fails_on_a_finding` | the secrets job checks out a shallow clone | green | red |
| 153 | `tests/test_security_workflow.py::test_the_secrets_job_reads_the_whole_history_and_fails_on_a_finding` | gitleaks runs without `--redact` | green | red |
| 154 | `tests/test_security_workflow.py::test_the_secrets_job_reads_the_whole_history_and_fails_on_a_finding` | gitleaks exits 0 on a finding | green | red |
| 155 | `tests/test_security_workflow.py::test_the_dependency_job_fails_on_a_high_or_critical_cve` | the gate ignores HIGH CVEs | green | red |
| 156 | `tests/test_security_workflow.py::test_the_dependency_job_fails_on_a_high_or_critical_cve` | the gate's Trivy run loses `--exit-code 1`, so it reports and passes | green | red |
| 157 | `tests/test_security_workflow.py::test_every_downloaded_scanner_is_pinned_and_checksum_verified` | Trivy is unpacked without its checksum check | green | red |
| 158 | `tests/test_security_workflow.py::test_every_downloaded_scanner_is_pinned_and_checksum_verified` | gitleaks floats to `latest` | green | red |
| 159 | `tests/test_security_workflow.py::test_every_downloaded_scanner_is_pinned_and_checksum_verified` | gitleaks is unpacked before its checksum is verified | green | red |
| 160 | `tests/test_security_workflow.py::test_the_scans_run_on_each_change_and_every_week` | the weekly schedule is removed | green | red |
| 161 | `tests/test_security_workflow.py::test_the_workflow_reads_only_except_where_it_uploads_results` | the workflow's default token can write contents | green | red |
| 162 | `tests/test_security_workflow.py::test_the_workflow_reads_only_except_where_it_uploads_results` | the secrets job also gets `actions: write` | green | red |
| 163 | `tests/test_security_workflow.py::test_dependabot_covers_every_package_manager_the_repository_uses` | Dependabot's `uv` entry is removed | green | red |
| 164 | `tests/test_release_workflow.py::test_the_zip_is_attested_after_it_is_built_and_before_it_is_published` | the attestation step is removed | green | red |
| 165 | `tests/test_release_workflow.py::test_the_zip_is_attested_after_it_is_built_and_before_it_is_published` | the attestation names every zip in `dist/` | green | red |
| 166 | `tests/test_release_workflow.py::test_the_zip_is_attested_after_it_is_built_and_before_it_is_published` | the release is published before the zip is attested | green | red |
| 167 | `tests/test_release_workflow.py::test_the_token_writes_only_what_the_release_needs` | the workflow's default token can write contents | green | red |
| 168 | `tests/test_release_workflow.py::test_the_token_writes_only_what_the_release_needs` | the job loses `id-token: write`, so it cannot sign | green | red |
| 169 | `tests/test_release_workflow.py::test_the_token_writes_only_what_the_release_needs` | the job loses `attestations: write`, so it cannot store the attestation | green | red |
| 170 | `tests/test_release_workflow.py::test_the_token_writes_only_what_the_release_needs` | the job also gets `packages: write` | green | red |
| 171 | `tests/test_ci_workflows.py::test_every_action_is_pinned_to_a_commit_with_its_release_named[release.yml:24]` | the attest action floats on its `v4` tag | green | red |
| 172 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[README.md#1]` | the README's lifecycle runs left to right again (2,080 px) | green | red |
| 173 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[docs/cli.md#4]` | one diagram's init line drops the 8 px padding (904 px) | green | red |
| 174 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[docs/lifecycle.md#3]` | the panel's four rulings go back onto one row (1,106 px) | green | red |
| 175 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[docs/stages.md#3]` | Mode B's four outcomes go back onto one row (1,002 px) | green | red |
| 176 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[docs/stages.md#7]` | Investigate's four verdicts go back onto one row (1,109 px) | green | red |
| 177 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[docs/panel.md#3]` | the triage staircase loses its aligned column (876 px) | green | red |
| 178 | `tests/test_diagrams.py::test_every_diagram_fits_the_github_column_without_shrinking[docs/panel.md#1]` | the four citation outcomes go back onto one row (879 px) | green | red |
| 179 | `tests/test_ci_workflows.py::test_one_test_leg_measures_every_diagram_and_cannot_skip` | the measuring step is deleted | green | red |
| 180 | `tests/test_ci_workflows.py::test_one_test_leg_measures_every_diagram_and_cannot_skip` | the measuring step no longer requires the measurement | green | red |
| 181 | `tests/test_ci_workflows.py::test_one_test_leg_measures_every_diagram_and_cannot_skip` | the measuring step runs without the `diagrams` group | green | red |
| 182 | `tests/test_ci_workflows.py::test_one_test_leg_measures_every_diagram_and_cannot_skip` | the measuring step moves to the Ubuntu leg | green | red |
| 183 | `tests/pack/test_resume_scan.py::test_a_link_that_started_and_never_finished_is_resumed` | in `resume-scan.py`: a cut-off link is reported as a missing next link instead of a resume | green | red |
| 184 | `tests/pack/test_resume_scan.py::test_a_link_cut_off_twice_in_a_row_is_asked_about_not_retried` | in `resume-scan.py`: the retry cap is one attempt too lax: a link cut off twice is retried | green | red |
| 185 | `tests/pack/test_resume_scan.py::test_a_delivered_lane_waits_for_the_merge_before_investigate` | in `resume-scan.py`: a Deliver that awaits the merge is treated as a handoff that never fired | green | red |
| 186 | `tests/pack/test_resume_scan.py::test_the_batch_size_never_exceeds_the_lane_cap_and_is_at_least_one` | in `resume-scan.py`: the batch size ignores the lane cap | green | red |
| 187 | `tests/pack/test_resume_scan.py::test_a_lane_that_was_asked_about_is_held_until_a_person_restarts_it` | in `resume-scan.py`: an ASKED entry no longer resets the cut-off count | green | red |
| 188 | `tests/pack/test_resume_scan.py::test_a_link_whose_process_is_still_alive_is_left_alone` | in `resume-scan.py`: a link whose process is alive is reported as cut off | green | red |
| 189 | `tests/pack/test_resume_scan.py::test_a_batch_size_without_a_lane_cap_is_used_as_given` | in `resume-scan.py`: the exit code stays 0 when a lane needs starting | green | red |
| 190 | `tests/pack/test_resume_scan.py::test_a_lane_that_ended_needs_nothing[FINISH` | in `resume-scan.py`: a lane declined at Ideate is no longer an ended lane | green | red |
| 191 | `tests/pack/test_resume_scan.py::test_a_lane_claimed_but_never_launched_starts_at_ideate` | in `resume-scan.py`: a lane folder with no entries and no prompt file is started at Ideate | green | red |
| 192 | `tests/pack/test_resume_scan.py::test_a_lane_that_was_asked_about_is_held_until_a_person_restarts_it` | in `resume-scan.py`: a lane already asked about is restarted instead of held | green | red |
| 193 | `tests/pack/test_contract_resume.py::test_the_lane_contract_defines_every_entry_kind_the_scan_reads` | in `lane-contract.md`: the lane contract stops defining the ASKED entry | green | red |
| 194 | `tests/pack/test_contract_resume.py::test_every_link_writes_start_first_and_finish_at_the_transition` | in `lane-contract.md`: the link-start rule names a different entry | green | red |
| 195 | `tests/pack/test_contract_resume.py::test_assemble_checks_for_cut_off_lanes_before_it_claims_new_work` | in the Assemble stage: Phase 0e loses its name | green | red |
| 196 | `tests/pack/test_contract_resume.py::test_a_link_cut_off_twice_is_asked_about_never_retried` | in the Assemble stage: the ASK row tells Assemble to retry | green | red |
| 197 | `tests/pack/test_contract_resume.py::test_assemble_says_what_to_do_with_every_action_the_scan_prints` | in the Assemble stage: the HELD action is no longer explained in Phase 0 | green | red |
| 198 | `tests/pack/test_contract_resume.py::test_the_runner_resumes_from_the_same_prompt_file_in_bounded_batches` | in `lane-runner.md`: the bounded wait before the next batch is removed | green | red |
| 199 | `tests/pack/test_contract_resume.py::test_the_runner_resumes_from_the_same_prompt_file_in_bounded_batches` | in `lane-runner.md`: the pacing signal changes from the START entry to a log file | green | red |
| 200 | `tests/pack/test_contract_resume.py::test_the_batch_size_is_a_config_key_with_one_default_in_the_template_and_the_readme` | in the config template: the template default exceeds the lane cap and disagrees with the README | green | red |
| 201 | `tests/pack/test_contract_resume.py::test_the_batch_size_is_a_config_key_with_one_default_in_the_template_and_the_readme` | in `README.md`: the README states a different default than the template | green | red |
| 202 | `tests/pack/test_resume_scan.py::test_on_windows_the_probe_asks_the_system_and_never_sends_a_signal` | in `resume-scan.py`: Windows takes the signal-0 path, which is Ctrl+C there and not a liveness probe | green | red |
| 203 | `tests/pack/test_resume_scan.py::test_on_windows_the_probe_asks_the_system_and_never_sends_a_signal` | in `resume-scan.py`: a Windows process that has exited is reported alive | green | red |
| 204 | `tests/pack/test_resume_scan.py::test_on_windows_a_process_that_exited_or_cannot_be_opened_is_not_alive` | in `resume-scan.py`: a Windows process that cannot be opened is reported alive | green | red |
| 205 | `tests/pack/test_resume_scan.py::test_a_process_we_may_not_signal_still_counts_as_alive` | in `resume-scan.py`: a live process we may not signal is reported dead | green | red |
| 206 | `tests/pack/test_resume_scan.py::test_a_pid_that_cannot_exist_is_not_alive_and_never_signals_a_group` | in `resume-scan.py`: pid 0 is probed, which signals the whole process group | green | red |
| 207 | `tests/pack/test_resume_scan.py::test_a_recorded_boot_marker_must_match_the_current_one` | in `resume-scan.py`: a missing boot marker matches | green | red |
| 208 | `tests/pack/test_resume_scan.py::test_a_recorded_boot_marker_must_match_the_current_one` | in `resume-scan.py`: a boot marker from another boot matches | green | red |
| 209 | `tests/pack/test_resume_scan.py::test_a_windows_boot_time_may_drift_by_a_minute_but_no_more` | in `resume-scan.py`: a Windows boot time from any other boot matches | green | red |
| 210 | `tests/pack/test_resume_scan.py::test_a_live_pid_from_an_earlier_boot_is_not_the_link_that_was_running` | in `resume-scan.py`: a live pid is trusted without checking the boot it was recorded in | green | red |
| 211 | `tests/pack/test_resume_scan.py::test_the_boot_marker_comes_from_the_platforms_own_source` | in `resume-scan.py`: the Linux boot marker is a constant | green | red |
| 212 | `tests/pack/test_resume_scan.py::test_a_boot_marker_that_cannot_be_read_is_empty` | in `resume-scan.py`: an unreadable macOS boot time gets a marker that matches every other unreadable one | green | red |
| 213 | `tests/pack/test_resume_scan.py::test_the_boot_marker_flag_prints_it_or_says_it_could_not` | in `resume-scan.py`: --boot-id exits 0 when it has no marker to print | green | red |
| 214 | `tests/pack/test_resume_scan.py::test_the_scan_resumes_a_lane_whose_recorded_pid_now_belongs_to_another_process` | in `resume-scan.py`: the recorded boot marker is ignored | green | red |
| 215 | `tests/pack/test_contract_resume.py::test_the_lane_contract_records_the_boot_marker_and_distrusts_an_entry_without_one` | in `lane-contract.md`: the lane contract's SPAWNED entry loses its boot field | green | red |
| 216 | `tests/pack/test_contract_resume.py::test_the_lane_contract_records_the_boot_marker_and_distrusts_an_entry_without_one` | in `lane-contract.md`: the lane contract stops saying an entry without a boot marker is not running | green | red |
| 217 | `tests/pack/test_contract_resume.py::test_the_runner_writes_the_boot_marker_with_every_spawned_entry` | in `lane-runner.md`: the runner says an entry without a boot marker counts as running | green | red |
| 218 | `tests/pack/test_contract_resume.py::test_assemble_writes_the_start_marker_before_it_scans_again` | in the Assemble stage: Phase 0e says to write the START entry after the next scan | green | red |
| 219 | `tests/pack/test_resume_scan.py::test_a_boot_marker_that_does_not_parse_is_not_the_same_boot` | in `resume-scan.py`: a malformed Windows boot marker raises instead of being treated as another boot | green | red |
| 220 | `tests/pack/test_resume_scan.py::test_a_boot_marker_that_does_not_parse_is_not_the_same_boot` | in `resume-scan.py`: a malformed Windows boot marker matches the current boot | green | red |
| 221 | `tests/pack/test_push_branch.py::test_the_default_branch_is_never_pushed` | in `push-branch.py`: the default branch is pushed | green | red |
| 222 | `tests/pack/test_push_branch.py::test_the_remotes_own_default_branch_name_decides_not_the_word_main` | in `push-branch.py`: the remote's own default-branch name is ignored in favour of main or master | green | red |
| 223 | `tests/pack/test_push_branch.py::test_master_is_a_default_branch_when_the_remote_does_not_say` | in `push-branch.py`: master is no longer treated as a default branch when the remote does not say | green | red |
| 224 | `tests/pack/test_push_branch.py::test_a_detached_head_is_never_pushed` | in `push-branch.py`: a detached HEAD is pushed | green | red |
| 225 | `tests/pack/test_push_branch.py::test_a_branch_name_that_could_be_a_forced_refspec_is_refused` | in `push-branch.py`: a branch name that reads as a forced refspec is accepted | green | red |
| 226 | `tests/pack/test_push_branch.py::test_a_branch_name_that_could_be_a_forced_refspec_is_refused` | in `push-branch.py`: a branch name that starts with a dash is accepted | green | red |
| 227 | `tests/pack/test_push_branch.py::test_with_no_gate_configured_nothing_is_pushed` | in `push-branch.py`: with no gate configured the push goes ahead (fails open) | green | red |
| 228 | `tests/pack/test_push_branch.py::test_with_no_gate_configured_nothing_is_pushed` | in `push-branch.py`: allow_ungated is on whatever the setting says | green | red |
| 229 | `tests/pack/test_push_branch.py::test_an_explicit_opt_out_pushes_without_a_gate_and_the_ledger_says_so` | in `push-branch.py`: an ungated push is not marked gate=none | green | red |
| 230 | `tests/pack/test_push_branch.py::test_a_gate_that_fails_halts_the_push_and_its_output_is_never_recorded` | in `push-branch.py`: a failing gate does not stop the push | green | red |
| 231 | `tests/pack/test_push_branch.py::test_a_gate_that_runs_too_long_counts_as_failed` | in `push-branch.py`: a gate that times out is not a halt | green | red |
| 232 | `tests/pack/test_push_branch.py::test_a_gate_whose_program_is_missing_counts_as_failed` | in `push-branch.py`: a gate whose program is missing is not a halt | green | red |
| 233 | `tests/pack/test_push_branch.py::test_a_gate_that_fails_halts_the_push_and_its_output_is_never_recorded` | in `push-branch.py`: gate output is no longer captured, so it reaches the terminal and the log | green | red |
| 234 | `tests/pack/test_push_branch.py::test_every_gate_must_pass_including_one_given_on_the_command_line` | in `push-branch.py`: gates given on the command line are dropped | green | red |
| 235 | `tests/pack/test_push_branch.py::test_the_gate_timeout_can_be_given_on_the_command_line` | in `push-branch.py`: the command-line gate timeout is ignored | green | red |
| 236 | `tests/pack/test_push_branch.py::test_the_push_names_one_branch_and_never_carries_a_forbidden_flag` | in `push-branch.py`: -u is added on every push | green | red |
| 237 | `tests/pack/test_push_branch.py::test_the_first_push_sets_the_upstream_and_the_next_one_carries_on` | in `push-branch.py`: the first push never sets the upstream | green | red |
| 238 | `tests/pack/test_push_branch.py::test_a_diverged_remote_means_stop_and_ask_and_nothing_is_forced` | in `push-branch.py`: the push is forced | green | red |
| 239 | `tests/pack/test_push_branch.py::test_a_diverged_remote_means_stop_and_ask_and_nothing_is_forced` | in `push-branch.py`: the push uses a + refspec | green | red |
| 240 | `tests/pack/test_push_branch.py::test_the_push_names_one_branch_and_never_carries_a_forbidden_flag` | in `push-branch.py`: the push carries every tag | green | red |
| 241 | `tests/pack/test_push_branch.py::test_the_push_names_one_branch_and_never_carries_a_forbidden_flag` | in `push-branch.py`: git may stop and wait for a password on the terminal | green | red |
| 242 | `tests/pack/test_push_branch.py::test_a_rejection_wins_over_wording_that_looks_transient` | in `push-branch.py`: a rejection that looks transient is retried instead of asked about | green | red |
| 243 | `tests/pack/test_push_branch.py::test_a_rejection_wins_over_wording_that_looks_transient` | in `push-branch.py`: a remote-side rejection is not recognised | green | red |
| 244 | `tests/pack/test_push_branch.py::test_only_an_unreachable_or_transient_failure_is_recorded_and_retried` | in `push-branch.py`: an unrecognised failure is recorded and retried instead of asked about | green | red |
| 245 | `tests/pack/test_push_branch.py::test_a_push_that_takes_too_long_is_recorded_as_transient` | in `push-branch.py`: a push that never returns hangs the lane | green | red |
| 246 | `tests/pack/test_push_branch.py::test_a_failed_push_stops_the_lane_in_strict_mode` | in `push-branch.py`: --strict no longer fails a push that did not go through | green | red |
| 247 | `tests/pack/test_push_branch.py::test_an_unreachable_remote_is_recorded_and_the_next_push_repairs_it` | in `push-branch.py`: a failed push stops the lane even when it is not strict | green | red |
| 248 | `tests/pack/test_push_branch.py::test_a_diverged_remote_means_stop_and_ask_and_nothing_is_forced` | in `push-branch.py`: a rejected push exits 0 and the lane carries on | green | red |
| 249 | `tests/pack/test_push_branch.py::test_a_malformed_push_setting_is_an_error_not_a_default` | in `push-branch.py`: a malformed allow_ungated reads as false instead of halting | green | red |
| 250 | `tests/pack/test_push_branch.py::test_a_malformed_push_setting_is_an_error_not_a_default` | in `push-branch.py`: text after the gate list is ignored | green | red |
| 251 | `tests/pack/test_push_branch.py::test_a_malformed_gate_setting_halts_the_push` | in `push-branch.py`: a malformed gate list is accepted | green | red |
| 252 | `tests/pack/test_push_branch.py::test_a_finished_task_reaches_the_remote_and_is_recorded` | in `push-branch.py`: the ledger folder is not created | green | red |
| 253 | `tests/pack/test_push_branch.py::test_a_run_outside_a_repository_is_an_error_not_a_push` | in `push-branch.py`: a run outside a repository is not an error | green | red |
| 254 | `tests/pack/test_push_branch.py::test_the_push_settings_are_read_from_the_projects_config` | in `push-branch.py`: settings outside the push section are read as push settings | green | red |
| 255 | `tests/pack/test_push_branch.py::test_a_comment_at_the_left_edge_does_not_end_the_push_section` | in `push-branch.py`: a comment line ends the push section | green | red |
| 256 | `tests/pack/test_push_branch.py::test_a_finished_task_reaches_the_remote_and_is_recorded` | in `push-branch.py`: the ledger line loses its branch | green | red |
| 257 | `tests/pack/test_push_branch.py::test_a_finished_task_reaches_the_remote_and_is_recorded` | in `push-branch.py`: the ledger line carries only a date | green | red |
| 258 | `tests/pack/test_resume_point.py::test_tasks_are_taken_in_file_order_not_numeric_order` | in `resume-point.py`: tasks are taken in numeric order rather than file order | green | red |
| 259 | `tests/pack/test_resume_point.py::test_the_first_unfinished_task_is_named_with_the_counts` | in `resume-point.py`: every task reads as unfinished | green | red |
| 260 | `tests/pack/test_resume_point.py::test_the_first_unfinished_task_is_named_with_the_counts` | in `resume-point.py`: a Definition-of-Done box counts as a task | green | red |
| 261 | `tests/pack/test_resume_point.py::test_main_exits_one_when_nothing_is_left` | in `resume-point.py`: a finished story exits 0 like an unfinished one | green | red |
| 262 | `tests/pack/test_resume_point.py::test_main_exits_two_for_a_missing_file_and_for_a_file_with_no_tasks` | in `resume-point.py`: a file with no tasks reads as a finished story | green | red |
| 263 | `tests/pack/test_resume_point.py::test_main_exits_two_for_a_missing_file_and_for_a_file_with_no_tasks` | in `resume-point.py`: a missing file is a crash instead of an error line | green | red |
| 264 | `tests/pack/test_contract_push.py::test_a_fresh_clone_recovers_the_branch_and_reads_the_checkboxes_from_the_remote` | in the Iterate stage: a fresh clone is said to need a handoff note | green | red |
| 265 | `tests/pack/test_contract_push.py::test_every_finished_task_ends_with_a_push_and_a_task_is_not_finished_until_it_is_pushed` | in the Iterate stage: a task is finished at commit, not at push | green | red |
| 266 | `tests/pack/test_contract_push.py::test_an_unreachable_remote_is_recorded_and_the_lane_keeps_working` | in the Iterate stage: a failed save is not said to be retried at the next task | green | red |
| 267 | `tests/pack/test_contract_push.py::test_a_diverged_or_unrecognised_failure_means_stop_and_ask_never_force_never_merge` | in the Iterate stage: a diverged branch may be forced (the exit 3 row no longer says never force or merge) | green | red |
| 268 | `tests/pack/test_contract_push.py::test_the_failure_modes_and_the_self_check_cover_the_push` | in the Iterate stage: the self-check no longer asks about pushes | green | red |
| 269 | `tests/pack/test_contract_push.py::test_iterate_pushes_once_before_the_first_task_so_drafts_artifacts_are_saved` | in the Iterate stage: Iterate pushes only after task 1, so Draft is not saved | green | red |
| 270 | `tests/pack/test_contract_push.py::test_the_lane_contract_lists_the_push_entries_and_says_the_scan_ignores_them` | in `lane-contract.md`: the contract says the scan reads the push entries | green | red |
| 271 | `tests/pack/test_contract_push.py::test_the_lane_contract_lists_the_push_entries_and_says_the_scan_ignores_them` | in `lane-contract.md`: the lane contract stops defining PUSHBLOCKED | green | red |
| 272 | `tests/pack/test_contract_push.py::test_the_template_ships_with_no_gate_and_the_opt_out_off` | in the config template: the template ships with the opt-out on | green | red |
| 273 | `tests/pack/test_contract_push.py::test_the_template_ships_with_no_gate_and_the_opt_out_off` | in the config template: the template ships with a gate that checks nothing | green | red |
| 274 | `tests/pack/test_contract_push.py::test_the_template_ships_with_no_gate_and_the_opt_out_off` | in the config template: the template timeout disagrees with the script and the README | green | red |
| 275 | `tests/pack/test_contract_push.py::test_the_readme_lists_each_push_setting_with_the_template_default` | in the README: the README states the opt-out is on by default | green | red |
| 276 | `tests/pack/test_contract_push.py::test_the_guide_says_how_to_work_out_what_a_pre_pr_push_costs_without_naming_a_repository` | in the board guide: the guide no longer says how to work out a pre-PR push cost | green | red |
| 277 | `tests/pack/test_push_branch.py::test_a_remote_that_never_answers_is_cut_off_and_recorded_as_transient` | in `push-branch.py`: the push has no timeout, so a remote that never answers holds the lane | green | red |
| 278 | `tests/pack/test_push_branch.py::test_every_git_call_has_a_timeout_and_runs_in_english_without_prompts` | in `push-branch.py`: the short git calls have no timeout | green | red |
| 279 | `tests/pack/test_push_branch.py::test_a_git_call_that_does_not_answer_halts_the_push` | in `push-branch.py`: a short git call that does not answer is not a halt | green | red |
| 280 | `tests/pack/test_push_branch.py::test_every_git_call_has_a_timeout_and_runs_in_english_without_prompts` | in `push-branch.py`: git runs in the machine's language, so its messages stop matching | green | red |
| 281 | `tests/pack/test_push_branch.py::test_ssh_never_waits_for_a_passphrase_or_a_host_key_answer` | in `push-branch.py`: ssh may stop and wait for a passphrase or a host-key answer | green | red |
| 282 | `tests/pack/test_push_branch.py::test_an_ssh_command_the_caller_chose_is_left_alone` | in `push-branch.py`: the caller's own ssh command is overridden | green | red |
| 283 | `tests/pack/test_push_branch.py::test_a_git_ssh_program_the_caller_chose_is_left_alone` | in `push-branch.py`: the caller's GIT_SSH program is overridden | green | red |
| 284 | `tests/pack/test_push_branch.py::test_a_git_call_that_does_not_answer_halts_the_push` | in `push-branch.py`: the project's core.sshCommand is overridden | green | red |
| 285 | `tests/pack/test_push_branch.py::test_ssh_never_waits_for_a_passphrase_or_a_host_key_answer` | in `push-branch.py`: the default ssh command can prompt | green | red |
| 286 | `tests/pack/test_push_branch.py::test_an_unreachable_remote_is_recorded_and_the_next_push_repairs_it` | in `push-branch.py`: git's message is not read back, so every failure reads as unrecognised | green | red |
| 287 | `tests/pack/test_push_branch.py::test_a_gate_is_told_what_is_about_to_leave_the_machine` | in `push-branch.py`: a gate is not told the range in its environment | green | red |
| 288 | `tests/pack/test_push_branch.py::test_a_gate_is_told_what_is_about_to_leave_the_machine` | in `push-branch.py`: a gate's {range} argument is not replaced | green | red |
| 289 | `tests/pack/test_push_branch.py::test_the_range_falls_back_to_master_and_then_to_the_whole_branch` | in `push-branch.py`: with no known base the range is a malformed `..branch` | green | red |
| 290 | `tests/pack/test_push_branch.py::test_the_range_falls_back_to_master_and_then_to_the_whole_branch` | in `push-branch.py`: with no known base the gate is told nothing | green | red |
| 291 | `tests/pack/test_push_branch.py::test_a_gate_is_told_what_is_about_to_leave_the_machine` | in `push-branch.py`: a branch with an upstream is ranged from the remote's default branch instead | green | red |
| 292 | `tests/pack/test_push_branch.py::test_every_git_call_has_a_timeout_and_runs_in_english_without_prompts` | in `push-branch.py`: the push has no timeout unless the caller gives one | green | red |
| 293 | `tests/pack/test_contract_push.py::test_iterate_says_gates_are_told_the_range_and_that_git_calls_are_timed_out` | in the Iterate stage: Iterate names a different variable than the script sets | green | red |
| 294 | `tests/pack/test_contract_push.py::test_iterate_says_gates_are_told_the_range_and_that_git_calls_are_timed_out` | in the Iterate stage: Iterate says the short git calls have no timeout | green | red |
| 295 | `tests/pack/test_contract_push.py::test_iterate_says_gates_are_told_the_range_and_that_git_calls_are_timed_out` | in the Iterate stage: Iterate no longer says a git call that does not answer is a hard halt | green | red |
| 296 | `tests/pack/test_contract_push.py::test_the_template_shows_a_gate_that_scans_only_the_range_being_pushed` | in the config template: the template's example gate scans the whole history | green | red |
| 297 | `tests/pack/test_contract_push.py::test_the_template_shows_a_gate_that_scans_only_the_range_being_pushed` | in the config template: the template's gate example is called checked when it was not | green | red |
| 298 | `tests/pack/test_set_aside.py::test_a_rename_that_leaves_the_areas_stops_and_asks` | in `set-aside.py`: everything is inside the allowed areas | green | red |
| 299 | `tests/pack/test_set_aside.py::test_with_no_allowed_paths_anywhere_everything_is_outside` | in `set-aside.py`: a lane with no allowed areas is told it is outside them, not that it has none | green | red |
| 300 | `tests/pack/test_set_aside.py::test_a_symlink_leftover_is_outside_even_inside_an_allowed_folder` | in `set-aside.py`: a symlink on disk is a plain leftover | green | red |
| 301 | `tests/pack/test_set_aside.py::test_a_staged_symlink_entry_is_outside_without_needing_a_real_symlink` | in `set-aside.py`: a symlink recorded in git is a plain leftover | green | red |
| 302 | `tests/pack/test_set_aside.py::test_a_submodule_change_is_outside` | in `set-aside.py`: a submodule change is a plain leftover | green | red |
| 303 | `tests/pack/test_set_aside.py::test_a_path_that_resolves_outside_the_repository_without_a_symlink_is_outside` | in `set-aside.py`: a path that resolves outside the repository is a plain leftover | green | red |
| 304 | `tests/pack/test_set_aside.py::test_a_nested_repository_is_outside` | in `set-aside.py`: a nested repository is a plain leftover | green | red |
| 305 | `tests/pack/test_set_aside.py::test_a_name_that_is_not_a_plain_repo_path_is_outside` | in `set-aside.py`: an unsafe path name is a plain leftover | green | red |
| 306 | `tests/pack/test_set_aside.py::test_a_name_that_is_not_a_plain_repo_path_is_outside` | in `set-aside.py`: an absolute path, a drive letter or a backslash is a safe path | green | red |
| 307 | `tests/pack/test_set_aside_areas.py::test_an_unsafe_path_never_matches_even_the_widest_glob` | in `set-aside.py`: a path with .. in it is a safe path | green | red |
| 308 | `tests/pack/test_set_aside_areas.py::test_the_glob_rules_of_the_contract` | in `set-aside.py`: glob matching ignores case | green | red |
| 309 | `tests/pack/test_set_aside_areas.py::test_the_glob_rules_of_the_contract` | in `set-aside.py`: a trailing ** matches the folder itself | green | red |
| 310 | `tests/pack/test_set_aside_areas.py::test_the_glob_rules_of_the_contract` | in `set-aside.py`: ** needs at least one folder | green | red |
| 311 | `tests/pack/test_set_aside_areas.py::test_the_glob_rules_of_the_contract` | in `set-aside.py`: a trailing / matches nothing below | green | red |
| 312 | `tests/pack/test_set_aside_areas.py::test_the_glob_rules_of_the_contract` | in `set-aside.py`: a glob matches any path it is a prefix of | green | red |
| 313 | `tests/pack/test_set_aside.py::test_a_handoff_line_with_only_a_placeholder_falls_back_to_the_kickoff` | in `set-aside.py`: an unfilled <globs> placeholder is an allowed path | green | red |
| 314 | `tests/pack/test_set_aside_areas.py::test_the_handoff_line_is_split_on_commas_and_whitespace` | in `set-aside.py`: quotes and backticks stay in a glob | green | red |
| 315 | `tests/pack/test_set_aside.py::test_leftovers_inside_the_areas_are_committed_pushed_and_the_tree_is_left_clean` | in `set-aside.py`: globs separated by spaces are one glob | green | red |
| 316 | `tests/pack/test_set_aside.py::test_a_handoff_line_with_only_a_placeholder_falls_back_to_the_kickoff` | in `set-aside.py`: an empty handoff line stops the fallback to the kickoff | green | red |
| 317 | `tests/pack/test_set_aside.py::test_the_wrong_branch_a_detached_head_and_an_unknown_branch_stop_and_ask` | in `set-aside.py`: --branch is ignored | green | red |
| 318 | `tests/pack/test_set_aside.py::test_a_dirty_tree_with_no_crash_on_record_is_the_old_stop_and_nothing_moves` | in `set-aside.py`: leftovers are set aside with no crash on record | green | red |
| 319 | `tests/pack/test_set_aside.py::test_a_conflicted_path_stops_and_asks` | in `set-aside.py`: conflicted paths are set aside | green | red |
| 320 | `tests/pack/test_set_aside.py::test_a_rename_that_leaves_the_areas_stops_and_asks` | in `set-aside.py`: a leftover outside the areas is set aside with the rest | green | red |
| 321 | `tests/pack/test_set_aside.py::test_a_crash_branch_name_that_already_exists_stops_and_asks` | in `set-aside.py`: an existing crash branch name is reused | green | red |
| 322 | `tests/pack/test_set_aside.py::test_an_operation_in_progress_stops_and_asks_and_moves_nothing` | in `set-aside.py`: a merge or rebase in progress does not stop the set-aside | green | red |
| 323 | `tests/pack/test_set_aside.py::test_an_operation_in_progress_stops_and_asks_and_moves_nothing` | in `set-aside.py`: a rebase through apply does not stop the set-aside | green | red |
| 324 | `tests/pack/test_set_aside.py::test_a_stale_index_lock_stops_and_asks` | in `set-aside.py`: a stale index lock does not stop the set-aside | green | red |
| 325 | `tests/pack/test_set_aside.py::test_the_wrong_branch_a_detached_head_and_an_unknown_branch_stop_and_ask` | in `set-aside.py`: a detached HEAD does not stop the set-aside | green | red |
| 326 | `tests/pack/test_set_aside.py::test_the_wrong_branch_a_detached_head_and_an_unknown_branch_stop_and_ask` | in `set-aside.py`: an unknown lane branch does not stop the set-aside | green | red |
| 327 | `tests/pack/test_set_aside.py::test_the_wrong_branch_a_detached_head_and_an_unknown_branch_stop_and_ask` | in `set-aside.py`: a different branch from the handoff's does not stop the set-aside | green | red |
| 328 | `tests/pack/test_set_aside.py::test_a_pre_commit_hook_that_rejects_half_written_code_does_not_block_the_set_aside` | in `set-aside.py`: a failing pre-commit hook blocks the set-aside | green | red |
| 329 | `tests/pack/test_set_aside.py::test_the_ledger_holds_the_sha_before_the_lane_tree_is_touched_again_and_nothing_destructive_runs` | in `set-aside.py`: file names are read as pathspecs when adding | green | red |
| 330 | `tests/pack/test_set_aside.py::test_a_rename_inside_the_areas_is_set_aside_with_both_names` | in `set-aside.py`: the old name of a staged rename is added and the add fails | green | red |
| 331 | `tests/pack/test_set_aside.py::test_a_commit_that_fails_loses_nothing_and_stops` | in `set-aside.py`: a failed commit leaves the lane on the crash branch | green | red |
| 332 | `tests/pack/test_set_aside.py::test_a_commit_that_fails_loses_nothing_and_stops` | in `set-aside.py`: a failed commit leaves an empty crash branch behind | green | red |
| 333 | `tests/pack/test_set_aside.py::test_leftovers_inside_the_areas_are_committed_pushed_and_the_tree_is_left_clean` | in `set-aside.py`: the SETASIDE entry is never written | green | red |
| 334 | `tests/pack/test_set_aside.py::test_the_ledger_holds_the_sha_before_the_lane_tree_is_touched_again_and_nothing_destructive_runs` | in `set-aside.py`: the SHA reaches the ledger only after the lane's tree is switched back | green | red |
| 335 | `tests/pack/test_set_aside.py::test_leftovers_inside_the_areas_are_committed_pushed_and_the_tree_is_left_clean` | in `set-aside.py`: the gates are not told where the leftover commit starts | green | red |
| 336 | `tests/pack/test_set_aside.py::test_gates_see_only_the_leftover_commit_and_the_leftover_tree` | in `set-aside.py`: the push does not pass the base to push-branch.py | green | red |
| 337 | `tests/pack/test_set_aside.py::test_a_planted_secret_in_the_leftovers_is_never_pushed` | in `set-aside.py`: the gates run in the lane's tree, not the leftover tree | green | red |
| 338 | `tests/pack/test_set_aside.py::test_an_unreachable_remote_leaves_the_branch_pending_and_the_lane_carries_on` | in `set-aside.py`: a recorded PUSHFAIL counts as pushed | green | red |
| 339 | `tests/pack/test_set_aside.py::test_a_gate_that_fails_leaves_the_branch_local_and_stops_the_lane` | in `set-aside.py`: a gate that blocks the push counts as pending and the lane carries on | green | red |
| 340 | `tests/pack/test_set_aside.py::test_a_gate_that_fails_leaves_the_branch_local_and_stops_the_lane` | in `set-aside.py`: a blocked push does not stop the lane | green | red |
| 341 | `tests/pack/test_set_aside.py::test_an_unreachable_remote_leaves_the_branch_pending_and_the_lane_carries_on` | in `set-aside.py`: a pushed crash branch stays pending | green | red |
| 342 | `tests/pack/test_set_aside.py::test_a_pending_branch_whose_gate_now_fails_stops_the_lane` | in `set-aside.py`: a pending push blocked by a gate does not stop the lane | green | red |
| 343 | `tests/pack/test_set_aside.py::test_a_crash_branch_someone_deleted_is_reported_not_skipped` | in `set-aside.py`: a crash branch someone deleted is reported and the lane carries on | green | red |
| 344 | `tests/pack/test_set_aside.py::test_an_unreachable_remote_leaves_the_branch_pending_and_the_lane_carries_on` | in `set-aside.py`: the report never says a crash branch is local only | green | red |
| 345 | `tests/pack/test_set_aside.py::test_a_dirty_tree_with_no_crash_on_record_is_the_old_stop_and_nothing_moves` | in `set-aside.py`: a stop is not recorded in the ledger | green | red |
| 346 | `tests/pack/test_set_aside.py::test_the_script_refuses_a_directory_that_is_not_a_repository_and_a_bad_lane_id` | in `set-aside.py`: a bad lane id is accepted | green | red |
| 347 | `tests/pack/test_set_aside.py::test_the_script_refuses_a_directory_that_is_not_a_repository_and_a_bad_lane_id` | in `set-aside.py`: a directory that is not a repository is not an error | green | red |
| 348 | `tests/pack/test_set_aside.py::test_a_link_cut_off_twice_and_a_link_still_running_are_not_touched` | in `set-aside.py`: a link cut off twice is set aside and retried | green | red |
| 349 | `tests/pack/test_set_aside.py::test_a_link_cut_off_twice_and_a_link_still_running_are_not_touched` | in `set-aside.py`: the tree of a still-running link is set aside | green | red |
| 350 | `tests/pack/test_set_aside.py::test_a_clean_tree_has_nothing_to_set_aside` | in `set-aside.py`: the lane's own ledger folder counts as a leftover | green | red |
| 351 | `tests/pack/test_set_aside.py::test_a_staged_deletion_is_set_aside` | in `set-aside.py`: a staged deletion is added and the add fails | green | red |
| 352 | `tests/pack/test_set_aside.py::test_a_tracked_symlink_that_was_deleted_is_still_a_symlink_and_outside` | in `set-aside.py`: a deleted tracked symlink is not seen as a symlink | green | red |
| 353 | `tests/pack/test_set_aside.py::test_gates_see_only_the_leftover_commit_and_the_leftover_tree` | in `push-branch.py`: --base is ignored | green | red |
| 354 | `tests/pack/test_contract_set_aside.py::test_the_contract_defines_how_allowed_paths_are_written_and_matched` | in `lane-contract.md`: the contract's allowed-paths section loses its name | green | red |
| 355 | `tests/pack/test_contract_set_aside.py::test_the_contract_defines_how_allowed_paths_are_written_and_matched` | in `lane-contract.md`: the contract says matching ignores case | green | red |
| 356 | `tests/pack/test_contract_set_aside.py::test_the_contract_defines_how_allowed_paths_are_written_and_matched` | in `lane-contract.md`: the contract says no areas means everything is inside | green | red |
| 357 | `tests/pack/test_contract_set_aside.py::test_the_contract_lists_every_case_that_stops_and_asks_and_the_branch_rules` | in `lane-contract.md`: the contract says git clean runs | green | red |
| 358 | `tests/pack/test_contract_set_aside.py::test_the_contract_lists_every_case_that_stops_and_asks_and_the_branch_rules` | in `lane-contract.md`: the contract lets a lane merge or delete a crash branch | green | red |
| 359 | `tests/pack/test_contract_set_aside.py::test_the_contract_defines_the_two_new_ledger_entries_and_says_the_scan_ignores_them` | in `lane-contract.md`: the contract drops the reason from the stop entry | green | red |
| 360 | `tests/pack/test_contract_set_aside.py::test_the_contract_defines_the_two_new_ledger_entries_and_says_the_scan_ignores_them` | in `lane-contract.md`: the contract says the scan reads the new entries | green | red |
| 361 | `tests/pack/test_contract_set_aside.py::test_the_contract_lists_every_case_that_stops_and_asks_and_the_branch_rules` | in `lane-contract.md`: the contract stops listing symlinks and submodules | green | red |
| 362 | `tests/pack/test_contract_set_aside.py::test_assemble_runs_the_script_for_every_resume_line_before_it_relaunches_the_link` | in the Assemble stage: Assemble no longer says to set leftovers aside | green | red |
| 363 | `tests/pack/test_contract_set_aside.py::test_assemble_says_what_to_do_with_every_answer_the_script_gives` | in the Assemble stage: Assemble relaunches a lane that stopped and asked | green | red |
| 364 | `tests/pack/test_contract_set_aside.py::test_assemble_says_what_to_do_with_every_answer_the_script_gives` | in the Assemble stage: Assemble records a different reason for an unsaved crash branch | green | red |
| 365 | `tests/pack/test_contract_set_aside.py::test_the_report_and_the_resume_file_name_what_was_set_aside_and_say_when_it_is_local_only` | in the Assemble stage: the report drops the set-aside column | green | red |
| 366 | `tests/pack/test_contract_set_aside.py::test_iterate_retries_pending_crash_branches_after_each_per_task_push_and_never_recovers_from_one` | in the Iterate stage: Iterate names a different answer than the script prints | green | red |
| 367 | `tests/pack/test_contract_set_aside.py::test_iterate_retries_pending_crash_branches_after_each_per_task_push_and_never_recovers_from_one` | in the Iterate stage: Iterate recovers a task from the crash branch | green | red |
| 368 | `tests/pack/test_contract_set_aside.py::test_the_guide_says_a_project_with_no_gate_stops_on_every_crash_and_gives_the_ci_guidance` | in the board guide: the guide gives wrong CI advice for crash branches | green | red |
| 369 | `tests/pack/test_contract_set_aside.py::test_the_guide_says_a_project_with_no_gate_stops_on_every_crash_and_gives_the_ci_guidance` | in the board guide: the guide says a project with no gate pushes crash leftovers | green | red |
| 370 | `tests/pack/test_push_branch.py::test_a_base_that_is_not_one_commit_halts_the_push` | in `push-branch.py`: a --base that is not a commit is accepted | green | red |
| 371 | `tests/pack/test_set_aside.py::test_a_stop_for_no_crash_names_every_changed_path_with_its_status_and_never_a_content` | in `set-aside.py`: a dirty-tree stop names no path | green | red |
| 372 | `tests/pack/test_set_aside.py::test_a_stop_for_no_crash_names_every_changed_path_with_its_status_and_never_a_content` | in `set-aside.py`: a dirty-tree stop gives no status code | green | red |
| 373 | `tests/pack/test_set_aside.py::test_a_stop_for_no_crash_names_every_changed_path_with_its_status_and_never_a_content` | in `set-aside.py`: a status code keeps git's padding | green | red |
| 374 | `tests/pack/test_set_aside.py::test_a_stop_for_no_crash_names_both_names_of_a_rename` | in `set-aside.py`: a rename lists only its new name | green | red |
| 375 | `tests/pack/test_contract_iterate_start.py::test_the_tree_check_is_item_6_of_step_0_before_step_1_and_before_the_start_push` | in the Iterate stage: Step 0 item 6 loses its place and its name | green | red |
| 376 | `tests/pack/test_contract_iterate_start.py::test_the_tree_check_is_item_6_of_step_0_before_step_1_and_before_the_start_push` | in the Iterate stage: Iterate writes START before the check | green | red |
| 377 | `tests/pack/test_contract_iterate_start.py::test_the_tree_check_is_item_6_of_step_0_before_step_1_and_before_the_start_push` | in the Iterate stage: the check runs after the start push | green | red |
| 378 | `tests/pack/test_contract_iterate_start.py::test_item_6_says_what_to_do_with_every_answer` | in the Iterate stage: a stop prints file contents | green | red |
| 379 | `tests/pack/test_contract_iterate_start.py::test_item_6_says_what_to_do_with_every_answer` | in the Iterate stage: a stop on a dirty tree still writes START | green | red |
| 380 | `tests/pack/test_contract_iterate_start.py::test_item_6_says_what_to_do_with_every_answer` | in the Iterate stage: a blocked set-aside lets Iterate carry on | green | red |
| 381 | `tests/pack/test_contract_iterate_start.py::test_item_6_says_what_to_do_with_every_answer` | in the Iterate stage: a dirty tree with no crash lets Iterate carry on | green | red |
| 382 | `tests/pack/test_contract_iterate_start.py::test_item_6_says_what_to_do_with_every_answer` | in the Iterate stage: a pending crash branch stops Iterate | green | red |
| 383 | `tests/pack/test_contract_iterate_start.py::test_the_failure_modes_and_the_self_check_cover_the_check` | in the Iterate stage: the failure-modes row for the check is lost | green | red |
| 384 | `tests/pack/test_contract_iterate_start.py::test_the_failure_modes_and_the_self_check_cover_the_check` | in the Iterate stage: the self-check stops asking about the check | green | red |
| 385 | `tests/pack/test_contract_iterate_start.py::test_the_lane_contract_names_the_exception_and_what_a_second_crash_does` | in `lane-contract.md`: the contract names no exception to START first | green | red |
| 386 | `tests/pack/test_contract_iterate_start.py::test_the_lane_contract_names_the_exception_and_what_a_second_crash_does` | in `lane-contract.md`: the contract gives no reason for the exception | green | red |
| 387 | `tests/pack/test_contract_iterate_start.py::test_the_lane_contract_names_the_exception_and_what_a_second_crash_does` | in `lane-contract.md`: the contract says a stopped check leaves a START | green | red |
| 388 | `tests/pack/test_contract_iterate_start.py::test_the_guide_explains_the_start_check_in_one_place` | in the board guide: the guide says START comes first | green | red |
| 389 | `tests/pack/test_contract_iterate_start.py::test_the_guide_explains_the_start_check_in_one_place` | in the board guide: the guide drops the clean-tree promise | green | red |
| 390 | `tests/pack/test_push_branch.py::test_a_branch_name_cannot_forge_a_ledger_entry` | in `push-branch.py`: whitespace, including a newline, survives in a ledger field | green | red |
| 391 | `tests/pack/test_push_branch.py::test_a_recorded_branch_name_is_cut_to_a_hundred_characters_and_only_safe_ones` | in `push-branch.py`: a ledger field is never cut | green | red |
| 392 | `tests/pack/test_push_branch.py::test_a_recorded_branch_name_is_cut_to_a_hundred_characters_and_only_safe_ones` | in `push-branch.py`: a ledger field may be ten times as long | green | red |
| 393 | `tests/pack/test_push_branch.py::test_a_gate_label_cannot_forge_a_ledger_entry_either` | in `push-branch.py`: a gate's name may be ten times as long | green | red |
| 394 | `tests/pack/test_push_branch.py::test_a_branch_name_cannot_forge_a_ledger_entry` | in `push-branch.py`: the branch is written to the ledger as given | green | red |
| 395 | `tests/pack/test_push_branch.py::test_a_gate_label_cannot_forge_a_ledger_entry_either` | in `push-branch.py`: a gate's label is written to the ledger as given | green | red |
| 396 | `tests/pack/test_push_branch.py::test_a_refused_default_branch_is_recorded_under_its_own_name` | in `push-branch.py`: a refused default branch is recorded as HEAD | green | red |
| 397 | `tests/pack/test_push_branch.py::test_a_control_character_in_a_branch_name_is_refused_before_any_git_call` | in `push-branch.py`: a DEL character in a branch name is accepted | green | red |
| 398 | `tests/pack/test_push_branch.py::test_an_empty_branch_name_is_refused_not_pushed` | in `push-branch.py`: an empty branch name is accepted | green | red |
| 399 | `tests/pack/test_push_branch.py::test_a_control_character_in_a_branch_name_is_refused_before_any_git_call` | in `push-branch.py`: a control character in a branch name is accepted | green | red |
| 400 | `tests/pack/test_push_branch.py::test_a_control_character_in_a_branch_name_is_refused_before_any_git_call` | in `push-branch.py`: git runs before a bad branch name is refused | green | red |
| 401 | `tests/pack/test_push_branch.py::test_a_refused_default_branch_is_recorded_under_its_own_name` | in `push-branch.py`: a refusal is recorded under the placeholder, not the name | green | red |
| 402 | `tests/pack/test_push_branch.py::test_a_malformed_named_gate_halts_the_push` | in `push-branch.py`: a named gate with an unknown key is accepted | green | red |
| 403 | `tests/pack/test_push_branch.py::test_a_malformed_named_gate_halts_the_push` | in `push-branch.py`: a named gate with no usable name is accepted | green | red |
| 404 | `tests/pack/test_push_branch.py::test_a_malformed_named_gate_halts_the_push` | in `push-branch.py`: a named gate with a bad argv is accepted | green | red |
| 405 | `tests/pack/test_push_branch.py::test_a_malformed_named_gate_halts_the_push` | in `push-branch.py`: a name of only spaces is accepted | green | red |
| 406 | `tests/pack/test_set_aside.py::test_every_field_of_a_set_aside_entry_is_sanitised_so_none_can_forge_a_line` | in `set-aside.py`: set-aside.py keeps its own weaker sanitiser | green | red |
| 407 | `tests/pack/test_set_aside.py::test_a_value_that_is_all_unsafe_is_still_a_field` | in `set-aside.py`: an empty set-aside value leaves an empty ledger field | green | red |
| 408 | `tests/pack/test_set_aside.py::test_every_field_of_a_set_aside_entry_is_sanitised_so_none_can_forge_a_line` | in `set-aside.py`: set-aside writes a ledger value as given | green | red |
| 409 | `tests/pack/test_contract_push.py::test_the_lane_contract_says_every_ledger_value_from_outside_is_reduced_to_safe_characters` | in `lane-contract.md`: the contract drops its one-line rule | green | red |
| 410 | `tests/pack/test_contract_push.py::test_the_lane_contract_says_every_ledger_value_from_outside_is_reduced_to_safe_characters` | in `lane-contract.md`: the contract says each script has its own sanitiser | green | red |
| 411 | `tests/pack/test_contract_push.py::test_the_lane_contract_says_every_ledger_value_from_outside_is_reduced_to_safe_characters` | in `lane-contract.md`: the contract gives the wrong limit for a gate's name | green | red |
| 412 | `tests/pack/test_contract_push.py::test_the_template_and_the_readme_show_a_gate_that_carries_its_own_name` | in the config template: the template shows a gate form the script rejects | green | red |
| 413 | `tests/pack/test_contract_push.py::test_the_template_and_the_readme_show_a_gate_that_carries_its_own_name` | in the README: the README no longer mentions the named gate | green | red |
| 414 | `tests/pack/test_contract_push.py::test_the_guide_says_a_gate_can_be_named_and_that_ledger_names_are_made_safe` | in the board guide: the guide says a named gate is recorded under its program | green | red |
| 415 | `tests/pack/test_rebuild_lanes.py::test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing` | in `rebuild-lanes.py`: a crash branch is treated as a lane | green | red |
| 416 | `tests/pack/test_rebuild_lanes.py::test_a_second_rebuild_finds_the_lane_already_known_and_changes_nothing` | in `rebuild-lanes.py`: a lane that already exists is rebuilt over | green | red |
| 417 | `tests/pack/test_rebuild_lanes.py::test_a_rebuilt_lane_for_a_branch_with_odd_characters_is_known_the_second_time` | in `rebuild-lanes.py`: a lane for a branch with odd characters is not known the second time | green | red |
| 418 | `tests/pack/test_rebuild_lanes.py::test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing` | in `rebuild-lanes.py`: a branch with no tasks.md is placed | green | red |
| 419 | `tests/pack/test_rebuild_lanes.py::test_a_branch_it_cannot_place_is_listed_with_the_reason_and_left_alone` | in `rebuild-lanes.py`: a branch with several tasks.md is placed | green | red |
| 420 | `tests/pack/test_rebuild_lanes.py::test_a_branch_it_cannot_place_is_listed_with_the_reason_and_left_alone` | in `rebuild-lanes.py`: a branch with no board item is placed | green | red |
| 421 | `tests/pack/test_rebuild_lanes.py::test_a_branch_it_cannot_place_is_listed_with_the_reason_and_left_alone` | in `rebuild-lanes.py`: a branch whose item is Done is placed | green | red |
| 422 | `tests/pack/test_rebuild_lanes.py::test_a_branch_it_cannot_place_is_listed_with_the_reason_and_left_alone` | in `rebuild-lanes.py`: a tasks.md with no boxes is placed | green | red |
| 423 | `tests/pack/test_rebuild_lanes.py::test_a_pr_list_as_long_as_its_limit_may_have_been_cut_so_no_pr_state_is_known` | in `rebuild-lanes.py`: an unknown PR state is treated as no PR | green | red |
| 424 | `tests/pack/test_rebuild_lanes.py::test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing` | in `rebuild-lanes.py`: a branch with an open or merged PR is a lane | green | red |
| 425 | `tests/pack/test_rebuild_lanes.py::test_a_finished_branch_with_no_pr_is_listed_not_rebuilt` | in `rebuild-lanes.py`: a finished branch with no PR is a lane | green | red |
| 426 | `tests/pack/test_rebuild_lanes.py::test_a_folder_with_the_lane_id_but_another_branch_is_listed_not_overwritten` | in `rebuild-lanes.py`: a lane id that is already taken is overwritten | green | red |
| 427 | `tests/pack/test_rebuild_lanes.py::test_a_pr_list_as_long_as_its_limit_may_have_been_cut_so_no_pr_state_is_known` | in `rebuild-lanes.py`: a PR list exactly as long as its limit is trusted | green | red |
| 428 | `tests/pack/test_rebuild_lanes.py::test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing` | in `rebuild-lanes.py`: a merged PR does not count | green | red |
| 429 | `tests/pack/test_rebuild_lanes.py::test_a_closed_pr_does_not_block_a_lane_and_an_open_one_does` | in `rebuild-lanes.py`: a closed PR counts as blocking | green | red |
| 430 | `tests/pack/test_rebuild_lanes.py::test_a_branch_is_not_blamed_for_what_the_default_branch_did_after_it_left` | in `rebuild-lanes.py`: a branch is blamed for what the default branch did after it left | green | red |
| 431 | `tests/pack/test_rebuild_lanes.py::test_a_lane_whose_handoff_names_the_branch_is_known_whatever_its_id` | in `rebuild-lanes.py`: a handoff note that names the branch does not make the lane known | green | red |
| 432 | `tests/pack/test_rebuild_lanes.py::test_a_lane_whose_ledger_names_the_branch_is_known_too` | in `rebuild-lanes.py`: a ledger that names the branch does not make the lane known | green | red |
| 433 | `tests/pack/test_rebuild_lanes.py::test_an_item_id_does_not_claim_a_branch_whose_name_only_starts_with_the_same_characters` | in `rebuild-lanes.py`: an item id claims any branch that starts with the same characters | green | red |
| 434 | `tests/pack/test_rebuild_lanes.py::test_the_longest_matching_item_wins_so_a_shorter_id_does_not_steal_a_branch` | in `rebuild-lanes.py`: a shorter item id wins over a longer one | green | red |
| 435 | `tests/pack/test_rebuild_lanes.py::test_a_github_style_item_number_places_its_branch_and_names_its_lane` | in `rebuild-lanes.py`: a lane id keeps a leading hyphen | green | red |
| 436 | `tests/pack/test_rebuild_lanes.py::test_the_rebuilt_handoff_names_the_branch_the_item_and_leaves_the_allowed_paths_empty` | in `rebuild-lanes.py`: a rebuilt lane is given allowed paths nobody chose | green | red |
| 437 | `tests/pack/test_rebuild_lanes.py::test_a_crash_branch_is_listed_and_never_a_lane_even_with_tasks_and_the_flag` | in `rebuild-lanes.py`: the allowed-paths note is printed with no lane | green | red |
| 438 | `tests/pack/test_rebuild_lanes.py::test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing` | in `rebuild-lanes.py`: a lane waiting for a person exits 0 | green | red |
| 439 | `tests/pack/test_rebuild_lanes.py::test_a_pr_list_as_long_as_its_limit_may_have_been_cut_so_no_pr_state_is_known` | in `rebuild-lanes.py`: an unknown PR state does not need a person | green | red |
| 440 | `tests/pack/test_rebuild_lanes.py::test_a_remote_that_cannot_be_read_stops_before_anything_is_guessed_or_written` | in `rebuild-lanes.py`: an unreachable remote is not noticed | green | red |
| 441 | `tests/pack/test_rebuild_lanes.py::test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing` | in `rebuild-lanes.py`: lanes are rebuilt without being asked | green | red |
| 442 | `tests/pack/test_rebuild_lanes.py::test_the_script_only_reads_the_remote_and_runs_no_command_that_could_change_it` | in `rebuild-lanes.py`: a branch deleted on the remote is still listed | green | red |
| 443 | `tests/pack/test_rebuild_lanes.py::test_without_a_usable_pr_list_no_pr_state_is_known_and_nothing_is_rebuilt` | in `rebuild-lanes.py`: a PR file that is not JSON counts as no PRs | green | red |
| 444 | `tests/pack/test_rebuild_lanes.py::test_rebuild_recreates_only_the_first_lane_and_the_scan_and_resume_point_pick_it_up` | in `resume-scan.py`: the scan ignores a rebuilt lane | green | red |
| 445 | `tests/pack/test_resume_scan_rebuilt.py::test_a_rebuilt_entry_is_no_attempt_so_one_cut_off_is_still_a_resume` | in `resume-scan.py`: a rebuilt entry counts as an attempt | green | red |
| 446 | `tests/pack/test_rebuild_lanes.py::test_rebuild_recreates_only_the_first_lane_and_the_scan_and_resume_point_pick_it_up` | in `resume-scan.py`: the scan does not read the rebuilt kind | green | red |
| 447 | `tests/pack/test_contract_rebuild.py::test_the_command_assemble_shows_uses_flags_the_script_accepts` | in the Assemble stage: Phase 0f loses its name | green | red |
| 448 | `tests/pack/test_contract_rebuild.py::test_phase_0f_asks_the_pr_list_with_the_limit_the_script_checks_and_writes_nothing_without_the_ask` | in the Assemble stage: Assemble rebuilds without being asked | green | red |
| 449 | `tests/pack/test_contract_rebuild.py::test_phase_0f_asks_the_pr_list_with_the_limit_the_script_checks_and_writes_nothing_without_the_ask` | in the Assemble stage: Assemble asks only for open PRs | green | red |
| 450 | `tests/pack/test_contract_rebuild.py::test_assemble_says_what_to_do_with_every_kind_of_line_the_script_prints` | in the Assemble stage: Assemble treats a crash branch as a lane | green | red |
| 451 | `tests/pack/test_contract_rebuild.py::test_assemble_says_what_to_do_with_every_kind_of_line_the_script_prints` | in the Assemble stage: Assemble rebuilds on an unknown PR state | green | red |
| 452 | `tests/pack/test_contract_rebuild.py::test_after_a_rebuild_assemble_makes_the_worktree_composes_the_prompt_and_scans_again` | in the Assemble stage: Assemble does not scan again after a rebuild | green | red |
| 453 | `tests/pack/test_contract_rebuild.py::test_phase_0f_runs_after_the_resume_check_and_before_the_preflight_is_green` | in the Assemble stage: the input guard rejects rebuild:yes | green | red |
| 454 | `tests/pack/test_contract_rebuild.py::test_the_lane_contract_describes_a_rebuild_as_opt_in_read_only_and_without_invented_history` | in `lane-contract.md`: the contract says a rebuild is not opt-in | green | red |
| 455 | `tests/pack/test_contract_rebuild.py::test_the_lane_contract_describes_a_rebuild_as_opt_in_read_only_and_without_invented_history` | in `lane-contract.md`: the contract says a rebuild writes a FINISH | green | red |
| 456 | `tests/pack/test_contract_rebuild.py::test_the_lane_contract_describes_a_rebuild_as_opt_in_read_only_and_without_invented_history` | in `lane-contract.md`: the contract gives a rebuilt lane allowed paths | green | red |
| 457 | `tests/pack/test_contract_resume.py::test_the_lane_contract_defines_every_entry_kind_the_scan_reads` | in `lane-contract.md`: the contract does not define the REBUILT entry | green | red |
| 458 | `tests/pack/test_contract_rebuild.py::test_the_guide_says_what_is_lost_what_is_listed_and_the_two_limits` | in the board guide: the guide says rebuilding is the default | green | red |
| 459 | `tests/tools/test_fold_changelog.py::test_read_fragments_sorts_by_section_then_name` | in `fold_changelog.py`: the read order sorts by file name only | green | red |
| 460 | `tests/tools/test_fold_changelog.py::test_two_fragments_fold_to_the_same_bytes_whichever_was_created_or_listed_first` | in `fold_changelog.py`: the file name sort is removed, so the order is the file system's | green | red |
| 461 | `tests/tools/test_fold_changelog.py::test_an_unknown_section_is_refused_and_nothing_is_written` | in `fold_changelog.py`: the section is no longer checked against the five | green | red |
| 462 | `tests/tools/test_fold_changelog.py::test_an_empty_fragment_is_refused_for_that_reason` | in `fold_changelog.py`: the empty-entry check is off | green | red |
| 463 | `tests/tools/test_fold_changelog.py::test_an_empty_fragment_is_refused_for_that_reason` | in `fold_changelog.py`: an entry of `- ` and no text is accepted | green | red |
| 464 | `tests/tools/test_fold_changelog.py::test_a_fold_writes_the_release_block_in_the_files_own_format_and_removes_the_fragment` | in `fold_changelog.py`: the fragments are not removed after the fold | green | red |
| 465 | `tests/tools/test_fold_changelog.py::test_text_that_could_add_a_heading_a_section_an_entry_or_an_invisible_character_is_refused` | in `fold_changelog.py`: the heading check is off (an indented `## [9.9.9]` line gets through) | green | red |
| 466 | `tests/tools/test_fold_changelog.py::test_text_that_could_add_a_heading_a_section_an_entry_or_an_invisible_character_is_refused` | in `fold_changelog.py`: a continuation line need not be indented (a second entry or a heading gets through) | green | red |
| 467 | `tests/tools/test_fold_changelog.py::test_text_that_could_add_a_heading_a_section_an_entry_or_an_invisible_character_is_refused` | in `fold_changelog.py`: the printable-ASCII check is off (tag characters, bidi controls, accents get through) | green | red |
| 468 | `tests/tools/test_fold_changelog.py::test_a_release_that_already_has_a_heading_is_refused` | in `fold_changelog.py`: the duplicate release heading check is off | green | red |
| 469 | `tests/tools/test_fold_changelog.py::test_a_release_that_is_not_a_version_is_refused` | in `fold_changelog.py`: any text is taken as a version | green | red |
| 470 | `tests/test_changelog_unreleased.py::test_anything_under_unreleased_but_blank_lines_fails` | in `fold_changelog.py`: the unreleased part is always read as empty | green | red |
| 471 | `tests/tools/test_fold_changelog.py::test_sections_come_in_the_changelogs_order_and_entries_by_file_name` | in `fold_changelog.py`: Security and Fixed swapped in the section order | green | red |
| 472 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_any_other_value_is_refused_even_on_a_local_endpoint` | in `spawn-lane.sh` and `spawn-lane.ps1` alike: the check that the value is `local` is removed (any value passes on a local endpoint) | green | red |
| 473 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_the_placeholder_is_refused_when_the_endpoint_is_not_local` | in both spawners: the check that the endpoint is local is removed | green | red |
| 474 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_the_placeholder_is_refused_with_no_endpoint` | in both spawners: "at least one `ANTHROPIC_BASE_URL` row" is dropped, so no endpoint counts as local | green | red |
| 475 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_any_other_value_is_refused_even_on_a_local_endpoint` | in both spawners: the value is compared without regard to case (`Local`, `LOCAL`) | green | red |
| 476 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_any_other_value_is_refused_even_on_a_local_endpoint` | in both spawners: the value is compared after the loader's quote and space trimming (`"local"`, `'local'`) | green | red |
| 477 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_the_placeholder_does_not_open_any_other_credential_name` | in both spawners: the exemption is widened from the two ANTHROPIC names to every credential name (`OPENAI_API_KEY`, `GH_TOKEN`, ...) | green | red |
| 478 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_the_endpoint_of_another_alias_does_not_count` | in both spawners: the endpoint is taken from any alias, not the same one | green | red |
| 479 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_any_other_value_is_refused_on_a_remote_endpoint_too_and_never_echoed` | in both spawners: the refusal message ends with the value | green | red |
| 480 | `tests/scripts/test_spawn_lane_local_placeholder.py::test_the_placeholder_is_refused_when_the_endpoint_is_not_local` | in both spawners: the one-word floor host may hold a dot (`localhost.evil.example`, `127.0.0.1.evil.example`, a dotted public name) | green | red |

## 📝 Notes on Specific Rows

**Row 20 was found by CI, not by a local run.** Every local run had `claude` on PATH, which hid
Spec Kit's agent-CLI check. The e2e suite is now also run locally with the agent's folder stripped
from PATH. That reproduced CI's "claude not found" before the fix, and passes after it. Since then
the install tests carry a unit test for the flag itself, and removing the flag from the installer
turns them red locally too.

**Rows 17 and 18 survived on their first two attempts.** Both times the mutation was wrong, not
the test. The first attempt edited the usage comment instead of the pattern. The second widened
only the first character class, while the test input carries an upper-case letter later in the id.
The rows above record the corrected mutations.

**Row 31 needed the scanner widened first.** Before this change the PII scan read only text
suffixes such as `.md` and `.py`, so an email inside the SVG banner would have survived. The fix
went in red first: a test asserting that the banner is scanned failed, then `.svg` joined the
scanned suffixes.

**Rows 26 to 28 mutate the brand book, not the tests.** The brand book's first diagram is the
single source of truth for the palette. Recolouring it to a failing contrast is exactly the change
a future contributor might make, and the measurement catches it.

**Rows 34, 38 and 41 repeat a unit row's mutation one layer out.** A mutation keyed on an in-process
detail can miss a subprocess, which is how the dogfood lane wrote a kill row that could never go
red. Each of these three mutates the pack or the installer, and then measures through a real
`specify` install.

**Row 37 keeps a rejected fix rejected.** The dogfood lane proposed renaming the hyphenated token,
because a token-shaped substitution might skip the hyphen. Spec Kit 1.3 keeps a hyphen inside its
segment, so the rename would have rendered `/speckit.aididit.pr.prep` for every markdown agent. The
test uses Spec Kit's own resolver as the oracle, so it moves if Spec Kit's rule ever does.

**Rows 86 to 88 mutate the verdict mapping, not the reader.** Any mutation inside the verifier's
source reader is caught twice over. A swallowed error leaves an empty page, which fails the
positive control; an unexpected exception falls into the crash net. Both still exit `4`, so those
mutations survive by design. The only way to report a bad source as MISSING is to change how
`main` maps failures to exit codes, so that is the mutation these three rows apply.

**Rows 125 to 132 also have a real-world control.** The check was run on two real commits with the
same tree: one dated with the maintainer's local offset, which it failed on both dates, and its
re-dated `+0000` copy, which it passed. The first was never merged and its branch is deleted.

**Row 140 is why rows 136 to 142 exist.** A merge made with GitHub's button put a maintainer's
profile name into `main` on 2026-11-10. The maintainer accepted it, but the push check read all of
`HEAD`, so every later push to `main` would have failed on that one commit. Checking each push over
`before..after` judges a commit once, when it lands. Row 140 replays that history in a throwaway
repository: the accepted commit fails a whole-history check and is not read by the next push's.

**Row 151 is why the test reads every tracked file.** The rename left the old name in four files,
and a list of those four would pass the next file to pick up a link. Before the fix the test was
seen red on all ten stale links, and both rows' mutations are applied outside the test.

**Rows 152 to 163 read the workflow, so the scanners were also run for real.** A test can show a
flag is there, not that the tool obeys it. On 2026-11-11 the exact CI command lines were run with
the pinned releases (gitleaks 8.30.1, Trivy 0.76.2, checksums verified). gitleaks exited 0 on a
clean throwaway repository and 1 once a commit added a random, never-issued `ghp_` token; the token
appeared in neither its log nor its SARIF. Trivy exited 1 on a lockfile pinning `requests==2.19.0`
(seven HIGH or CRITICAL findings, among them CVE-2018-18074), and 0 on this repository's `uv.lock`.
Row 160 first went red through a `KeyError`, not an assertion, so it did not count; the test now
asserts on the missing key.

**Rows 172 to 178 mutate the diagrams, never the test.** Each removes one thing the redraw added,
and the width in brackets is what the test then measured. Rows 174 to 178 also prove that every
`~~~` row split is needed: delete any one and its diagram no longer fits. The test was first seen
red on the diagrams as they were on `main`, where 21 of 34 were wider than the column. Rows 179 to
182 keep the measurement in CI. The skip guard itself was observed on 2026-11-11 without
Playwright installed: 35 skips without `AIDIDIT_REQUIRE_DIAGRAMS`, and 35 failures with it set to
`1`, which is what stops CI from passing a check it never ran.

**Row 73 is the bug the tests found.** The first version applied NFKC before folding quotes.
NFKC splits a double prime into two single primes, which then folded to `''` instead of `"`. The
per-character fold test went red, and the fix was to fold first.

## 🕳️ Not Covered by a Kill Row

- **The security workflow on GitHub.** Rows 152 to 163 read `security.yml`, and the local runs
  above exercise the scanners. That the jobs pass on a runner is read from this change's pull
  request run. The Security tab upload happens only on `main` and the weekly run; the first, on
  2026-11-11, recorded a gitleaks and a Trivy analysis with 0 results each. Whether both jobs block
  a merge depends on the `protect main` ruleset, which lives in GitHub's settings, not in this
  repository; on 2026-11-11 it was read through the API and requires both.
- **Dependabot.** Row 163 checks the config names both package managers, not that Dependabot opens
  pull requests. Its first run, on 2026-11-11 when the config merged, opened a grouped `uv` pull
  request (Spec Kit 1.3.2 and ruff) that passed every check.
- **A real attestation.** Rows 164 to 171 read `release.yml`; the attestation is signed only when a
  tag runs the workflow on GitHub. It was observed on v0.2.3, on 2026-11-11:
  `gh attestation verify aididit-v0.2.3.zip --repo RubberDuckEngineering/ai-did-it` exited 0 and
  named `release.yml@refs/tags/v0.2.3` as the signer. Two controls exited 1: the same zip with one
  byte appended, and v0.2.2's zip. Releases up to v0.2.2 were published before this step and have
  no attestation; each release is checked the same way. The pinned
  `actions/attest-build-provenance` v4.2.2 is a composite action that runs `actions/attest` v4.2.1,
  whose `action.yml` at its pinned commit was read as `node24` on 2026-11-11.

- **Diagrams as GitHub draws them.** Rows 172 to 178 measure each diagram with Mermaid 12.2.0
  and the settings read from GitHub's diagram viewer on 2026-11-11. On that date the test's widths
  matched github.com to the pixel for every diagram GitHub drew without shrinking. If GitHub
  upgrades Mermaid, the pin goes stale and the test can pass while GitHub shrinks again. The 838 px
  column is GitHub's page layout, measured at windows 1280 px and wider; a
  narrower window or a phone (about 346 px) still shrinks most diagrams.
  The branch was measured on github.com on 2026-11-11, headless in Edge, against `main`, by the
  scale GitHub drew each diagram at and the drawing's bounds inside its frame. At 1280 px, `main`
  shrank 21 of 35 frames (the smallest to 33%) and the branch none of 36. On a phone, `main` shrank
  34 of 35 (median 35%, smallest 13%) and the branch 32 of 36 (median 59%, smallest 42%). No drawing
  reached outside its frame on either.
- **The two workflows themselves.** `release.yml` and the `identity` job in `ci.yml` only run on
  GitHub. Rows 106 to 117 cover the tools they call. The secret was observed reaching the
  `identity` job on 2026-11-10, when it checked 1 commit and printed no term. Whether a tag push
  creates the release is observed on the first real tag.
- **The time-zone step in `ci.yml`.** Rows 125 to 132 cover the tool; that CI calls it, on the
  pull request's own range, is read from each run's `identity` job log, not from a kill row.
- **An agent obeying the markdown Step 0.** Rows 143 to 147 check what the adapter says, not
  that an agent reading it creates the board. The gap was found on 2026-11-10 by a headless run of
  all 14 commands on a `specify extension add` install of v0.2.0. On v0.2.1, installed the same
  way, a headless Assemble run created the board byte-identical to the starter template, found
  Ready empty and stopped without a commit. Each release is observed the same way.
- **What GitHub puts in the event.** Rows 136 to 142 check the range read from an event file and
  that the job reads it before either check. That GitHub's push event carries `before` and `after`
  as documented is read from the job's `checking <range>` line. A force-push whose `before` no
  longer exists in the clone makes `git log` fail, so the job goes red rather than skip; that path
  has not been observed.
- **Who the code owners are.** Rows 133 to 135 check that CODEOWNERS names a team, not that the
  team exists, has write access or holds only the maintainers. GitHub reports an unknown or
  unwritable owner on the repository's CODEOWNERS errors endpoint, which is read after each change.
- **What a pinned commit runs.** Rows 121 to 124 check that each action is pinned to a commit and
  named, not what that commit contains. The Node 24 runtime of both pins was read from each
  action's `action.yml` at the pinned commit on 2026-11-10. A future bump needs the same check by
  hand.
- **End-to-end install** (`tests/e2e`) drives the real Spec Kit, and only its green control was
  observed. Its failure modes come from Spec Kit's behaviour, which this repo cannot mutate.
- **The real detached spawn** (`test_bash_spawn_passes_the_prompt_as_one_untouched_argument`) runs
  only on POSIX, so it executes on the Linux and macOS CI legs, not on Windows. On Windows the
  PowerShell spawn path is covered by dry-run, validation and missing-binary tests only.
- **What GitHub actually renders.** The diagram tests measure the declared colours. The diagrams
  were also rendered with Mermaid 11 from jsDelivr on the three page colours and inspected
  visually on 2026-11-05. Which Mermaid version github.com uses at any moment is outside this
  repo's control, and that is `[Unverified]` here.
- **External links.** The URLs on [the sources page](sources.md) were checked once, by hand, on
  2026-11-05. Link rot is not a test, because a test that fails when someone else's server is down
  is not measuring this repo.
