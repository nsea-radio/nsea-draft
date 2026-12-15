# NETLOG-FORM.md — Net Log via Google Form

Status: **prototype on branch `netlog-form`** — the form does not exist yet and
nothing in production reads it. Design agreed with Eric in chat 2026-12-14.

## Why

Scribes currently need edit access to the net-log Google Sheet. A Google Form
restricted to NSEA Workspace accounts means a scribe needs only the form link;
the login identifies them, and "edit after submit" lets them fix typos without
sheet access. Nets run ~10–15 check-ins, so this is **one submission per net**,
not one per check-in.

## The form (to be created — field spec)

Settings: restrict to organization (nsea.com), collect email, **allow response
editing after submit**, limit to... do NOT limit to 1 response (one per week).

| Question title (becomes the CSV header) | Type | Notes |
|---|---|---|
| Net date | Date | required |
| Net control (unit #) | Short answer | digits; validated by build |
| Scribe (unit #) | Short answer | digits; validated by build |
| Check-ins (one per line) | Paragraph | required; shorthand below |
| Visitors (one per line: CALLSIGN, Name, Location) | Paragraph | optional |

Header matching in `build.py` is by prefix, case-insensitive — the titles
above may grow help text after these prefixes, but don't rename the prefixes.

## Check-in shorthand (one line per unit)

```
UNIT [L] [M|P|B|CS] [T]
```

- `UNIT` — the unit number, first, required
- `L` — late check-in
- `M` / `P` / `B` / `CS` — Mobile / Portable / Base / Control Station
- `T` — passed traffic
- Flags in any order, separated by spaces or commas. Case-insensitive.

Example:

```
217
342 L
105 P
228 L M T
```

Anything unparseable **fails the build loudly** (all problems reported at
once); nothing is silently dropped. Net control and scribe are counted as
checked in even if not listed in the check-ins box.

## Pipeline

`build.py` reads `tools/form_responses.csv` (the Forms responses tab exported
as CSV) **in addition to** `tools/net_log.csv` (the legacy sheet, now the
frozen archive). A net date appearing in both sources fails the build.
Both files are gitignored (`tools/*.csv`).

## Not done yet / decisions pending

- Create the actual Google Form (Eric or with his approval).
- `sync-netlog.yml` must fetch the responses CSV — preferably via an
  authenticated read (service account), which would also finally let us revoke
  the publish-to-web URL on the legacy sheet (open security exposure).
- Consider triggering sync on form submit (Apps Script → repository_dispatch)
  instead of waiting for Monday's cron.
- Corrections after the edit window: who gets responses-sheet access.

## Testing

`python3 tools/test_form_parse.py` — self-contained, writes nothing to data/.
