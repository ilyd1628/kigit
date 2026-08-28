# ADR 001 — What evidence a component rename requires

**Status:** accepted, shipped in 1.0
**Context:** lead developer feedback on 0.0.7

## The report

> The "component renamed" response is a little too trigger-happy. If I delete a
> component somewhere and then add a component somewhere else with the same value but
> at a different location on the sheet and connected to different nets, it should
> probably show up as 1 removed and 1 added rather than renamed. renamed should only
> show up if the value is the same and the nets connected to the component are also
> the same.

## What 0.0.7 actually did

Renames came out of two independent paths, which the report treats as one.

**Case A, identity-backed.** A component whose KiCad UUID is unchanged and whose only
differing field is `ref`. KiCad preserves the UUID across re-annotation, so this is
the same symbol instance under a new designator. It is a fact, not an inference.

**Case B, heuristic.** A component that was deleted on one side and created on the
other (UUID churned), paired against a leftover on the other side by the identity
signature `(value, footprint, lib, part, sheet)`, and only when exactly one candidate
exists on each side.

The report is accurate about Case B and inaccurate about the condition: 0.0.7 already
required more than "the same value". Footprint, library, part and sheet all had to
match. The one thing it never looked at was connectivity, which is precisely what the
second half of the report asks for.

## Decisions

### 1. Gate Case B. Do not gate Case A.

Applying the rule uniformly would demote a genuine re-annotation that also happened to
be rewired in the same commit down to "1 removed, 1 added", discarding the fact that
`R42` and `R14` are the same part. That is a loss of information in service of a rule
aimed at a different failure mode. Case A keeps its rename; see decision 4 for how the
rewiring is reported instead.

### 2. The wiring signature is pin-level, with the component's own reference
canonicalised out.

```
signature(component) = { (pin, canonical(net_name, component.ref))
                         for each pad on a non-'unconnected-*' net }
```

The canonicalisation is load-bearing. KiCad names an unnamed net after a pin on it, so
the name travels with the reference designator: the same wire is `Net-(R42-Pad2)`
before a re-annotation and `Net-(R14-Pad2)` after it. Comparing raw names would reject
exactly the renames worth keeping. Only the candidate's *own* reference is
substituted, so a net named after a different component still counts as a difference.

Pin-level rather than net-set-level: a polarised part reconnected end-for-end sits on
the same two nets but is a different circuit. Relaxing this to net-set-level is a
one-line change in `_wiring_matches` if the hardware team prefers it.

### 3. A part with no pads falls back to the unambiguous-1:1 rule.

Mounting holes, fiducials and logos have no connectivity, so the gate has no opinion
about them. Testing "empty equals empty" would let every such part rename freely, so
an empty *candidate* signature within an index that does have data reads as "nothing
to check" and defers to the existing rule. An index with no data at all
(`ConnectivityIndex.empty()`) is different: that is missing evidence, and Case B
declines.

### 4. An identity-backed rename that was also rewired is tagged, not demoted.

```
Renamed Components:
    R42 -> R14 (32k)  [also rewired]
```

The tag `rewired` also joins the summary's `! impact:` roll-up, so the caveat is
visible without `-v`. This is the counter-proposal to the literal reading of the
report: it keeps the rename fact and still refuses to imply that nothing else
happened.

## Known limitation

`diff_components` runs before `diff_netlists`, because its rename map is an input to
the net diff. It therefore cannot know about *net* renames. If `R5` becomes `R99` in
the same commit that `VCC` becomes `+3V3`, the signatures differ and the rename is
demoted to add + remove.

This is a false negative in the conservative direction, which is the right way for
this to fail. Fixing it properly needs a two-pass or fixed-point diff and is out of
scope for 0.0.8.

## What was not built

**Schematic X/Y position.** The report mentions "a different location on the sheet".
The netlist export contains no coordinates at all, so this is not observable from the
data source `kigit` uses. Reading positions would mean parsing raw `.kicad_sch`
S-expressions, which is a project rather than a change. Connectivity is the right
proxy: a part moved across the sheet but left on the same nets is electrically the
same part, and a part on different nets is a different one wherever it sits.

**Two-pass diffing** to resolve the limitation above. Deferred deliberately.
