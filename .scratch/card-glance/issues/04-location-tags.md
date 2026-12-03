# 04: Location tags

**What to build:** Rule-based tags from the Job's location field, workplace and description, reusing the Eligibility
module's terms and evidence snippets:
- **National** (a Brazil-based role) or **International** (an employer abroad hiring remotely). At most one; neither
  when the posting doesn't say.
- **Remote: Brazil**, **Remote: LATAM**, **Remote: US** and **Remote: anywhere**, each only when the posting says the
  employer hires remotely from there. A Job can carry several.

Where they show:
- compact cards (and therefore expanded ones) and Latest search rows;
- the card detail lists each tag with the posting's own words, next to the Eligibility verdict.

Eligibility rules don't change: US-only Jobs stay filtered out. Add the tags to `GLOSSARY.md` (see spec for the
definitions; _Avoid_ "remote-friendly").

Design check (see spec) of cards with several tags, at both widths and in both themes.

Also, found in 01's design check. The Eligibility evidence on the board reads like internals:
- "location field: 'Remote - LATAM'";
- description snippets in lower case ("…(series b). we are a remote-first…");
- "location restricted to: us" on a filtered-out card.

Tag evidence, and the Eligibility evidence the board shows, quote the posting in its original case, in plain
words (e.g. "Location on the posting: Remote - LATAM"; "Only hires in: United States"). The Eligibility
verdicts themselves don't change.

See spec: Card at a glance (Location tags; Design check).

**Blocked by:** 01 (Compact cards that expand in place)

**Status:** resolved

- [x] Table tests cover Brazil-only, LATAM, worldwide, US + LATAM, US-only (filtered out) and a Brazilian location with no remote statement
- [x] Cards and Latest search rows show the tags; the detail shows each tag's evidence
- [x] No internal codes; glossary updated
- [x] Design check done

## Comments

- Implemented in ticket commit 79502c8; merged into `spec/card-glance` in merge commit 4f193a7. Suite 776 passed.
  Design check reviewed by the orchestrator. Eligibility evidence on the board now quotes the posting in plain words.
