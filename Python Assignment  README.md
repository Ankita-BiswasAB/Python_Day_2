# Consultant Dashboard Generator — Assignment

## Overview

Build a FastAPI service that turns consultant performance data into PDF reports.

You are given a data extract and a sample report. You are not given a data model, a file layout, or a template. Figuring those out is part of the assignment.

---

## What You're Given

- `consultant_performance_extract.csv` — the raw data extract. **Do not modify.**
- `reference_report_sample v1.pdf` — a sample report, provided as a **structural reference only**. Names, entities, and figures in this sample do not correspond to anything in the CSV. Use it to understand layout, table structure, section organization, and formatting conventions.
- `pdf_fonts/` — font files referenced by the sample report. **Do not modify.**

---

## Required Endpoint

### POST `/generate_consultant_pdf`

Generate a single PDF report for one consultant and one reporting date.

#### Requirements

- Input: consultant name and a date, as JSON.
- Output: the PDF itself, as a downloadable attachment in Swagger.
- The date in the request may not be written the same way it's stored in the extract. Handle that.

Design the request/response shape, internal module boundaries, and error handling yourself. Use Pydantic models.

### POST `/generate_all_pdfs`

Generate one PDF for each consultant/reporting-date combination selected by the
date bounds. The endpoint requires at least one bound:

- `start_date` only: include that date and all later dates in the extract.
- `end_date` only: include all dates through and including that date.
- Both: include the inclusive date range.
- Neither: return a validation error.

The endpoint returns a ZIP download containing generated PDFs and a
`manifest.json` summary. Individual PDFs are also saved in `reports/`.
Generation failures for individual consultant/date pairs are recorded in the
manifest while other reports continue.

---

## About the Data

`consultant_performance_extract.csv` is a raw extract, not a curated teaching dataset. Load it, profile it, and handle what you actually find rather than what you'd expect to find.

---

## Technical Requirements

- Python 3.11
- FastAPI
- pandas
- Jinja2
- Pydantic
- PDF compilation via XeLaTeX
- Interactive API docs at `/docs`

### Error Handling

Include comprehensive handling for:

- Invalid consultant names
- Invalid or unparseable dates
- Empty result sets
- PDF compilation failures
- Filesystem errors

---

## Evaluation Criteria

- Endpoint works correctly end-to-end.
- Generated PDF structure closely matches the sample report.
- Code quality and module organization.
- Error handling and logging.
- Ability to explain implementation decisions.

---

## Getting Started

```bash
pip install -r requirements.txt
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

XeLaTeX must be available on your PATH.

## Running and Testing This Implementation

The CSV loader looks for `consultant_performance_extract.csv` first. If that
file is not present, it uses the available `*performance*extract*.csv` file in
the project folder.

Run the unit tests with:

```bash
python -m unittest discover -s tests -v
```

In the interactive API docs at `/docs`, send a request like:

```json
{
  "consultant_name": "Calderwood Trustee Services",
  "reporting_date": "2020-03-31"
}
```

For bulk generation, use `POST /generate_all_pdfs` and provide at least one
date bound, for example:

```json
{
  "start_date": "2020-03-31",
  "end_date": null
}
```

The endpoint also accepts common date formats found in the extract, such as
`31-Mar-20`, `3/31/2020`, and `Tuesday, March 31, 2020`.

Each successful request saves a server-side copy in `reports/` and also returns
the PDF as a Swagger attachment. The response includes an `X-Report-Path` header
with the saved path relative to the project folder. Swagger downloads also go
to the client browser's configured download location.

The page heading is the consultant name followed by “Performance Summary.”
Each investor has a separate section with its own date, entity rows, and
light-blue total row. A dashed divider appears only between the first and
second investor sections. Every report ends with the partnership information
and performance notes. Investor-level `TOTAL` rows provide the section IRR when
present. Amounts are summed from that investor's entity rows. The report maps
contribution to Invested, distribution to Realized, and NAV to Unrealized;
Total Value is Realized plus Unrealized.

---

## Submission Requirements

Initialize git before starting development.

```bash
git init
```

Maintain meaningful commit history:

- At least 12 commits
- No single commit larger than ~300 lines (excluding data files)
- Clear commit messages

Create a bundle for submission:

```bash
git bundle create submission.bundle --all
```

Submit:

```bash
submission.bundle
```