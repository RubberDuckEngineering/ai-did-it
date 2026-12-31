---
name: split-the-crew
family: agent-systems
audience: agents
technique: Multi-agent
signals: [agent-design, delegating]
stations: []
---

# Split the crew

## The idea

Split work across agents only when one agent can't hold it, and then the split, the contracts and the topology *are* the design. More agents without clear contracts just multiplies one bottleneck.

## Risk

More agents add coordination cost without adding capability.

## Guard

- Prove a single agent can't do it. Get a single-agent baseline first.
- Give each agent one role. If two roles look the same, merge them.
- Pick the topology on purpose: supervisor, pipeline, hierarchy or peers.
- Define each agent's input, output **and failure** shapes before building.

## Signals

- The supervisor's prompt growing bigger than the workers'. It has become the worker.
- Agents silently reformatting each other's output, which means the contract isn't enforced.
- Loops between agents with no depth cap.
- Adding an agent to clean up another agent's mess.

## Proof

- Did the crew beat the single-agent baseline on quality per cost?
- When one agent erred, did the damage stay in its lane or spread?
- Are the roles still distinct?

## Fallback

If the crew loses to the single-agent baseline, collapse back to one agent.

## Skip it when

- One well-tooled agent does the job.
- The parts are so entangled that keeping them in sync eats the gain.

## In practice

A planner agent (plans, reviews, merges) plus builder agents (build). A comparison run that gives the planner alone the same stories shows whether the split pays.
