from datetime import date
from pathlib import Path
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR / "consultant_performance_extract.csv"

REQUIRED_COLUMNS = [
    "load_date",
    "consultant_name",
    "investor_group",
    "entity_name",
    "committed",
    "unfunded",
    "contribution",
    "distribution",
    "nav",
    "irr",
    "currency_code",
    "reporting_frequency",
    "record_status",
]


def load_csv(csv_path=None):
    # Allow an explicit path for tests while defaulting to the project data extract.
    if csv_path is None:
        if CSV_FILE.exists():
            csv_path = CSV_FILE
        else:
            # Accept the downloaded filename variant when the canonical name is absent.
            matches = list(BASE_DIR.glob("*performance*extract*.csv"))
            if not matches:
                raise FileNotFoundError("Consultant performance CSV was not found.")
            csv_path = matches[0]

    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError("Consultant performance CSV was not found.")

    try:
        data = pd.read_csv(csv_path)
    except pd.errors.EmptyDataError as exc:
        raise ValueError("Consultant performance CSV is empty.") from exc
    except pd.errors.ParserError as exc:
        raise ValueError("Consultant performance CSV could not be read.") from exc

    missing_columns = []
    for column in REQUIRED_COLUMNS:
        if column not in data.columns:
            missing_columns.append(column)
    if missing_columns:
        raise ValueError(
            "CSV is missing required columns: " + ", ".join(missing_columns)
        )

    numeric_columns = [
        "committed",
        "unfunded",
        "contribution",
        "distribution",
        "nav",
        "irr",
    ]

    # Invalid numeric cells become missing values and are formatted safely downstream.
    for column in numeric_columns:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    # Empty strings make missing names/groups straightforward to compare and filter.
    data["consultant_name"] = data["consultant_name"].fillna("").astype(str).str.strip()
    data["entity_name"] = data["entity_name"].fillna("").astype(str).str.strip()
    data["investor_group"] = data["investor_group"].fillna("").astype(str).str.strip()
    # Normalize mixed source date formats once so report-date matching is consistent.
    data["normalized_date"] = pd.to_datetime(
        data["load_date"],
        format="mixed",
        errors="coerce",
    ).dt.normalize()

    if data["normalized_date"].isna().any():
        raise ValueError("CSV contains unparseable reporting dates.")

    return data


def _get_consultant_rows(data, consultant_name, reporting_date):
    # Case-insensitive matching accepts harmless capitalization differences.
    consultant_name = consultant_name.strip().casefold()
    report_date = pd.Timestamp(reporting_date)

    consultant_rows = data[
        data["consultant_name"].str.casefold() == consultant_name
    ]

    if len(consultant_rows) == 0:
        raise LookupError("Consultant name was not found.")

    # Preserve the CSV's original spelling for the report title and download name.
    matched_name = str(consultant_rows.iloc[0]["consultant_name"])

    # Compare normalized timestamps so equivalent date spellings match the same day.
    result = consultant_rows[
        consultant_rows["normalized_date"] == report_date
    ]

    if len(result) == 0:
        raise LookupError("No report data exists for this consultant and date.")

    # Keep aggregate rows separate from entity-level rows before report preparation.
    detail = result[result["entity_name"].str.upper() != "TOTAL"].copy()
    totals = result[result["entity_name"].str.upper() == "TOTAL"].copy()
    return detail, totals, matched_name


def get_consultant_data(data, consultant_name, reporting_date):
    detail, totals, matched_name = _get_consultant_rows(
        data,
        consultant_name,
        reporting_date,
    )

    # Prefer consultant-level rows to avoid counting investor-group breakdowns twice.
    consultant_detail = detail[detail["investor_group"] == ""].copy()
    if len(consultant_detail) > 0:
        detail = consultant_detail

    # Keep the legacy single-report lookup's aggregate row consultant-level.
    totals = totals[totals["investor_group"] == ""].copy()
    return detail, totals, matched_name


def get_consultant_report_data(data, consultant_name, reporting_date):
    """Return investor detail rows and matching investor-level total rows."""
    detail, totals, matched_name = _get_consultant_rows(
        data,
        consultant_name,
        reporting_date,
    )

    investor_detail = detail[detail["investor_group"] != ""].copy()
    consultant_detail = detail[detail["investor_group"] == ""].copy()
    investor_totals = totals[totals["investor_group"] != ""].copy()

    # Use consultant-level rows only when no investor breakdown exists for the date.
    if investor_detail.empty:
        investor_detail = consultant_detail.copy()
        fallback_investor = "Investor information unavailable"
        investor_detail["investor_group"] = fallback_investor
        investor_totals = totals[totals["investor_group"] == ""].copy()
        investor_totals["investor_group"] = fallback_investor

    return investor_detail, investor_totals, matched_name


def get_consultant_date_pairs(
    data,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[tuple[str, date]]:
    """Return unique consultant/date pairs inside inclusive optional bounds."""
    scoped_data = data[
        data["consultant_name"].str.strip().ne("")
        & data["normalized_date"].notna()
    ]

    if start_date is not None:
        scoped_data = scoped_data[
            scoped_data["normalized_date"] >= pd.Timestamp(start_date)
        ]
    if end_date is not None:
        scoped_data = scoped_data[
            scoped_data["normalized_date"] <= pd.Timestamp(end_date)
        ]

    pairs = scoped_data[["consultant_name", "normalized_date"]].copy()
    pairs["consultant_key"] = pairs["consultant_name"].str.casefold()
    pairs = pairs.drop_duplicates(["consultant_key", "normalized_date"])
    pairs["consultant_sort"] = pairs["consultant_name"].str.casefold()
    pairs = pairs.sort_values(
        ["normalized_date", "consultant_sort"],
        kind="stable",
    )

    return [
        (row.consultant_name, row.normalized_date.date())
        for row in pairs.itertuples(index=False)
    ]