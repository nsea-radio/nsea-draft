#!/usr/bin/env python3
"""
Build published net-log JSON for the NSEA site.

    data/roster.csv    (committed, member-edited)  -> names/units for joins
    tools/net_log.csv  (sheet export, NOT committed) -> data/nets.json
                                                     -> data/attendance.json

Usage, from the repo root:

    python3 tools/build.py

The roster itself is no longer built here: data/roster.csv is the committed
source of truth, edited directly on GitHub by members (see EDITING.md), and
roster.html renders it as-is. Everything in that file is public by
definition -- a member who does not want to be listed simply has no row, and
there is no notes column. Keep private information out of it.

tools/net_log.csv is still the Google Sheet export and stays uncommitted
(see .gitignore): it can reference units that opted out of the public roster.
Those check-ins still count toward per-net totals, but only units present in
data/roster.csv get a named attendance row.
"""

import csv
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "tools"
OUT = ROOT / "data"

# Column E in the legacy sheet mixed equipment type with net role. We split
# them, and these are the only equipment values the preamble actually names.
RADIO_TYPES = {
    "M": "Mobile",
    "P": "Portable",
    "B": "Base",
    "CS": "Control Station",
}
# Y = checked in, L = late check-in. A unit with no row simply did not check in;
# the legacy sheet wrote an explicit N on every roster row every week, which is
# what made each weekly tab a full roster copy.
CHECKED_IN = {"Y", "L"}


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [
            {k: (v or "").strip() for k, v in row.items() if k}
            for row in csv.DictReader(fh)
        ]


def fail(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


# Values of the `show` column that hide a row from everything published
# (roster table, attendance rollup, net-control/scribe name joins). Anything
# else -- including a blank cell -- keeps the row visible, so a forgotten
# value never silently hides a member.
HIDDEN = {"no", "n", "false", "hidden", "0"}


def load_roster(rows):
    """data/roster.csv sanity check. Returns (shown_records, unit_index)."""
    index, seen, problems = {}, set(), []

    shown = [r for r in rows if r.get("show", "").lower() not in HIDDEN]

    for row in shown:
        unit = row["unit"]
        if not unit:
            problems.append("row with empty unit")
            continue
        if unit in seen:
            problems.append(f"duplicate unit {unit}")
        seen.add(unit)
        index[unit] = row

    if problems:
        fail("data/roster.csv: " + "; ".join(problems))

    return shown, index


# ---------------------------------------------------------------------------
# Google Forms source (tools/form_responses.csv) -- one response per net.
# The form spec and the check-in shorthand live in tools/NETLOG-FORM.md.
# Like net_log.csv, this export is never committed (tools/*.csv is ignored).

# Our logical fields -> accepted header prefixes. Forms uses the question
# title as the CSV header, so match loosely and case-insensitively.
FORM_COLUMNS = {
    "net_date": ("net date",),
    "net_control": ("net control",),
    "scribe": ("scribe",),
    "checkins": ("check-ins", "check ins", "checkins"),
    "visitors": ("visitors",),
}


def _blank_row(net_date, unit=""):
    """A row shaped exactly like a net_log.csv row, so everything downstream
    (build_nets, build_attendance) is source-agnostic."""
    return {
        "net_date": net_date,
        "unit": unit,
        "checkin": "",
        "radio_type": "",
        "role": "",
        "traffic": "",
        "visitor_callsign": "",
        "visitor_name": "",
        "visitor_location": "",
    }


def _norm_date(raw):
    """YYYY-MM-DD passes through; Forms' M/D/YYYY is converted. Else None."""
    raw = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return raw
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", raw)
    if m:
        mm, dd, yyyy = m.groups()
        return f"{yyyy}-{int(mm):02d}-{int(dd):02d}"
    return None


def _form_cols(fieldnames):
    """Map logical keys to the actual response-sheet headers."""
    cols = {}
    for name in fieldnames or []:
        low = (name or "").strip().lower()
        for key, prefixes in FORM_COLUMNS.items():
            if key not in cols and any(low.startswith(p) for p in prefixes):
                cols[key] = name
    missing = [k for k in ("net_date", "checkins") if k not in cols]
    if missing:
        fail(
            f"form_responses.csv: missing column(s) {missing}; "
            f"headers seen: {fieldnames}"
        )
    return cols


def parse_checkin_line(line, net_date):
    """One shorthand line -> one legacy-shaped row.

    Grammar: UNIT [L] [M|P|B|CS] [T], flags in any order, separated by
    spaces or commas. L = late, T = passed traffic, letters = radio type.
    """
    tokens = [t for t in re.split(r"[,\s]+", line.strip()) if t]
    unit = tokens[0]
    if not unit.isdigit():
        raise ValueError(f"expected a unit number first, got {unit!r}")
    row = _blank_row(net_date, unit)
    row["checkin"] = "Y"
    for tok in tokens[1:]:
        up = tok.upper()
        if up == "L":
            row["checkin"] = "L"
        elif up == "T":
            row["traffic"] = "Y"
        elif up in RADIO_TYPES:
            if row["radio_type"]:
                raise ValueError(f"two radio types in {line!r}")
            row["radio_type"] = up
        else:
            raise ValueError(
                f"unknown flag {tok!r} in {line!r} (allowed: L, T, M, P, B, CS)"
            )
    return row


def parse_visitor_line(line, net_date):
    """'CALLSIGN, Name, Location' (name/location optional)."""
    parts = [p.strip() for p in line.split(",")]
    row = _blank_row(net_date)
    row["visitor_callsign"] = parts[0]
    if len(parts) > 1:
        row["visitor_name"] = parts[1]
    if len(parts) > 2:
        row["visitor_location"] = ", ".join(parts[2:])
    return row


def load_form_responses(path):
    """Google Forms responses (one per net) -> (legacy rows, net dates).

    All problems across the whole file are collected and reported at once,
    then the build fails -- a bad line must never be silently dropped.
    """
    rows, seen_dates, problems = [], set(), []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = _form_cols(reader.fieldnames)
        responses = list(reader)

    for lineno, resp in enumerate(responses, start=2):  # header is line 1

        def cell(key):
            return (resp.get(cols[key], "") or "").strip() if key in cols else ""

        date = _norm_date(cell("net_date"))
        if not date:
            problems.append(
                f"response {lineno}: bad or missing net date {cell('net_date')!r}"
            )
            continue
        if date in seen_dates:
            problems.append(
                f"response {lineno}: second response for net {date} "
                "(edit the first response instead of submitting again)"
            )
            continue
        seen_dates.add(date)

        net_rows, units = [], {}
        for line in cell("checkins").splitlines():
            if not line.strip():
                continue
            try:
                row = parse_checkin_line(line, date)
            except ValueError as err:
                problems.append(f"net {date}: {err}")
                continue
            if row["unit"] in units:
                problems.append(f"net {date}: unit {row['unit']} listed twice")
                continue
            units[row["unit"]] = row
            net_rows.append(row)

        # Net control and scribe are on frequency by definition: tag their
        # check-in row if present, otherwise add one.
        for role in ("net_control", "scribe"):
            unit = cell(role)
            if not unit:
                continue
            if not unit.isdigit():
                problems.append(f"net {date}: {role} must be a unit number, got {unit!r}")
                continue
            if unit in units:
                units[unit]["role"] = role
            else:
                row = _blank_row(date, unit)
                row["checkin"] = "Y"
                row["role"] = role
                units[unit] = row
                net_rows.append(row)

        for line in cell("visitors").splitlines():
            if line.strip():
                net_rows.append(parse_visitor_line(line, date))

        rows.extend(net_rows)

    if problems:
        fail("form_responses.csv:\n  " + "\n  ".join(problems))
    return rows, seen_dates


def build_nets(rows, roster_index):
    """Per-net summaries, newest first."""
    nets = defaultdict(list)
    for row in rows:
        if not row["net_date"]:
            fail("net_log.csv: row with empty net_date")
        nets[row["net_date"]].append(row)

    # Units missing from the public roster are fine (opted out / not yet
    # added): their check-ins count, they just render without a name.
    unknown = {
        r["unit"]
        for rs in nets.values()
        for r in rs
        if r["unit"] and r["unit"] not in roster_index
    }
    if unknown:
        print(f"note: units not in data/roster.csv: {sorted(unknown)}")

    out = []
    for date in sorted(nets, reverse=True):
        entries = nets[date]
        checked = [r for r in entries if r["checkin"] in CHECKED_IN]

        def who(role):
            hit = next((r for r in entries if r["role"] == role), None)
            if not hit:
                return None
            member = roster_index.get(hit["unit"], {})
            return {
                "unit": hit["unit"],
                "licensee": member.get("licensee", ""),
                "callsign": member.get("callsign", "").upper(),
            }

        visitors = [
            {
                "callsign": r["visitor_callsign"].upper(),
                "name": r["visitor_name"],
                "location": r["visitor_location"],
            }
            for r in entries
            if r["visitor_callsign"]
        ]

        out.append(
            {
                "date": date,
                "check_ins": len(checked),
                "late": sum(1 for r in checked if r["checkin"] == "L"),
                "traffic": sum(1 for r in checked if r["traffic"] == "Y"),
                "net_control": who("net_control"),
                "scribe": who("scribe"),
                "visitors": visitors,
                "radio_types": {
                    RADIO_TYPES[k]: v
                    for k, v in sorted(
                        Counter(
                            r["radio_type"] for r in checked if r["radio_type"]
                        ).items()
                    )
                    if k in RADIO_TYPES
                },
            }
        )
    return out


def build_attendance(rows):
    """Aggregate net count only. Per-member rollup is members-only (see below)."""
    total_nets = len({r["net_date"] for r in rows})

    # Per-member attendance (name, callsign, nets_attended, pct) is MEMBERS-ONLY as of
    # 2026-11-05 and is deliberately NOT emitted here: data/attendance.json is served
    # publicly by GitHub Pages, so anything in it is public regardless of page markup.
    # The members-only view of this data lives in the Google Sheet, behind Workspace auth.
    # Only the aggregate net count is published.
    return {"total_nets": total_nets}


def main():
    roster_rows = read_csv(OUT / "roster.csv")
    log_rows = read_csv(SRC / "net_log.csv")

    form_path = SRC / "form_responses.csv"
    if form_path.exists():
        form_rows, form_dates = load_form_responses(form_path)
        overlap = form_dates & {r["net_date"] for r in log_rows}
        if overlap:
            fail(
                "nets present in BOTH net_log.csv and form_responses.csv: "
                f"{sorted(overlap)}"
            )
        log_rows += form_rows
        print(f"form_responses.csv {len(form_dates)} nets, {len(form_rows)} rows")

    _, index = load_roster(roster_rows)
    nets = build_nets(log_rows, index)
    attendance = build_attendance(log_rows)

    OUT.mkdir(parents=True, exist_ok=True)
    artifacts = {
        "nets.json": {"count": len(nets), "nets": nets},
        "attendance.json": attendance,
    }
    for name, payload in artifacts.items():
        (OUT / name).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(f"nets.json       {len(nets)} nets")
    print(f"attendance.json {attendance['total_nets']} nets rolled up")


if __name__ == "__main__":
    main()
