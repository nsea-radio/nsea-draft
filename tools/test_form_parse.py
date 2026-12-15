#!/usr/bin/env python3
"""Self-contained tests for the Google Forms net-log source in build.py."""

import csv
import io
import sys
import tempfile
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build


def make_csv(rows, headers):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=headers)
    w.writeheader()
    w.writerows(rows)
    tmp = tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8", newline=""
    )
    tmp.write(buf.getvalue())
    tmp.close()
    return tmp.name


HEADERS = [
    "Timestamp",
    "Email Address",
    "Net date",
    "Net control (unit #)",
    "Scribe (unit #)",
    "Check-ins (one per line)",
    "Visitors (one per line: CALLSIGN, Name, Location)",
]


def response(date, nc, scribe, checkins, visitors=""):
    return {
        "Timestamp": "12/14/2026 19:30:00",
        "Email Address": "scribe@nsea.com",
        "Net date": date,
        "Net control (unit #)": nc,
        "Scribe (unit #)": scribe,
        "Check-ins (one per line)": checkins,
        "Visitors (one per line: CALLSIGN, Name, Location)": visitors,
    }


def test_happy_path():
    path = make_csv(
        [
            response(
                "12/13/2026",
                "701",
                "573",
                "217\n342 L\n105 p\n228 l m t\n701 B",
                "KD9ABC, Jane Visitor, Skokie, IL",
            )
        ],
        HEADERS,
    )
    rows, dates = build.load_form_responses(path)
    assert dates == {"2026-12-13"}, dates

    by_unit = {r["unit"]: r for r in rows if r["unit"]}
    assert by_unit["217"]["checkin"] == "Y"
    assert by_unit["342"]["checkin"] == "L"
    assert by_unit["105"]["radio_type"] == "P"
    assert by_unit["228"]["checkin"] == "L"
    assert by_unit["228"]["radio_type"] == "M"
    assert by_unit["228"]["traffic"] == "Y"
    # net control listed in check-ins: role tagged on existing row
    assert by_unit["701"]["role"] == "net_control"
    assert by_unit["701"]["radio_type"] == "B"
    # scribe NOT in check-ins: synthesized as checked in
    assert by_unit["573"]["role"] == "scribe"
    assert by_unit["573"]["checkin"] == "Y"

    visitors = [r for r in rows if r["visitor_callsign"]]
    assert len(visitors) == 1
    v = visitors[0]
    assert v["visitor_callsign"] == "KD9ABC"
    assert v["visitor_name"] == "Jane Visitor"
    assert v["visitor_location"] == "Skokie, IL"

    # and the downstream builder accepts these rows unchanged
    nets = build.build_nets(rows, {})
    assert nets[0]["check_ins"] == 6  # 5 listed + synthesized scribe
    assert nets[0]["late"] == 2
    assert nets[0]["traffic"] == 1
    assert nets[0]["radio_types"] == {"Base": 1, "Mobile": 1, "Portable": 1}
    assert nets[0]["visitors"][0]["callsign"] == "KD9ABC"


def test_iso_date_passthrough():
    path = make_csv([response("2026-12-13", "", "", "217")], HEADERS)
    _, dates = build.load_form_responses(path)
    assert dates == {"2026-12-13"}


def expect_failure(rows, fragment):
    path = make_csv(rows, HEADERS)
    try:
        build.load_form_responses(path)
    except SystemExit:
        return  # fail() printed the message and exited; good enough
    raise AssertionError(f"expected failure mentioning {fragment!r}")


def test_bad_flag_fails():
    expect_failure([response("12/13/2026", "", "", "217 X")], "unknown flag")


def test_duplicate_unit_fails():
    expect_failure([response("12/13/2026", "", "", "217\n217")], "twice")


def test_duplicate_net_fails():
    expect_failure(
        [
            response("12/13/2026", "", "", "217"),
            response("12/13/2026", "", "", "218"),
        ],
        "second response",
    )


def test_bad_date_fails():
    expect_failure([response("yesterday", "", "", "217")], "net date")


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"ok   {name}")
            except AssertionError as err:
                failures += 1
                print(f"FAIL {name}: {err}")
    sys.exit(1 if failures else 0)
