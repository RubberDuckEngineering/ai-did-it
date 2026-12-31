section: Security

- **A hidden character inside a name hid a denylist term from the identity check.** The commit identity
  check (`tools/check_commit_identity.py`) compared an author or committer name or email with the private
  term list after case folding only, so a term spelled with a zero-width space inside it, or in fullwidth,
  circled or similar letters, was not found. It now refuses, with the failing exit code and one fixed line
  for each record (`commit identity holds a hidden character: record N`, nothing of the commit echoed), any
  identity that holds a hidden or format character: a zero-width or tag character, a soft hyphen, a
  variation selector, a Hangul filler, a space other than the plain one, a line or paragraph separator, or
  a control other than a tab. Ordinary accented, CJK and Hangul names pass as before. The identity and each
  term are also compared after NFKC and casefold, so the look-alikes are found.
