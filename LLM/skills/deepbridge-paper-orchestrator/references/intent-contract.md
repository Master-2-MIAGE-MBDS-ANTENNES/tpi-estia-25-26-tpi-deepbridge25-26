# Paper Intent Database Contract

## Document Role

This contract defines atomic paper intents, source binding, modification cycles,
and execution closure. It does not replace a concrete CSV or Harness snapshot.

## Use When

Read it when adding or refining a paper requirement, changing sections or
evidence boundaries, changing Skill routing, or deciding whether to rerun.

## Do Not Use For

- Do not store a whole project objective as one oversized intent.
- Do not put a permanent Checklist into business intent fields.
- Do not change an intent without checking executor, Renderer, verifier, and
  output closure.

## Atomicity Rule

Each row describes one observable behavior and its main acceptance condition:

`input -> processing -> output -> failure condition -> minimum verification`

## Active Tables

At minimum, maintain these workspace-relative files:

1. `intent-database/intent-table.csv`
2. `intent-database/source-rules.csv`
3. `intent-database/change-counter.csv`

The active intent table uses:
`sequence,intent_description,generic_intent,source_rule_id`.

The source table records rule id, source type, carrier, location, original
basis, source hash, parent rule, replacement rule, decision mode, record state,
validity, and verification state. The counter uses `count,last_modified`.

Checklists, snapshots, closure results, and restoration records remain separate
run evidence and do not pollute active intent definitions.

## Change Semantics

- `refine`: update the existing atomic intent.
- `add`: add an intent and a new source rule.
- `delete`: remove the intent and its closure bindings.
- Increment the counter once per database modification round; at 200, trigger
  document review and split eligibility assessment.
- Report `num_cycle` whenever leaving the intent database.

## Closure Requirements

An intent change checks and updates the shared snapshot, execution contract,
orchestrator or Skill, executor/Renderer/verifier bindings, input/output
contract, affected figures, current Checklist and Gate evidence, registry, and
hashes. Until closure passes, the intent remains pending or blocked.

## AI Quick Summary

Use atomic intent rows, bind every row to a source, increment once per round,
and synchronize the full execution chain before release.
