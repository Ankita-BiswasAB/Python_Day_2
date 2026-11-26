import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
from jinja2 import Environment

from applogger import logger
from helper_functions import (
    escape_latex,
    format_irr,
    format_multiple,
    format_report_amount,
)
from template import REPORT_TEMPLATE


class PdfCompilationError(RuntimeError):
    """Raised when the external PDF build cannot produce a report."""

    pass


def add_amounts(first, second):
    # Preserve missingness when both components are absent; otherwise treat one as zero.
    if pd.isna(first) and pd.isna(second):
        return None
    return (0 if pd.isna(first) else first) + (0 if pd.isna(second) else second)


def sum_column(data, column):
    # Return None for an entirely empty column instead of reporting a false zero.
    values = data[column].dropna()
    if len(values) == 0:
        return None
    return values.sum()


def prepare_report_data(detail, totals):
    # Keep older callers that provide only consultant-level rows compatible.
    if "investor_group" not in detail.columns:
        detail = detail.assign(investor_group="Investor information unavailable")

    # Sort by investor and entity so each section is stable and easy to scan.
    detail = detail.sort_values(
        ["investor_group", "entity_name"],
        kind="stable",
    )
    report_rows = []
    for _, row in detail.iterrows():
        # Total value combines realized distributions with unrealized NAV.
        total_value = add_amounts(row["distribution"], row["nav"])
        # Map source field names to the labels used in the report table.
        report_rows.append({
            "investor_group": row.get(
                "investor_group",
                "Investor information unavailable",
            ),
            "entity_name": row["entity_name"],
            "committed": format_report_amount(row["committed"]),
            "unfunded": format_report_amount(row["unfunded"]),
            "invested": format_report_amount(row["contribution"]),
            "realized": format_report_amount(row["distribution"]),
            "unrealized": format_report_amount(row["nav"]),
            "total_value": format_report_amount(total_value),
            "net_irr": format_irr(row["irr"]),
            "net_dpi": format_multiple(row["distribution"], row["contribution"]),
            "net_tvpi": format_multiple(total_value, row["contribution"]),
        })

    # Each table total is calculated only from the entity rows for that investor.
    committed = sum_column(detail, "committed")
    unfunded = sum_column(detail, "unfunded")
    invested = sum_column(detail, "contribution")
    realized = sum_column(detail, "distribution")
    unrealized = sum_column(detail, "nav")
    total_value = add_amounts(realized, unrealized)

    # Use the investor's aggregate TOTAL IRR rather than averaging entity IRRs.
    total_irr = None
    if len(totals) > 0:
        total_irrs = totals["irr"].dropna()
        if len(total_irrs) > 0:
            total_irr = total_irrs.iloc[0]

    total_row = {
        "entity_name": "Total",
        "committed": format_report_amount(committed, is_total=True),
        "unfunded": format_report_amount(unfunded, is_total=True),
        "invested": format_report_amount(invested, is_total=True),
        "realized": format_report_amount(realized, is_total=True),
        "unrealized": format_report_amount(unrealized, is_total=True),
        "total_value": format_report_amount(total_value, is_total=True),
        "net_irr": format_irr(total_irr),
        "net_dpi": format_multiple(realized, invested),
        "net_tvpi": format_multiple(total_value, invested),
    }
    return report_rows, total_row


def prepare_report_sections(detail, totals):
    """Prepare a separate table and aggregate row for each investor."""
    if "investor_group" not in detail.columns:
        detail = detail.assign(investor_group="Investor information unavailable")

    investor_groups = list(detail.groupby("investor_group", sort=True))
    report_sections = []
    for index, (investor_group, investor_detail) in enumerate(investor_groups):
        if "investor_group" in totals.columns:
            investor_totals = totals[
                totals["investor_group"] == investor_group
            ].copy()
        else:
            investor_totals = totals

        report_rows, total_row = prepare_report_data(
            investor_detail,
            investor_totals,
        )
        report_sections.append({
            "investor_group": investor_group,
            "report_rows": report_rows,
            "total_row": total_row,
            "row_count": len(report_rows),
            "has_next": index < len(investor_groups) - 1,
            "has_divider": index == 0 and index < len(investor_groups) - 1,
        })

    return report_sections


def generate_consultant_pdf(
    detail,
    totals,
    consultant_name,
    reporting_date,
):
    base_dir = Path(__file__).resolve().parent
    font_files = ["trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"]
    # Fail early with a clear message instead of letting XeLaTeX report a missing font.
    for font in font_files:
        if not (base_dir / "pdf_fonts" / font).is_file():
            raise PdfCompilationError("A required PDF font file is missing.")

    report_sections = prepare_report_sections(detail, totals)
    date_parts = reporting_date.split("-")
    display_date = f"{int(date_parts[1])}/{int(date_parts[2])}/{date_parts[0]}"

    env = Environment(autoescape=False)
    env.filters["escape_latex"] = escape_latex

    data = {
        "consultant_name": consultant_name,
        "reporting_date": display_date,
        "report_sections": report_sections,
    }

    # Render only the report data; the template supplies the fixed LaTeX layout.
    rendered_tex = env.from_string(REPORT_TEMPLATE).render(**data)
    xelatex = shutil.which("xelatex")
    if not xelatex:
        raise PdfCompilationError("XeLaTeX is not available on PATH.")

    # Compile in a temporary workspace so generated TeX/PDF files do not clutter the project.
    with tempfile.TemporaryDirectory(prefix="consultant_report_") as temp_dir:
        work_dir = Path(temp_dir)
        work_fonts = work_dir / "pdf_fonts"
        work_fonts.mkdir()
        for font in font_files:
            shutil.copy2(base_dir / "pdf_fonts" / font, work_fonts / font)

        tex_path = work_dir / "consultant_report.tex"
        tex_path.write_text(rendered_tex, encoding="utf-8")

        # Run non-interactively, stop on TeX errors, and cap long-running builds.
        try:
            result = subprocess.run(
                [
                    xelatex,
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    tex_path.name,
                ],
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise PdfCompilationError("PDF compilation timed out.") from exc
        except OSError as exc:
            raise PdfCompilationError("Could not start XeLaTeX.") from exc

        if result.returncode != 0:
            logger.error(
                "XeLaTeX failed: %s",
                (result.stdout + result.stderr)[-4000:],
            )
            raise PdfCompilationError("PDF compilation failed.")

        pdf_path = work_dir / "consultant_report.pdf"
        if not pdf_path.is_file():
            raise PdfCompilationError("XeLaTeX completed without creating a PDF.")
        return pdf_path.read_bytes()