# NSEA Membership Lifecycle — Enrollment, Review, Tiers

Maintained by Eric's webmaster agent (Nessa). Committed 2026-12-02.
Not linked from any public page; this is an internal reference doc.

Two diagrams: **as-is** (what actually happens today, per Eric and Chuck,
sourced below) and **to-be** (the designed/proposed workflow, not yet built).
Dashed arrows = informal or unconfirmed steps.

---

## As-is (verified 2026-12-02)

```mermaid
flowchart TD
    A([Applicant]) --> B["nsea.com Membership and Access form<br/>(single intake since 2026-11-18)"]
    B -->|"JS wire() POST, no-cors"| C["Google Form response<br/>('DO NOT EDIT - Membership responses' tab)"]
    B --> T["thanks.html shown to applicant<br/>(shown even if the POST failed)"]
    C --> D["Membership Applications queue<br/>NSEA Requests Tracker"]
    D --> E{"Review<br/>(Chuck, alone)"}
    E -->|approve| F["Status: Approved"]
    E -->|deny| G["Status: Denied"]
    F -->|"Chuck copies the row by hand"| H["Status: Entered in master<br/>Master Membership Spreadsheet<br/>(system of record)"]
    H --> I["Status: Provisioned<br/>(repeater access granted)"]
    I --> J{{"Member tier in master"}}
    J --> K["A-Regular<br/>Regular Voting Member, Option 0<br/>19 members"]
    J --> L["B-Authorized User<br/>Options 1-5 by engagement level<br/>308 members"]
    J --> M["Z-No Application<br/>7 members, origin unconfirmed"]
    L -.->|"promotion path exists but undefined;<br/>bylaws rewrite in progress"| K
    K & L & M -.->|"periodic review of old / expired /<br/>silent members (informal, per Eric<br/>'probably', 2026-12-02)"| N["Lapsed / removed<br/>(no documented process)"]
```

Key facts behind the as-is picture:

- **Single reviewer:** Chuck Saunders reviews applications alone (Eric, webchat 2026-12-02).
- **Nothing is automatic.** The Approved → master handoff is Chuck copying rows by
  hand (Eric, 2026-12-01). A row stuck at *Approved* means the handoff hasn't happened.
- **Tracker statuses** (by-convention text, no validation dropdown):
  New → Under review → Approved / Denied → Entered in master → Provisioned.
- **Tier counts** from the 2026-12-01 roster (`261129 NSEA Master Spreadsheet.xlsx`):
  19 A-Regular, 308 B-Authorized, 7 Z-No Application (334 total).
  Options 0–5 are Chuck's engagement levels — 0 = Regular Voting Members;
  1–5 = Authorized Users by descending contact level.
- **The thanks page is not proof of success:** the form POST is fire-and-forget
  (`no-cors`), so a rejected submission looks identical to an accepted one.
- **Lapse/renewal review** is informal and unconfirmed in detail — Eric's words were
  that Chuck "probably periodically reviews old/expired/silent" members. No criteria,
  cadence, or documented removals.
- Dues/payment: no evidence that approval gates on payment; open question since 2026-11-05.

## To-be (proposed — from the 2026-11-05 workflow spec and open items; NOT built)

```mermaid
flowchart TD
    A([Applicant]) --> B["nsea.com Membership and Access form"]
    B --> C["Google Form response"]
    C --> D["Membership Applications queue"]
    C -->|"Apps Script on-form-submit"| N1["Auto-ack email to applicant"]
    C -->|"Apps Script on-form-submit"| N2["Notification to information at nsea.com<br/>(same pattern as the live contact-form router)"]
    D --> E{"Review<br/>(Chuck; criteria to be documented)"}
    E -->|approve| F["Approved<br/>(validated status dropdown in tracker)"]
    E -->|deny| G["Denied + courtesy email"]
    F --> H["Entered in master<br/>(handoff checklist, or scripted copy)"]
    H --> I["Provisioned<br/>(defined provisioning checklist:<br/>repeater access, email list opt-ins per Option 0-5)"]
    I --> J{{"Member tier"}}
    J --> K["A-Regular (RVM)"]
    J --> L["B-Authorized User, Options 1-5"]
    L -->|"promotion criteria defined<br/>in rewritten bylaws"| K
    K & L --> R{"Scheduled periodic review<br/>(expired licences, inactivity)"}
    R -->|still active| J
    R -->|lapsed| S["Lapsed / removed<br/>(documented process + notification)"]
```

To-be items and their status:

| Item | Status |
|---|---|
| Auto-ack + submit notification via Apps Script | Pattern proven on the contact form (live 2026-11-18); not yet applied to membership form |
| Status validation dropdown in tracker | Not built |
| Documented review criteria / dues question | Open with Chuck and leadership since 2026-11-05 |
| AU → RVM promotion criteria | Blocked on bylaws rewrite (quorum problem: 10 of 19 RVM needed, ~6 inactive) |
| Scheduled lapse review | Roster already flags 8 expired GMRS + 15 expired amateur licences (2026-12-01 audit) |
| Members-only area / login | **Dead as designed** — only 7 of 334 members have an nsea.com address; blocked on Chuck naming the audience |

---

### Sources

- Eric, webchat 2026-12-02 (reviewer, lapse review, as-is vs to-be split)
- Eric, webchat 2026-12-01 (manual handoff; "Entered in master" status)
- Chuck via Eric, 2026-12-01 (Option 0–5 definitions)
- `261129 NSEA Master Spreadsheet.xlsx`, read 2026-12-01 (tier counts)
- 2026-11-05 membership workflow build spec (designed statuses, notifications)
