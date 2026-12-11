**Target:** truth/conventions/wayside-config.md
**Action:** create
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** Harry Tye's plan "Track Controllers on both lines", given in chat 2026-12-04, calls for this file and for a proposal of its format and location; the format and location are the implementation's, for review.

---

# wayside-config

**Status:** current
**Owner:** Harry Tye
**Provenance:** asserted by Harry Tye 2026-12-04 (a static file that assigns each wayside to one variant)
**Aliases:** wayside configuration, wayside assignment file, HW/SW mask
**Last updated:** 2026-12-04

## Content

One JSON object that names every wayside of the Green Line and the Red Line exactly once,
each with the Track Controller variant that drives it, `"SW"` or `"HW"`:

```json
{
  "Green-1": "SW",
  "Green-2": "HW",
  "Green-3": "SW",
  "Red-1": "HW",
  "Red-2": "SW",
  "Red-3": "HW"
}
```

- A wayside is named by its line and its number on it. `Green-2` is `GTC-02`, and `Red-2`
  is `RTC-02`, in the Track Controller SW.
- A file that leaves a wayside out, names one twice, or names anything else is refused
  before the run starts.
- The harness reads the file once, when it starts. The assignment does not change during
  a run.

## Location

`config/waysides.json`, given to the harness as `--wayside-config PATH`. Without the
option, the Track Controller SW drives the Green Line and the Track Controller HW the Red
Line.
