from datetime import date
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import BaseModel

from applogger import logger
from data_loader import get_consultant_date_pairs, get_consultant_report_data
from generate_pdf import PdfCompilationError, generate_consultant_pdf


class GeneratedReportRecord(BaseModel):
    consultant_name: str
    reporting_date: date
    filename: str
    saved_path: str


class FailedReportRecord(BaseModel):
    consultant_name: str
    reporting_date: date
    error: str


class BulkReportsManifest(BaseModel):
    requested_start_date: date | None
    requested_end_date: date | None
    selected_first_date: date
    selected_last_date: date
    selected_pair_count: int
    generated_count: int
    failed_count: int
    generated: list[GeneratedReportRecord]
    failed: list[FailedReportRecord]


def _report_filename(consultant_name, reporting_date, used_filenames):
    # Sanitize the name before using it as a Windows path or ZIP entry.
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", consultant_name).strip("_")
    base_name = f"{safe_name or 'consultant'}_{reporting_date.isoformat()}"
    filename = f"{base_name}.pdf"
    duplicate_number = 2
    while filename.casefold() in used_filenames:
        filename = f"{base_name}_{duplicate_number}.pdf"
        duplicate_number += 1
    used_filenames.add(filename.casefold())
    return filename


def create_bulk_pdf_archive(data, start_date, end_date, reports_dir):
    """Generate selected consultant/date PDFs, save them, and zip successes."""
    pairs = get_consultant_date_pairs(data, start_date, end_date)
    if not pairs:
        raise LookupError("No consultant reports match the supplied date bounds.")

    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        prefix="consultant_reports_",
        suffix=".zip",
        delete=False,
    ) as archive_file:
        archive_path = Path(archive_file.name)

    archive_complete = False
    try:
        generated = []
        failed = []
        used_filenames = set()

        with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
            for consultant_name, reporting_date in pairs:
                try:
                    detail, totals, matched_name = get_consultant_report_data(
                        data,
                        consultant_name,
                        reporting_date,
                    )
                    pdf_bytes = generate_consultant_pdf(
                        detail,
                        totals,
                        matched_name,
                        reporting_date.isoformat(),
                    )
                    filename = _report_filename(
                        matched_name,
                        reporting_date,
                        used_filenames,
                    )
                    saved_path = reports_dir / filename
                    saved_path.write_bytes(pdf_bytes)
                except (LookupError, PdfCompilationError, OSError) as exc:
                    logger.exception(
                        "Bulk PDF generation failed for %s on %s",
                        consultant_name,
                        reporting_date.isoformat(),
                    )
                    failed.append(
                        FailedReportRecord(
                            consultant_name=consultant_name,
                            reporting_date=reporting_date,
                            error=str(exc),
                        )
                    )
                    continue

                archive.write(saved_path, arcname=filename)
                generated.append(
                    GeneratedReportRecord(
                        consultant_name=matched_name,
                        reporting_date=reporting_date,
                        filename=filename,
                        saved_path=f"reports/{filename}",
                    )
                )
                logger.info(
                    "Generated bulk PDF for %s on %s at %s",
                    matched_name,
                    reporting_date.isoformat(),
                    saved_path,
                )

            if not generated:
                raise PdfCompilationError(
                    "No PDFs could be generated for the selected consultant/date pairs."
                )

            manifest = BulkReportsManifest(
                requested_start_date=start_date,
                requested_end_date=end_date,
                selected_first_date=min(report_date for _, report_date in pairs),
                selected_last_date=max(report_date for _, report_date in pairs),
                selected_pair_count=len(pairs),
                generated_count=len(generated),
                failed_count=len(failed),
                generated=generated,
                failed=failed,
            )
            archive.writestr("manifest.json", manifest.model_dump_json(indent=2))

        archive_complete = True
        return archive_path, manifest
    finally:
        if not archive_complete:
            try:
                archive_path.unlink(missing_ok=True)
            except OSError:
                logger.exception("Could not remove incomplete bulk archive %s", archive_path)
