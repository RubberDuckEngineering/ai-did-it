---
name: reuse-the-tools
family: run-the-work
audience: both
technique: Tool use
signals: [many-items, unknowns]
stations: [iterate]
---

# Reuse the tools

## The idea

Before building, check what already exists: packages, command-line utilities, hosted services, MCP tools, or the colleague who's solved it. Hand-rolling a solved problem is slower and usually worse.

## Risk

You rebuild something that exists, or trust a tool you never checked.

## Guard

- Break the job into pieces and hunt for an existing tool per piece before coding any of it.
- Check each candidate's trust: who made it, how it's maintained, what it can touch.
- Decide the boundary: what the tool does and what you still own.

## Signals

- Writing the third helper that a standard library already has.
- Wrapping a tool so heavily that you've rebuilt it.
- Trusting a tool's output without checking it at least once.

## Proof

- Did the tool save time end to end, counting setup and debugging?
- Is it pinned and reviewed if it sits somewhere risky?
- Is there a tool you wish you'd found earlier?

## Fallback

If the tool misbehaves, pin its last good version and wrap it behind an interface you own.

## Skip it when

- No existing tool fits and adapting one costs more than building.
- The tool adds risk you can't contain.

## In practice

Use a maintained, pinned open-source proxy instead of a homemade request router, and review it like any other dependency that every service talks through.
