**Target:** truth/decisions/D021-hardware-variants-and-selection.md
**Action:** replace
**Proposed by:** Claude Code on Track-Ctrl-SW
**Provenance:** Harry Tye's plan "Track Controllers on both lines", given in chat 2026-12-04, for agreement with Braden, Kevin and Landis. The Train Controller part is unchanged.

---

# D021-hardware-variants-and-selection

**Status:** current
**Owner:** Kevin
**Provenance:** asserted by Kevin Schillinger 2026-10-16; a hardware variant's UI on the host PC asserted by Kevin Schillinger 2026-10-17; the USB link set in D027, chosen at Kevin Schillinger's request 2026-10-20; both Track Controllers on both lines asserted by Harry Tye 2026-12-04
**Aliases:** HW variants, hardware variants, Raspberry Pi, USB link, variant selection, line assignment, wayside assignment, wayside mask, HW UI on the host
**Last updated:** 2026-12-04

## Context

The Track Controller and the Train Controller each have a software and a hardware
instance (`conventions/naming.md`). Which instance is active, and where the hardware
instances run, is a decision rather than a module fact. The software and the hardware
Track Controller have to work on the same line at the same time, without any
communication between the two.

## Decision

- The hardware variants run on Raspberry Pis. They communicate with the host PC over
  USB.
- A hardware variant's UI runs on the host PC, not on the Raspberry Pi.
- A module's software and hardware variants have identical interfaces: they consume
  and produce the same I/O. The hardware variant's I/O travels over USB to its
  Raspberry Pi.
- The Track Controller SW and the Track Controller HW each run every wayside of the Green
  Line and the Red Line, with the same PLC programs, and get the same inputs from the
  harness on every tick. They do not communicate with each other.
- Each wayside is assigned to one of the two by a configuration file, fixed for the run
  ([wayside-config](../conventions/wayside-config.md)).
- The harness passes on, for each wayside, the assigned variant's commands to the Track
  Model and its report to the CTC Office. It drops the other variant's.
- Every tick the harness compares the two variants' whole outputs, and the program each
  wayside runs, before it drops anything. Where they differ it logs the line, the
  wayside, the block, the tick and both values, and shows it in its window. The assigned
  variant's output stands, and neither variant is corrected automatically.
- A train on the Green Line is driven by the Train Controller SW. A train on the Red
  Line is driven by the Train Controller HW.

## Consequences

- The variant that serves a block follows from the block's wayside. The variant that
  drives a train follows from its line.
- A PLC program committed, or a switch set by hand, on one variant only shows as a
  difference.
- The USB link is set in [D027](D027-usb-link-to-the-pis.md). The Raspberry Pis are USB
  peripherals of the one computer the system runs on.

## Supersedes

- "The Track Controller HW runs the Red Line. The Track Controller SW runs the Green
  Line." Replaced because both variants have to work on the same line at the same time.
