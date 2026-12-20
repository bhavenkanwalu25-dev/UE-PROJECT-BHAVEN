# V3.2 integration update

- Added read-only vMix HTTP API polling for current main Program and Preview.
- Added selectable ATEM / vMix / simulator source.
- Added per-observer vMix input mapping by vMix input number or stable input key.
- Only explicitly mapped observer inputs can trigger tally; unmapped graphics, VT and other inputs are ignored.
- Added saved Observer PC identity setup, duplicate identity protection across different LAN IPs, and Controller-side reassignment request to a free OBS identity.
- Preserved ATEM M/E 1–4 support.
- Output limitation: this version monitors the standard vMix main Program/Preview state (Output 1). It does not invent independent tally states for Output 2–4 or other buses that the standard XML response does not expose.
- Hardware validation is still required on the actual vMix, DeckLink Duo 2 and observer PCs.

## Dashboard integration correction (2026-12-21)
- Live board now identifies the selected source as ATEM or vMix instead of always using ATEM wording.
- vMix Program/Preview cards show discovered vMix input titles and numbers.
- Observer cards show the mapped vMix input title/number in vMix mode and retain ATEM input labels in ATEM mode.
- Dashboard explicitly warns that this integration reads the standard vMix main Program/Preview API state only. Independent Output 2–4 tally is not implemented or claimed.
- Settings labels the monitored vMix bus as Main Mix (Program/Preview), removing the misleading impression that Output 2–4 can currently be selected.
