from datetime import date
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from starlette.background import BackgroundTask

from applogger import logger
from bulk_pdf import create_bulk_pdf_archive
from data_loader import get_consultant_report_data, load_csv
from generate_pdf import PdfCompilationError, generate_consultant_pdf
from helper_functions import normalize_consultant_name, parse_reporting_date
from fastapi.middleware.cors import CORSMiddleware

# The API accepts both values as text so the handler can return consistent validation errors.
class ConsultantReportRequest(BaseModel):
    consultant_name: str = Field(min_length=1)
    reporting_date: str = Field(min_length=1)


class BulkReportsRequest(BaseModel):
    start_date: str | None = Field(
        default=None,
        description="Inclusive lower bound; omit to use the first extract date.",
    )
    end_date: str | None = Field(
        default=None,
        description="Inclusive upper bound; omit to use the last extract date.",
    )

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def normalize_optional_date(cls, value):
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        if not isinstance(value, str):
            raise ValueError("Dates must be provided as text.")
        return parse_reporting_date(value).isoformat()

    @model_validator(mode="after")
    def require_valid_date_bounds(self):
        if self.start_date is None and self.end_date is None:
            raise ValueError("Provide at least one of start_date or end_date.")

        if self.start_date and self.end_date:
            start_date = parse_reporting_date(self.start_date)
            end_date = parse_reporting_date(self.end_date)
            if start_date > end_date:
                raise ValueError("start_date must be on or before end_date.")
        return self


app = FastAPI(
    title="Consultant Dashboard Generator",
    description="Generates consultant performance PDF reports.",
)

# A local file:// page sends the special "null" origin; no other origin is enabled here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["null"],
    allow_methods=["POST"],
    allow_headers=["Accept", "Content-Type"],
)

# Keep the large extract in memory after its first load instead of parsing it per request.
csv_data = None
REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def get_csv_data():
    """Load the extract once and reuse it across both report endpoints."""
    global csv_data
    if csv_data is None:
        try:
            csv_data = load_csv()
        except (OSError, ValueError) as exc:
            logger.exception("Could not load consultant performance CSV")
            raise HTTPException(
                status_code=500,
                detail="Consultant performance data is not available.",
            ) from exc
    return csv_data


def _remove_temporary_archive(archive_path):
    try:
        archive_path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove temporary bulk archive %s", archive_path)


# Describe the response as binary so Swagger and other clients recognize the PDF body.
@app.post(
    "/generate_consultant_pdf",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "PDF report",
            "headers": {
                "Content-Disposition": {
                    "description": "Prompts the client to download the PDF attachment.",
                    "schema": {"type": "string"},
                },
                "X-Report-Path": {
                    "description": "Path of the saved report relative to the project folder.",
                    "schema": {"type": "string"},
                },
            },
            "content": {
                "application/pdf": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        }
    },
)
async def generate_consultant_pdf_endpoint(
    request: ConsultantReportRequest,
) -> StreamingResponse:
    global csv_data

    # Normalize user input before searching the extract.
    try:
        consultant_name = normalize_consultant_name(request.consultant_name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        reporting_date = parse_reporting_date(request.reporting_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    data = get_csv_data()

    # Retrieve investor rows together with each investor's aggregate TOTAL record.
    try:
        detail, totals, matched_name = get_consultant_report_data(
            data,
            consultant_name,
            reporting_date,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        pdf_bytes = generate_consultant_pdf(
            detail,
            totals,
            matched_name,
            reporting_date.isoformat(),
        )
    except PdfCompilationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except (OSError, IOError) as exc:
        logger.exception("PDF filesystem error")
        raise HTTPException(
            status_code=500,
            detail="The PDF report could not be written.",
        ) from exc

    # Keep names safe for both Windows paths and the Content-Disposition header.
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", matched_name).strip("_")
    filename = f"{safe_name or 'consultant'}_{reporting_date.isoformat()}.pdf"
    report_path = REPORTS_DIR / filename
    try:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        report_path.write_bytes(pdf_bytes)
    except OSError as exc:
        logger.exception("Could not save generated PDF to %s", report_path)
        raise HTTPException(
            status_code=500,
            detail="The PDF was generated but could not be saved to the reports folder.",
        ) from exc

    logger.info(
        "Generated and saved PDF for %s on %s at %s",
        matched_name,
        reporting_date.isoformat(),
        report_path,
    )
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Report-Path": f"reports/{filename}",
        },
    )


@app.post(
    "/generate_all_pdfs",
    response_class=FileResponse,
    responses={
        200: {
            "description": (
                "ZIP archive containing generated PDFs and a manifest.json summary."
            ),
            "headers": {
                "Content-Disposition": {
                    "description": "Prompts the client to download the ZIP archive.",
                    "schema": {"type": "string"},
                },
                "X-Report-Path": {
                    "description": "Project-relative folder where individual PDFs are saved.",
                    "schema": {"type": "string"},
                },
                "X-Generated-Count": {"schema": {"type": "integer"}},
                "X-Failed-Count": {"schema": {"type": "integer"}},
            },
            "content": {
                "application/zip": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        }
    },
)
async def generate_all_pdfs_endpoint(
    request: BulkReportsRequest,
) -> FileResponse:
    start_date = (
        parse_reporting_date(request.start_date)
        if request.start_date is not None
        else None
    )
    end_date = (
        parse_reporting_date(request.end_date)
        if request.end_date is not None
        else None
    )
    data = get_csv_data()

    try:
        archive_path, manifest = create_bulk_pdf_archive(
            data,
            start_date,
            end_date,
            REPORTS_DIR,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PdfCompilationError as exc:
        logger.error("Bulk PDF generation did not produce an archive: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except OSError as exc:
        logger.exception("Could not create or save bulk PDF reports")
        raise HTTPException(
            status_code=500,
            detail="Bulk reports could not be saved or archived.",
        ) from exc

    start_label = start_date.isoformat() if start_date else "earliest"
    end_label = end_date.isoformat() if end_date else "latest"
    archive_filename = f"consultant_reports_{start_label}_to_{end_label}.zip"
    logger.info(
        "Bulk report archive ready: %d generated, %d failed",
        manifest.generated_count,
        manifest.failed_count,
    )
    return FileResponse(
        archive_path,
        media_type="application/zip",
        filename=archive_filename,
        headers={
            "X-Report-Path": "reports/",
            "X-Generated-Count": str(manifest.generated_count),
            "X-Failed-Count": str(manifest.failed_count),
        },
        background=BackgroundTask(_remove_temporary_archive, archive_path),
    )