section: Security

- **A floor alias with a local endpoint may carry the one fixed placeholder key, and nothing else.** Claude
  Code asks for an API key even when it talks to a model server on this machine, and the proven local-model
  recipe sets `ANTHROPIC_API_KEY=local`; the floor refused every `_KEY` and `_TOKEN` name, so the pack could not
  reproduce it. Now `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` (exactly these two names) may be set in a
  floor alias's `model_env` to exactly `local` (lower case, as written, no quotes or padding), and only when
  every `ANTHROPIC_BASE_URL` of the same alias is a local endpoint: `http` or `https`, host `localhost`, a
  literal `127.x.x.x`, `[::1]` or one bare lower-case word such as `floor-coder`, no user name, an optional
  port and path. The child gets exactly that value. Any other value, the placeholder with a remote, missing or
  other alias's endpoint, and the placeholder for any other credential name stay refused as before, exit 2 and
  a fixed message that never echoes a value; `model_env_auth` still cannot exempt either name. The placeholder
  authenticates nothing (a fixed public word for a server on this machine or the floor network). Both spawn
  scripts apply the same rule. Whether Claude Code works with no key at all was not verified, so the
  placeholder stays; omitting it is a possible later simplification.
