---
name: check-the-source
family: keep-context-clean
audience: both
technique: Knowledge retrieval (RAG)
signals: [outside-facts, unknowns, broken]
stations: [ideate, investigate]
---

# Check the source

## The idea

Ground answers in the actual source (docs, code, data, the live page) instead of memory. Memory is fluent and often wrong. Retrieval is slower and checkable.

## Risk

A confident memory states something stale or wrong.

## Guard

- Name the authoritative sources for this question, and rank them.
- Decide how a claim gets checked: a quote, a file and line, a query result.
- Note what's likely to have changed since you last knew it (versions, prices, policies).

## Signals

- Stating a fact you "know" without opening the source.
- Pulling so much material that the useful part drowns.
- Citing a source that doesn't actually say the thing.

## Proof

- Can each key claim point to where it came from?
- Did any retrieved fact contradict what you remembered? Record it.
- Were the sources current?

## Fallback

If the source can't be reached, label the claim unverified instead of filling the gap.

## Skip it when

- The question is stable common knowledge.
- A small error here wouldn't matter to anyone.

## In practice

A summary cites a documentation page. Before it lands in the ticket, fetch the live page and check that the quote is on it. A quote that cannot be found is dropped, not paraphrased into existence.
