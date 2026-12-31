## What and why

<!-- One paragraph: the behaviour this changes and the reason. -->

## Checklist

- [ ] Tests written first and seen failing for the right reason
- [ ] `uv run pytest --cov=aididit --cov=tools` passes at 100% coverage
- [ ] Each new guard has a row in `docs/kill-tests.md`: control green, named mutation red
- [ ] Docs and pack files changed in the same commit as the behaviour
- [ ] A change a user or a lane would notice has a fragment `changes/<branch-slug>.md` (see CONTRIBUTING); `CHANGELOG.md` itself is not edited
- [ ] Commits follow Conventional Commits (`type(scope): description`)
- [ ] A change to a diagram or to CLI output shows before and after, or says why there is no visible change
