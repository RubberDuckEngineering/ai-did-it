---
name: agree-the-handshake
family: agent-systems
audience: agents
technique: Inter-agent communication
signals: [agent-design, delegating]
stations: []
---

# Agree the handshake

## The idea

Agents that talk need a published handshake: a card that says what each one does, accepts, returns and how it fails, plus a trace that follows a task end to end. Borrow the card idea even when you don't need a network protocol.

## Risk

Agents rely on behavior the other side never promised.

## Guard

- Write each agent's card: role, skills, input shape, output shape, failure shape, limits.
- Choose the interaction per skill: request/response, polling or streaming, by how long it runs.
- Give every task an ID that travels through every hop and every log line.
- Decide where the cards are checked: at config load, at handoff, or both.

## Signals

- A card that promises what the agent doesn't do.
- Callers depending on behavior the card never mentions (timing, ordering).
- Tasks stuck forever in "working" with no terminal state.

## Proof

- Can you trace one story from Ideate to merge using logs alone?
- Did any failure cascade because its shape wasn't in the contract?
- Do the cards still match reality?

## Fallback

When a hand-off breaks its contract, reject it at the boundary instead of repairing it downstream.

## Skip it when

- Everything runs in one process, where plain function calls are simpler and safer.

## In practice

A planner hands work to a reviewer agent and a builder agent. Each gets a short card: role, input shape, output shape, what failure looks like, limits. A startup check refuses a setup where an agent is wired to a card it does not match.
