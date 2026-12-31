section: Fixed

- **A refused push now records the real branch name.** A push refused because the branch is the default
  branch, or has a bad name, was recorded as `branch=HEAD`. It now records the name (`HEAD` stays only for a
  detached HEAD, which has none).
