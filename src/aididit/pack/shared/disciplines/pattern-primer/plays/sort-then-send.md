---
name: sort-then-send
family: shape-the-work
audience: both
technique: Routing
signals: [mixed-inputs, cost, delegating]
stations: [draft]
---

# Sort then send

## The idea

When inputs vary, classify first, then send each one to the handler built for it. One pipeline for everything handles everything badly. Use the cheapest classifier that works, and always keep an "unclear" exit.

## Risk

Everything goes down one path, and odd inputs are handled badly or silently.

## Guard

- List the categories you actually see, and give each one a handler. No category without a home.
- Pick the classifier by cost: a rule if keywords work, a similarity match if meaning matters, a model only if neither does.
- Define the unclear route: escalate or ask. Never a silent default.

## Signals

- The unclear bucket staying empty. Your classifier is guessing instead of abstaining.
- Edge cases getting patched into the router instead of becoming routes.
- Two routes that do nearly the same thing.

## Proof

- Sample what landed in each route. Was it the right handler?
- Did a new category show up that you folded into "other"? Name it.
- Could a cheaper classifier have done the job?

## Fallback

Anything the router can't place goes to the strongest handler or a human, never the default.

## Skip it when

- Every input really does get the same treatment.
- You haven't seen enough inputs to name categories honestly.

## In practice

Request routing: a small, clear story goes to the cheaper model, a story that touches a sensitive path goes to the stronger one, and an unclear story goes to the stronger one too, never to the cheaper one by default.
