section: Fixed

- **The bash floor kept none of the Windows variables on Git for Windows.** Git for Windows' bash presents
  `SystemRoot`, `ComSpec` and `windir` in upper case (`SYSTEMROOT`, `COMSPEC`, `WINDIR`), and
  `spawn-lane.sh` compared the allowlist exactly, so a floor child started by it lost all three, and a
  Windows process cannot start without `SystemRoot`. The script now matches those three names, and only
  those, without regard to case and passes each on under the spelling it arrived in. Every other name keeps
  its exact, case-sensitive match (`path`, `home`, `lang` and `tz` in lower case are still dropped), the
  dry run no longer lists a kept name and still lists a dropped one, and the allowlist itself is unchanged.
