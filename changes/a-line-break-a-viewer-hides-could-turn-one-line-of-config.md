section: Security

- **A line break a viewer hides could turn one line of config or ledger into two.** The push config and the
  ledgers, task lists and items file the lane scripts read were split with `str.splitlines`, which also ends
  a line at U+2028, U+2029, U+0085, a vertical tab, a form feed, U+001C to U+001E and a lone carriage return
  (and `read_text` turns a lone CR into a line feed first). A setting written behind one of them in what a
  person sees as one comment line was live: `allow_ungated: true` switched the push gate off, and a free-text
  ledger line followed by a `FINISH` entry made a cut-off link look finished. A push config that holds any
  line break but LF or CRLF is now malformed and halts the push (the message names none of the config); the
  ledger, `tasks.md` and the items file are split on the line feed only, so such a line stays one line. A
  source search in the tests fails on `splitlines(` outside a short, reviewed list.
