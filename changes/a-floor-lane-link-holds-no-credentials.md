section: Added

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
