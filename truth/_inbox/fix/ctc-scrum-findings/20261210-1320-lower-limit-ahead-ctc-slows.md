**Target:** truth/arbitration/lower-limit-ahead.md
**Action:** create
**Proposed by:** Claude on fix/ctc-scrum-findings
**Provenance:** asserted by Landis 2026-12-10, deciding SCRUM-141 (finding C3 of the Schedule v4 integration findings, 2026-11-09: trains entered slower blocks well over their limit, up to 18 m/s into Green 86's 6.94 m/s). It replaces the unpromoted proposal `20261021-1445-lower-limit-ahead-train-controller-slows.md` (on `claude/quirky-fermi-sickg4`, Kevin Schillinger 2026-10-21), under which the Train Controller slowed the train after it entered the slower block. Kevin Schillinger should review it at promotion, since it reverses his decision.

---

# lower-limit-ahead

**Status:** current
**Owner:** CTC Office (Landis)
**Provenance:** asserted by Landis 2026-12-10 (SCRUM-141), replacing Kevin Schillinger's decision of 2026-10-21 on Q-P4-4
**Aliases:** overspeed into a slower block, lower speed limit ahead, slower block ahead, speed limit drop, look-ahead speed cap, Q-P4-4, SCRUM-141, finding C3
**Last updated:** 2026-12-10

## Definition

When a block ahead of a train, within its authority, has a lower speed limit than the
speed the train would otherwise be suggested, the CTC Office lowers the train's suggested
speed beforehand, so the train reaches that block at or under its limit.

The suggested speed is never more than the speed v from which a full train, running on
at v for T before its service brake takes hold, is down to the block's posted limit L by
the time it enters it:

v × T + (v² − L²) ÷ (2 × a) = D, so v = −a × T + √((a × T)² + L² + 2 × a × D)

- D is the length of the blocks between the train's own block and that block. The
  distance left in the train's own block is not counted.
- a is the service-brake deceleration of a full train over those blocks, weighted by
  length, as in
  [suggested-speed-stops-within-authority](suggested-speed-stops-within-authority.md).
  With no blocks between, it is the deceleration in the train's own block.
- T is the same reaction allowance, 3 s.

The cap never falls below L itself: a train at or under the limit need not brake. Each
block within authority is checked. The lowest of these caps, the stopping cap and the
cap under the train's own block limit
([suggested-speed-under-block-limit](suggested-speed-under-block-limit.md)) applies.

## Notes

- Why: a train learns a block's limit only on entering it, and the Train Controller holds
  the commanded speed through a block. So a train must already be at the slower limit, or
  slowing to it, one block before.
- Stopping at the end of authority is the same rule with L = 0.
- Cost: on the CTC Office tests' railway the whole Green schedule finishes at about 09:58
  instead of 09:05, since trains slow one block earlier before every slower block.

## Supersedes

- Previously (Kevin Schillinger 2026-10-21, not promoted): the CTC Office did not lower a
  suggestion for a slower block ahead, and the Train Controller slowed the train
  immediately after it entered. Trains entered slower blocks up to 11 m/s over the
  limit (SCRUM-141).
