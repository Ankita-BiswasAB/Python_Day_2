from datetime import datetime
import math


def parse_reporting_date(value):
    # Reject blank input explicitly before trying the supported date representations.
    value = str(value).strip()
    if value == "":
        raise ValueError("Reporting date is required.")

    # Support the common formats used by both API requests and the source extract.
    date_formats = [
        "%Y-%m-%d",
        "%d-%b-%y",
        "%d-%B-%Y",
        "%m/%d/%Y",
        "%B %d, %Y",
        "%A, %B %d, %Y",
    ]

    for date_format in date_formats:
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            pass

    raise ValueError("Reporting date is invalid.")


def normalize_consultant_name(value):
    # Collapse repeated spaces so names match consistently with the CSV values.
    value = str(value).strip()
    if value == "":
        raise ValueError("Consultant name is required.")
    return " ".join(value.split())


def format_currency(value):
    # Render missing or non-finite values consistently instead of exposing nan/inf.
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(number):
        return "-"
    if number == 0:
        return "-"
    if number < 0:
        return f"-${abs(number):,.2f}"
    return f"${number:,.2f}"


def format_irr(value: object) -> str:
    # Parentheses are the report's convention for negative IRR percentages.
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(number):
        return "-"
    if number == 0:
        return "-"
    if number < 0:
        return f"({abs(number):,.1f}%)"
    return f"{number:,.1f}%"


def format_report_amount(value, is_total=False):
    # Detail cells omit currency symbols; the aggregate row includes them.
    if value is None:
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(number):
        return "-"
    if number == 0:
        return "-"
    amount = f"{abs(number):,.0f}" if number < 0 else f"{number:,.0f}"
    if is_total:
        if number < 0:
            return "-$" + amount
        return "$" + amount
    if number < 0:
        return "-" + amount
    return amount


def format_multiple(numerator, denominator):
    # A zero invested amount has no meaningful multiple, so display a dash.
    try:
        numerator = float(numerator)
        denominator = float(denominator)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(numerator) or not math.isfinite(denominator):
        return "-"
    if numerator == 0 or denominator == 0:
        return "-"
    return f"{numerator / denominator:.2f}x"


def escape_latex(value: object) -> str:
    # Escape user/data text before inserting it into the generated TeX source.
    if value is None:
        return ""
    text = str(value)
    # Protect backslashes first so the replacement pass cannot escape them twice.
    text = text.replace("\\", "\x00BACKSLASH\x00")
    replacements = (
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    )
    for old, new in replacements:
        text = text.replace(old, new)
    text = text.replace("\x00BACKSLASH\x00", r"\textbackslash{}")
    return text