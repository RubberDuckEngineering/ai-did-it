---
name: plan-for-failure
family: get-unstuck
audience: both
technique: Exception handling and recovery
signals: [irreversible, many-items, broken]
stations: [iterate]
---

# Plan for failure

## The idea

Decide before anything breaks how each kind of failure is detected, handled and recovered from. Temporary failures get bounded retries. Real failures get a re-plan or a human. One response for all failures means either panic or endless retrying.

## Risk

A failure is retried forever, swallowed, or takes finished work down with it.

## Guard

- List the failures you can name: bad input, missing dependency, timeout, partial completion, malformed output.
- Mark each one as temporary (retry, with a cap) or real (re-plan or escalate).
- Decide what gets logged so the failure is diagnosable later.
- For batches: does one failure stop the batch, or does it skip, log and continue?

## Signals

- Retrying an error that will never succeed (a rejection, a not-found, a validation failure).
- Swallowing an error so the run "succeeds".
- A crash losing the 46 items that already finished.

## Proof

- Does each failure have a log line good enough to diagnose it cold?
- Did any retry loop spin with nothing changing?
- Did the failure leave anything half-written or locked?

## Fallback

When a failure isn't on your list, treat it as real: stop, log it and escalate.

## Skip it when

- A throwaway run where failure costs a re-run and nothing else.

## In practice

A package download fails at night. A network timeout retries three times with backoff. A missing package raises a "needs a person" event, and the job parks that story and takes the next one.
