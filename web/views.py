"""Dashboard blueprint: producer table, review queues, portfolio upload, API, CSV."""
import csv
import io
import json
import math
import uuid
from pathlib import Path

from flask import (
    Blueprint, flash, g, jsonify, redirect, render_template, request, Response, url_for,
)

from .auth import admin_required, login_required

LIST_INTAKE_EMAIL = "jonathan@agenthaus.io"
LIST_INTAKE_SUBJECT = "new importer/distributor list"

views_bp = Blueprint("views", __name__)

PAGE_SIZE = 100

QUEUES = [
    ("needs_review", "Needs review"),
    ("fl_major", "FL SG / Breakthru"),
    ("missing_fl", "Missing FL distributor"),
    ("null_distributor", "Null distributor"),
    ("null_importer", "Null importer"),
    ("no_distribution", "No route at all"),
    ("unverified", "Unverified with claims"),
    ("missing_contacts", "Missing FL contacts"),
]

PRODUCER_QUERY = """
    SELECT
      p.producer_id, p.producer_name, p.producer_country, p.producer_region,
      COALESCE(p.verified, 0) as verified,
      COALESCE(ifl.importer_name, iny.importer_name) as importer_name,
      dfl.distributor_name as fl_distributor, dfl.confidence as fl_confidence,
      dfl.needs_review as fl_needs_review,
      dny.distributor_name as ny_distributor, dny.confidence as ny_confidence,
      dny.needs_review as ny_needs_review
    FROM producers p
    LEFT JOIN distributions dfl ON dfl.producer_id = p.producer_id AND dfl.state = 'FL'
    LEFT JOIN distributions dny ON dny.producer_id = p.producer_id AND dny.state = 'NY'
    LEFT JOIN importers ifl ON ifl.importer_id = dfl.importer_id
    LEFT JOIN importers iny ON iny.importer_id = dny.importer_id
"""


def _build_where(params):
    """Build WHERE clause and param list from request args."""
    clauses = []
    values = []

    q = params.get("q", "").strip()
    if q:
        like = f"%{q}%"
        clauses.append(
            "(p.producer_name LIKE ? OR p.producer_country LIKE ? OR p.producer_region LIKE ? "
            "OR COALESCE(ifl.importer_name, iny.importer_name) LIKE ? "
            "OR dfl.distributor_name LIKE ? OR dny.distributor_name LIKE ?)"
        )
        values.extend([like] * 6)

    country = params.get("country", "").strip()
    if country:
        clauses.append("p.producer_country = ?")
        values.append(country)

    region = params.get("region", "").strip()
    if region:
        clauses.append("p.producer_region = ?")
        values.append(region)

    importer = params.get("importer", "").strip()
    if importer:
        clauses.append("COALESCE(ifl.importer_name, iny.importer_name) = ?")
        values.append(importer)

    confidence = params.get("confidence", "").strip()
    if confidence:
        clauses.append("(dfl.confidence = ? OR dny.confidence = ?)")
        values.extend([confidence, confidence])

    state = params.get("state", "").strip()
    if state == "FL":
        clauses.append("dfl.distributor_name IS NOT NULL")
    elif state == "NY":
        clauses.append("dny.distributor_name IS NOT NULL")

    queue = params.get("queue", "").strip()
    if queue == "needs_review":
        clauses.append("(dfl.needs_review = 1 OR dny.needs_review = 1)")
    elif queue == "fl_major":
        clauses.append(
            "(dfl.distributor_name LIKE '%Glazer%' OR LOWER(dfl.distributor_name) LIKE '%breakthru%')"
        )
    elif queue == "missing_fl":
        clauses.append("(dfl.distributor_name IS NULL OR TRIM(dfl.distributor_name) = '')")
    elif queue == "null_distributor":
        clauses.append(
            "((dfl.dist_id IS NOT NULL AND (dfl.distributor_name IS NULL OR TRIM(dfl.distributor_name) = ''))"
            " OR (dny.dist_id IS NOT NULL AND (dny.distributor_name IS NULL OR TRIM(dny.distributor_name) = '')))"
        )
    elif queue == "null_importer":
        clauses.append(
            "COALESCE(ifl.importer_name, iny.importer_name) IS NULL "
            "AND (dfl.dist_id IS NOT NULL OR dny.dist_id IS NOT NULL)"
        )
    elif queue == "no_distribution":
        clauses.append("dfl.dist_id IS NULL AND dny.dist_id IS NULL")
    elif queue == "unverified":
        clauses.append(
            "IFNULL(p.verified, 0) = 0 AND (dfl.dist_id IS NOT NULL OR dny.dist_id IS NOT NULL)"
        )
    elif queue == "missing_contacts":
        clauses.append(
            "dfl.distributor_name IS NOT NULL AND TRIM(dfl.distributor_name) != '' "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM distributors z"
            "  WHERE z.distributor_name = dfl.distributor_name AND z.state = 'FL'"
            "    AND ((z.phone IS NOT NULL AND TRIM(z.phone) != '')"
            "      OR (z.website IS NOT NULL AND TRIM(z.website) != ''))"
            ")"
        )

    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, values


def _get_filter_options(db):
    """Get distinct countries, regions, and importers for filter dropdowns."""
    countries = [
        r[0] for r in db.execute(
            "SELECT DISTINCT producer_country FROM producers "
            "WHERE producer_country IS NOT NULL AND TRIM(producer_country)!='' "
            "ORDER BY producer_country"
        ).fetchall()
    ]
    regions = [
        r[0] for r in db.execute(
            "SELECT DISTINCT producer_region FROM producers "
            "WHERE producer_region IS NOT NULL AND TRIM(producer_region)!='' "
            "ORDER BY producer_region"
        ).fetchall()
    ]
    importers = [
        r[0] for r in db.execute(
            """SELECT DISTINCT i.importer_name
               FROM importers i
               JOIN distributions d ON d.importer_id = i.importer_id
               JOIN producers p ON p.producer_id = d.producer_id
               WHERE i.importer_name IS NOT NULL AND TRIM(i.importer_name)!=''
               ORDER BY i.importer_name COLLATE NOCASE"""
        ).fetchall()
    ]
    return countries, regions, importers


def _get_stats(db):
    """Layered FL-first scorecard for the dashboard header."""
    from wineroutes.ops.scorecard import compute_scorecard

    s = compute_scorecard(db)
    countries = db.execute(
        "SELECT COUNT(DISTINCT producer_country) FROM producers WHERE producer_country IS NOT NULL"
    ).fetchone()[0]
    return {
        "total": s["total"],
        "importers": s["importers"],
        "fl_named": s["fl_named"],
        "fl_high_conf": s["fl_high_conf"],
        "fl_actionable": s["fl_actionable"],
        "fl_named_pct": s["pct"]["fl_named"],
        "fl_high_conf_pct": s["pct"]["fl_high_conf"],
        "fl_actionable_pct": s["pct"]["fl_actionable"],
        "countries": countries,
        "queues": s["queues"],
    }


@views_bp.route("/")
@login_required
def dashboard():
    page = max(1, request.args.get("page", 1, type=int))
    sort = request.args.get("sort", "producer_name")
    order = request.args.get("order", "asc")

    # Whitelist sort columns
    allowed_sorts = {
        "producer_name", "producer_country", "producer_region",
        "importer_name", "fl_distributor", "fl_confidence",
        "ny_distributor", "ny_confidence",
    }
    if sort not in allowed_sorts:
        sort = "producer_name"
    if order not in ("asc", "desc"):
        order = "asc"

    where, values = _build_where(request.args)

    # Count
    count_sql = f"SELECT COUNT(*) FROM ({PRODUCER_QUERY}{where})"
    total_rows = g.db.execute(count_sql, values).fetchone()[0]
    total_pages = max(1, math.ceil(total_rows / PAGE_SIZE))
    page = min(page, total_pages)

    # Fetch page
    offset = (page - 1) * PAGE_SIZE
    data_sql = f"{PRODUCER_QUERY}{where} ORDER BY {sort} COLLATE NOCASE {order} LIMIT ? OFFSET ?"
    rows = g.db.execute(data_sql, values + [PAGE_SIZE, offset]).fetchall()

    stats = _get_stats(g.db)
    countries, regions, importers = _get_filter_options(g.db)

    return render_template(
        "dashboard.html",
        rows=rows,
        stats=stats,
        countries=countries,
        regions=regions,
        importers=importers,
        page=page,
        total_pages=total_pages,
        total_rows=total_rows,
        sort=sort,
        order=order,
        filters=request.args,
        queues=QUEUES,
        active_queue=request.args.get("queue", ""),
    )


@views_bp.route("/api/producers")
@login_required
def api_producers():
    page = max(1, request.args.get("page", 1, type=int))
    where, values = _build_where(request.args)

    count_sql = f"SELECT COUNT(*) FROM ({PRODUCER_QUERY}{where})"
    total_rows = g.db.execute(count_sql, values).fetchone()[0]
    total_pages = max(1, math.ceil(total_rows / PAGE_SIZE))

    sort = request.args.get("sort", "producer_name")
    order = request.args.get("order", "asc")
    allowed_sorts = {
        "producer_name", "producer_country", "producer_region",
        "importer_name", "fl_distributor", "ny_distributor",
    }
    if sort not in allowed_sorts:
        sort = "producer_name"
    if order not in ("asc", "desc"):
        order = "asc"

    offset = (page - 1) * PAGE_SIZE
    data_sql = f"{PRODUCER_QUERY}{where} ORDER BY {sort} COLLATE NOCASE {order} LIMIT ? OFFSET ?"
    rows = g.db.execute(data_sql, values + [PAGE_SIZE, offset]).fetchall()

    return jsonify({
        "rows": [dict(r) for r in rows],
        "page": page,
        "total_pages": total_pages,
        "total_rows": total_rows,
    })


@views_bp.route("/export/csv")
@admin_required
def export_csv():
    where, values = _build_where(request.args)
    sql = f"{PRODUCER_QUERY}{where} ORDER BY producer_name COLLATE NOCASE"
    rows = g.db.execute(sql, values).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Producer", "Country", "Region", "Importer",
        "FL Distributor", "FL Confidence", "NY Distributor", "NY Confidence",
    ])
    for r in rows:
        writer.writerow([
            r["producer_name"], r["producer_country"], r["producer_region"],
            r["importer_name"], r["fl_distributor"], r["fl_confidence"],
            r["ny_distributor"], r["ny_confidence"],
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=wineroutes_export.csv"},
    )


def _upload_dir() -> Path:
    from wineroutes.paths import UPLOAD_DIR, ensure_dirs

    ensure_dirs()
    return UPLOAD_DIR


@views_bp.route("/submit", methods=["GET", "POST"])
@login_required
def submit_list():
    """Users send a book to Jonathan. Nothing is written to producers."""
    from urllib.parse import quote as urlquote
    from wineroutes.paths import SUBMIT_DIR, ensure_dirs

    if request.method == "GET":
        return render_template(
            "submit.html",
            intake_email=LIST_INTAKE_EMAIL,
            intake_subject=LIST_INTAKE_SUBJECT,
        )

    org_type = request.form.get("org_type", "importer").strip()
    org_name = request.form.get("org_name", "").strip()
    state = request.form.get("state", "").strip().upper()
    note = request.form.get("note", "").strip()
    uploaded = request.files.get("portfolio")

    if not org_name:
        flash("Organization name is required.", "error")
        return render_template(
            "submit.html",
            intake_email=LIST_INTAKE_EMAIL,
            intake_subject=LIST_INTAKE_SUBJECT,
        )
    if not uploaded or not uploaded.filename:
        flash("Attach the importer or distributor list.", "error")
        return render_template(
            "submit.html",
            intake_email=LIST_INTAKE_EMAIL,
            intake_subject=LIST_INTAKE_SUBJECT,
        )

    ensure_dirs()
    SUBMIT_DIR.mkdir(parents=True, exist_ok=True)
    token = str(uuid.uuid4())
    safe_name = Path(uploaded.filename).name
    dest = SUBMIT_DIR / f"{token}_{safe_name}"
    uploaded.save(dest)
    meta = {
        "token": token,
        "org_type": org_type,
        "org_name": org_name,
        "state": state,
        "note": note,
        "filename": safe_name,
        "saved_as": str(dest),
        "submitted_by": g.user["username"],
    }
    (SUBMIT_DIR / f"{token}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    kind = "importer book" if org_type == "importer" else "distributor book"
    body = (
        f"New {kind} for WineRoutes.\n"
        f"Organization: {org_name}\n"
        f"State: {state or 'n/a'}\n"
        f"From: {g.user['display_name'] or g.user['username']}\n"
        f"File to attach: {safe_name}\n"
        f"{('Note: ' + note) if note else ''}"
    ).strip()
    mailto = (
        f"mailto:{LIST_INTAKE_EMAIL}"
        f"?subject={urlquote(LIST_INTAKE_SUBJECT, safe='')}"
        f"&body={urlquote(body, safe='')}"
    )
    return render_template(
        "submit.html",
        intake_email=LIST_INTAKE_EMAIL,
        intake_subject=LIST_INTAKE_SUBJECT,
        mailto=mailto,
        email_body=body,
        saved=meta,
    )


@views_bp.route("/upload", methods=["GET", "POST"])
@admin_required
def upload_portfolio():
    """Upload an importer or distributor book (PDF/CSV/XLSX/TXT) and preview names."""
    if request.method == "GET":
        return render_template("upload.html", preview=None)

    org_type = request.form.get("org_type", "distributor").strip()
    org_name = request.form.get("org_name", "").strip()
    self_distributes = request.form.get("self_distributes") == "on"
    uploaded = request.files.get("portfolio")

    if not org_name:
        flash("Organization name is required.", "error")
        return render_template("upload.html", preview=None)
    if not uploaded or not uploaded.filename:
        flash("Choose a portfolio file (PDF, CSV, XLSX, or TXT).", "error")
        return render_template("upload.html", preview=None)

    from wineroutes.ingest.portfolio import parse_portfolio

    data = uploaded.read()
    parsed = parse_portfolio(uploaded.filename, data, allow_single_word=True)
    if not parsed.names:
        flash(
            "No producer names extracted. Try a CSV/XLSX with a Producer column, "
            "or a TXT file with one name per line.",
            "error",
        )
        return render_template("upload.html", preview=None, parse_warnings=parsed.warnings)

    token = str(uuid.uuid4())
    payload = {
        "token": token,
        "org_type": org_type,
        "org_name": org_name,
        "self_distributes": self_distributes,
        "filename": uploaded.filename,
        "names": parsed.names,
        "rejected_sample": parsed.rejected[:30],
        "source_format": parsed.source_format,
        "uploaded_by": g.user["username"],
    }
    dest = _upload_dir() / f"{token}.json"
    dest.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return render_template("upload.html", preview=payload, parse_warnings=parsed.warnings)


@views_bp.route("/upload/commit", methods=["POST"])
@admin_required
def commit_upload():
    token = request.form.get("token", "").strip()
    path = _upload_dir() / f"{token}.json"
    if not token or not path.exists():
        flash("Upload preview expired. Please upload the file again.", "error")
        return redirect(url_for("views.upload_portfolio"))

    payload = json.loads(path.read_text(encoding="utf-8"))
    names = payload.get("names") or []
    org_type = payload.get("org_type")
    org_name = payload.get("org_name")
    self_distributes = bool(payload.get("self_distributes"))

    from wineroutes.store.api import Candidate, write_candidates
    from wineroutes.export.snapshots import export_json

    candidates = []
    for name in names:
        if org_type == "distributor":
            cand = Candidate(
                producer_name=name,
                state="FL",
                distributor_name=org_name,
                evidence_kind="portfolio_upload",
                confidence="high",
                source_name="portfolio_upload",
                source_url=payload.get("filename"),
                notes=f"Uploaded FL {org_type} book: {org_name}",
                allow_single_word=True,
            )
        else:
            cand = Candidate(
                producer_name=name,
                state="FL",
                importer_name=org_name,
                distributor_name=org_name if self_distributes else None,
                evidence_kind="portfolio_upload" if self_distributes else "importer_book",
                confidence="high" if self_distributes else "medium",
                source_name="portfolio_upload",
                source_url=payload.get("filename"),
                notes=f"Uploaded FL {org_type} book: {org_name}",
                allow_single_word=True,
            )
        candidates.append(cand)

    result = write_candidates(g.db, candidates, source_id="portfolio_upload")
    export_json(g.db)
    flash(
        f"Ingested {org_name}: added={result.added}, updated={result.updated}, "
        f"skipped={result.skipped}, rejected={result.rejected}.",
        "success",
    )
    return redirect(url_for("views.dashboard", q=org_name))
