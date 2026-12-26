# Execution DAG — Epic #1 (P0 loop)

Supervisor map: [#16](https://github.com/pkking/software-fitness/issues/16) (`wayfinder:map`).
Native GitHub issue dependencies are the source of truth; this file is the rendered view.

## Execution tickets (wayfinder)

```mermaid
flowchart TD
  T17["Confirm authorized code-quality source edition and licensing boundary (#17) — task/HITL"]
  T18["Prototype the framework artifact contracts and approval model (#18) — prototype/HITL"]
  T27["Research knowledge-conversion approaches and reusable evaluator implementations (#27) — research/AFK"]
  T19["Derive and approve the initial code-quality criteria set (#19) — grilling/HITL"]
  T20["Implement the reference evaluator runtime and candidate evaluators (#20) — task/AFK"]
  T21["Build the independent evaluator validation harness and labeled case set (#21) — task/AFK"]
  T22["Demonstrate evaluator approval, flawed-candidate rejection, and authorized revision governance (#22) — grilling/HITL"]
  T23["Establish the reproducible baseline assessment of software-fitness (#23) — task/AFK"]
  T24["Independently verify a candidate improvement and reject an unacceptable regression (#24) — task/HITL"]
  T25["Demonstrate portable consumption from developer and external agent/CI workflows (#25) — task/AFK"]
  T26["Confirm P0 acceptance against Epic #1 AT1–AT7 (#26) — grilling/HITL"]

  T17 --> T19
  T18 --> T19
  T18 --> T20
  T19 --> T20
  T18 --> T21
  T20 --> T21
  T21 --> T22
  T22 --> T23
  T23 --> T24
  T23 --> T25
  T24 --> T25
  T25 --> T26
  T27 -. informs .-> T19
  T27 -. informs .-> T20
```

## Acceptance milestones (requirements)

```mermaid
flowchart TD
  R2["#2 Derive traceable criteria (AT1)"]
  R3["#3 Reusable deterministic + semantic evaluators (AT2)"]
  R4["#4 Validate and govern evaluator revisions (AT3, AT6)"]
  R5["#5 Assess a real project and baseline (AT4)"]
  R6["#6 Verify improvements, prevent regressions (AT5, AT6)"]
  R7["#7 Portable consumption (AT7)"]
  R8["#8 Six dimensions and comparable alternatives (AT8, AT9) — P1"]
  R9["#9 Reuse and feedback loop (AT10, AT11) — P1"]
  R10["#10 Performance efficiency — P1"]
  R11["#11 Code quality — P1"]
  R12["#12 Architecture fitness — P1"]
  R13["#13 Evolvability — P1"]
  R14["#14 Usability — P1"]
  R15["#15 Quality assurance — P1"]

  R2 --> R3
  R2 --> R4
  R3 --> R4
  R2 --> R5
  R4 --> R5
  R4 --> R6
  R5 --> R6
  R5 --> R7
  R6 --> R7
  R7 --> R8
  R4 --> R9
  R6 --> R9
  R7 --> R9
  R8 --> R10
  R8 --> R11
  R8 --> R12
  R8 --> R13
  R8 --> R14
  R8 --> R15
```

## Ticket → requirement map

| Execution ticket | Serves | Type | Blocked by |
|---|---|---|---|
| #17 Confirm authorized code-quality source edition and licensing boundary | #2 | task (HITL) | — |
| #18 Prototype the framework artifact contracts and approval model | #2–#7 | prototype (HITL) | — |
| #27 Research knowledge-conversion approaches and reusable evaluator implementations | #2, #3 | research (AFK) | — |
| #19 Derive and approve the initial code-quality criteria set | #2 | grilling (HITL) | #17, #18 |
| #20 Implement the reference evaluator runtime and candidate evaluators | #3 | task (AFK) | #18, #19 |
| #21 Build the independent evaluator validation harness and labeled case set | #4 | task (AFK) | #18, #20 |
| #22 Demonstrate evaluator approval, flawed-candidate rejection, and authorized revision governance | #4 | grilling (HITL) | #21 |
| #23 Establish the reproducible baseline assessment of software-fitness | #5 | task (AFK) | #22 |
| #24 Independently verify a candidate improvement and reject an unacceptable regression | #6 | task (HITL) | #23 |
| #25 Demonstrate portable consumption from developer and external agent/CI workflows | #7 | task (AFK) | #23, #24 |
| #26 Confirm P0 acceptance against Epic #1 AT1–AT7 | #2–#7 | grilling (HITL) | #25 |

## Supervision protocol

- **Frontier** = open, unblocked, unclaimed child issues of the map, in map order.
- **Dispatch:** the supervisor session assigns one subagent per frontier ticket; each subagent claims its ticket (`gh issue edit <n> --add-assignee @me`) as its first write and works in its own git worktree/branch so concurrent runs do not collide.
- **HITL tickets:** the subagent prepares the artifact/evidence and leaves the ticket open; the supervisor session puts the decision to the maintainer, then records the resolution (comment + close) and appends to the map's Decisions so far.
- **AFK tickets:** the subagent may resolve (comment + close) after producing and linking its evidence.
- **Unblocking:** when a ticket closes, re-query the frontier and dispatch the newly unblocked tickets; update the map's Decisions so far.
- **Epic supervision:** the supervisor tracks the requirement milestones (#2–#15) and closes them only when their acceptance criteria have reviewable evidence; P1 (#8–#15) graduates only after P0 (#2–#7) is proven.
