#!/usr/bin/env python3
"""
Render the home-page "News & Notices" list from a published Google Sheet.

    Sheet:  NSEA Website - News & Notices
            NSEA Shared Drive > Website
            https://docs.google.com/spreadsheets/d/1eX0VNYavcN4EkWOjJuxyJrTA-oN4lUSPJaPgEIFdjP8/edit

The sheet is published to the web as CSV and read anonymously, so this script
needs no credentials and runs anywhere.

    python3 tools/announcements.py            # rewrite index.html in place
    python3 tools/announcements.py --check     # validate only, touch nothing
    python3 tools/announcements.py --dry-run   # print the HTML it would write

Design notes, because they matter if you change this:

* It writes ONLY between the ANNOUNCEMENTS:BEGIN / ANNOUNCEMENTS:END markers
  in index.html. Everything else in the file is untouched.
* The rendered HTML is COMMITTED. The site therefore never depends on Google
  being reachable at page-load time, and if the sheet is ever unpublished or
  deleted the last good announcements stay up.
* Validation is strict and happens BEFORE any write. A bad sheet leaves the
  site exactly as it was and exits non-zero. Silent partial output is worse
  than no output.
* All sheet text is HTML-escaped. Contributors are non-technical and must not
  be able to break the page, intentionally or otherwise.
"""

import argparse
import csv
import datetime as dt
import html
import io
import pathlib
import re
import sys
import urllib.request

SHEET_ID = "1eX0VNYavcN4EkWOjJuxyJrTA-oN4lUSPJaPgEIFdjP8"
PUB_ID = ("2PACX-1vSYProfMLmKWrZK1njJORxcc9VJxY4PiXEHCzIkoVec8"
          "DFny6zzf9lIRNRPdtMfbA_oDBQSwlmpSKVV")
GID = "1705150283"
CSV_URL = (f"https://docs.google.com/spreadsheets/d/e/{PUB_ID}"
           f"/pub?gid={GID}&single=true&output=csv")

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"

BEGIN = "<!-- ANNOUNCEMENTS:BEGIN -->"
END = "<!-- ANNOUNCEMENTS:END -->"

COLUMNS = ["Publish?", "Date", "Date label", "Headline", "Body",
           "Link URL", "Link text", "Expires", "Notes"]

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class SheetError(Exception):
    pass


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as fh:
        # file:// has no HTTP status; that path is only used by the tests.
        status = getattr(fh, "status", None)
        if status is not None and status != 200:
            raise SheetError(f"sheet returned HTTP {status}")
        return fh.read().decode("utf-8")


def parse_date(value, row, field):
    if not DATE_RE.match(value):
        raise SheetError(
            f"row {row}: {field} is {value!r}; it must look like 2027-02-22")
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise SheetError(f"row {row}: {field} {value!r} is not a real date")


def safe_link(url, row):
    """Allow same-site pages, #anchors and https:// only."""
    if url.startswith("#"):
        return url
    if url.startswith("https://"):
        return url
    if re.match(r"^[A-Za-z0-9._/-]+\.html(#[A-Za-z0-9_-]+)?$", url):
        return url
    if "://" in url or url.lower().startswith(("javascript:", "data:")):
        raise SheetError(
            f"row {row}: Link URL {url!r} is not allowed. Use a page on our "
            f"site (nets.html), a section (#meetings), or a full https:// address.")
    raise SheetError(f"row {row}: Link URL {url!r} is not understood")


def load(text, today):
    reader = csv.reader(io.StringIO(text))
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        raise SheetError("the sheet is empty")

    if header[:len(COLUMNS)] != COLUMNS:
        raise SheetError(
            "the Announcements tab header row has changed.\n"
            f"  expected: {COLUMNS}\n"
            f"  found:    {header[:len(COLUMNS)]}\n"
            "  Restore the original column names and order, then try again.")

    items, errors = [], []
    for n, raw in enumerate(reader, start=2):
        row = dict(zip(COLUMNS, [(c or "").strip() for c in raw]))
        if not any(row.get(c) for c in COLUMNS):
            continue
        if not row.get("Headline"):
            continue

        try:
            publish = row["Publish?"].upper()
            if publish not in ("YES", "NO", ""):
                raise SheetError(
                    f"row {n}: Publish? is {row['Publish?']!r}; it must be YES or NO")
            if publish != "YES":
                continue

            date = parse_date(row["Date"], n, "Date")

            expires = None
            if row["Expires"]:
                expires = parse_date(row["Expires"], n, "Expires")
                if expires <= date:
                    raise SheetError(
                        f"row {n}: Expires ({row['Expires']}) is not after "
                        f"Date ({row['Date']}); the notice would never appear")
                if expires <= today:
                    continue

            link_url = safe_link(row["Link URL"], n) if row["Link URL"] else ""
            if link_url and not row["Link text"]:
                raise SheetError(
                    f"row {n}: there is a Link URL but no Link text, so nothing "
                    f"would be clickable. Add Link text or clear Link URL.")
            if row["Link text"] and not link_url:
                raise SheetError(
                    f"row {n}: there is Link text but no Link URL.")

            items.append({
                "date": date,
                "label": row["Date label"] or
                         f"{MONTHS[date.month - 1]} {date.day}, {date.year}",
                "headline": row["Headline"],
                "body": row["Body"],
                "url": link_url,
                "link_text": row["Link text"],
            })
        except SheetError as exc:
            errors.append(str(exc))

    if errors:
        raise SheetError("\n".join(errors))
    if not items:
        raise SheetError(
            "no publishable rows found. At least one row must have Publish?=YES "
            "and an Expires date in the future. Refusing to empty the section.")

    items.sort(key=lambda i: i["date"], reverse=True)
    return items


def render(items):
    out = []
    for it in items:
        body = html.escape(it["body"])
        if it["url"]:
            body += (f' <a href="{html.escape(it["url"], quote=True)}">'
                     f'{html.escape(it["link_text"])} &raquo;</a>')
        out.append(
            '      <li class="announce-item">\n'
            f'        <div class="announce-date"><time datetime="{it["date"].isoformat()}">'
            f'{html.escape(it["label"])}</time></div>\n'
            '        <div class="announce-body">\n'
            f'          <h3>{html.escape(it["headline"])}</h3>\n'
            f'          <p>{body}</p>\n'
            '        </div>\n'
            '      </li>'
        )
    return "\n\n".join(out)


def splice(page, block):
    i, j = page.find(BEGIN), page.find(END)
    if i == -1 or j == -1:
        raise SheetError(
            f"index.html is missing the {BEGIN} / {END} markers")
    if j < i:
        raise SheetError("the ANNOUNCEMENTS markers in index.html are out of order")
    return page[:i + len(BEGIN)] + "\n\n" + block + "\n\n      " + page[j:]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="validate the sheet and exit; never write")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the HTML that would be written")
    ap.add_argument("--url", default=CSV_URL)
    args = ap.parse_args()

    today = dt.date.today()
    try:
        items = load(fetch(args.url), today)
    except SheetError as exc:
        print("The News & Notices sheet could not be published.\n", file=sys.stderr)
        print(exc, file=sys.stderr)
        print(f"\nSheet: https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit",
              file=sys.stderr)
        print("The website was NOT changed.", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Could not read the sheet: {exc}", file=sys.stderr)
        print("The website was NOT changed.", file=sys.stderr)
        return 1

    block = render(items)
    print(f"{len(items)} announcement(s) to publish:")
    for it in items:
        print(f"  {it['date']}  {it['headline']}")

    if args.check:
        return 0
    if args.dry_run:
        print("\n" + block)
        return 0

    page = INDEX.read_text(encoding="utf-8")
    try:
        updated = splice(page, block)
    except SheetError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if updated == page:
        print("index.html already matches the sheet; nothing to do.")
        return 0
    INDEX.write_text(updated, encoding="utf-8")
    print("index.html updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
