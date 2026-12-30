---
name: connect-by-protocol
family: agent-systems
audience: agents
technique: Model Context Protocol (MCP)
signals: [agent-design, delegating, irreversible]
stations: []
---

# Connect by protocol

## The idea

Give agents tools and data through a standard protocol instead of one-off glue. The protocol is only as good as the API behind it, though. A clumsy API wrapped in MCP is still clumsy, and every server is code with access.

## Risk

A tool server gets more reach than its job needs.

## Guard

- Design the tool surface for an agent: clear names, narrow inputs, results it can act on.
- Decide where each server runs, and what it can reach. Servers inherit trust from where they run.
- Treat each server as a dependency: pinned, reviewed, scoped.

## Signals

- A tool that returns walls of raw data the agent can't use.
- A server granted more access than its tools need.
- A community server running next to credentials.

## Proof

- Did the agent use the tools as intended, or work around them?
- Is each server's access the minimum?
- Is every server pinned and reviewed to the tier its placement demands?

## Fallback

If a server's access can't be narrowed, run it where it can't touch credentials, or drop it.

## Skip it when

- A direct function call or CLI does the job with less surface.

## In practice

Tools that read the issue tracker and the file system are exposed through one standard protocol server with narrow permissions, not a separate script per agent. A server from outside the team runs only in an isolated environment, never beside real credentials.
