section: Security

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
