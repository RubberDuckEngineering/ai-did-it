section: Security

- **A hidden character inside a term hid it from the private-denylist test.** `tests/test_no_pii.py`
  compared file text with lower-casing only, so a term with a zero-width space, a soft hyphen or tag
  characters inside it, or spelled in fullwidth letters, was not found in a file. A file is now read as a
  person sees it: the hidden characters are removed, then the text is folded (NFKC and casefold, the
  identity check's own `has_hidden_character` and `fold`, imported), and every denylist line goes through
  the same two steps. A file is not refused for holding a hidden character, because an emoji sequence
  joins its parts with U+200D and a variation selector is legitimate in a doc. Line breaks, the tab and the
  plain space stay as they are (so a term never matches across a break), a line or paragraph separator
  becomes a newline and any other space becomes a plain space. A failure now names the file and the
  denylist line number only, never the term or the text around it.
