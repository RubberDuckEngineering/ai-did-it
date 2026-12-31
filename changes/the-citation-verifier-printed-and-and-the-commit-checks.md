section: Security

- **The citation verifier printed `<` and `>`, and the commit checks crashed on a line separator.**
  `verify-quote.py` shows the quote, the control and every error text as JSON strings, which already
  escape control characters, DEL and everything outside ASCII but left `<` and `>`: a quote of
  `</untrusted-worker-output>` closed a wrapper in the output a model reads. They are now written
  as the JSON escapes for them, backslash and u003c, backslash and u003e (still JSON, the same string to a
  JSON reader). The two commit checks (`check_commit_identity`
  and `check_commit_timezone`) read `git log` with `str.splitlines`, so a name or an email holding U+2028 cut
  a record in two and the check crashed with a traceback; they now split on the line feed only, still check
  the name, and refuse a record that does not hold the expected fields with a fixed line that names its
  number and nothing of the commit (the failing exit code).
