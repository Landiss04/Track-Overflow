# The source-of-truth system

The source of truth is the authoritative record of what the team has decided. It holds shared contracts, definitions, conventions, and rules for what takes precedence. Implementation progress, defects, and coverage are read from the working repository. Code can reveal a difference between a decision and its implementation. A proposal to change the decision needs a source, such as an agreed document, a pull request discussion, or a direct statement from the person responsible.

## Agents prepare proposals

When an agent finds a sourced rule that is missing, contradicts the current record, or supersedes an earlier decision, it writes a proposal and submits it to the inbox for its working branch. Each proposal contains one complete entry, identifies the canonical entry it would create or replace, and cites its provenance. The agent checks existing names and aliases so that the same concept can be reviewed under one entry. The agent handles drafting, committing, and pushing the proposal so it is ready for human review.

## Humans approve, deny, or modify

The inbox is the review queue. While a proposal is pending, the canonical record remains authoritative. The human reviewer has three choices.

- **Approve** the proposal as written and authorize it for promotion.
- **Deny** the proposal and record the reason. A denial can also close a withdrawn proposal or one superseded by a newer submission.
- **Modify** the proposed wording or direct the agent to revise it. The resulting wording is then eligible for approval.

Promotion is the human-controlled step that makes approved wording authoritative. The promotion log records promoted and denied proposals so readers can trace what happened to each submission.

## Arbitration and unresolved conflicts

An **arbitration rule** defines how the system behaves when competing requests or constraints apply at the same time. For example, a rule might say that an active safety lock takes precedence over a request to resume operation. The rule states when that precedence applies and who is responsible for enforcing it.

A **conflict in the record** occurs when two sources assert incompatible rules or values. The agent preserves both claims and their provenance in the entry’s conflict section and names an owner to resolve the disagreement. Once the owner makes a decision, the agent submits the resulting entry for review. If it replaces an earlier rule, the entry briefly states what changed and why. Version history preserves the earlier wording.
