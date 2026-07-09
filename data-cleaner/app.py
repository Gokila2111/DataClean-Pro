import os
import io
import json
import csv
import math
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_file, abort
from werkzeug.utils import secure_filename
import pandas as pd
from database import init_db, get_connection, get_active_dataset, get_columns, now_iso
from cleaner import DataCleaner

# ─────────────────────── App Setup ──────────────────────────────
app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
app.config["EXPORT_FOLDER"] = os.path.join(os.path.dirname(__file__), "exports")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB

init_db()

# ─────────────────────── Helpers ────────────────────────────────

def success(data=None, message="OK"):
    return jsonify({"status": "success", "message": message, "data": data})


def error(message, code=400):
    return jsonify({"status": "error", "message": message}), code


def _record_to_dict(row):
    d = dict(row)
    d["data"] = json.loads(d["data"])
    return d


def _recompute_flags(conn, dataset_id):
    """Recompute is_duplicate and has_missing for all records in dataset."""
    rows = conn.execute(
        "SELECT id, data FROM records WHERE dataset_id=?", (dataset_id,)
    ).fetchall()
    seen = {}
    for row in rows:
        data = json.loads(row["data"])
        key = json.dumps(data, sort_keys=True)
        is_dup = key in seen
        if not is_dup:
            seen[key] = True
        has_miss = any(
            v is None or (isinstance(v, str) and v.strip() == "")
            for v in data.values()
        )
        is_clean = 1 if (not is_dup and not has_miss) else 0
        conn.execute(
            "UPDATE records SET is_duplicate=?, has_missing=?, is_clean=?, updated_at=? WHERE id=?",
            (int(is_dup), int(has_miss), is_clean, now_iso(), row["id"])
        )
    conn.commit()


# ─────────────────────── Routes ─────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ── Dashboard ────────────────────────────────────────────────────

@app.route("/api/dashboard")
def dashboard():
    conn = get_connection()
    ds = get_active_dataset(conn)
    if not ds:
        conn.close()
        return success({
            "has_dataset": False,
            "total": 0, "duplicates": 0, "missing": 0, "clean": 0,
            "columns": [], "datasets": [], "column_stats": {},
            "recent_logs": []
        })

    dataset_id = ds["id"]
    _recompute_flags(conn, dataset_id)
    columns = get_columns(conn, dataset_id)

    total = conn.execute("SELECT COUNT(*) FROM records WHERE dataset_id=?", (dataset_id,)).fetchone()[0]
    dups = conn.execute("SELECT COUNT(*) FROM records WHERE dataset_id=? AND is_duplicate=1", (dataset_id,)).fetchone()[0]
    missing = conn.execute("SELECT COUNT(*) FROM records WHERE dataset_id=? AND has_missing=1", (dataset_id,)).fetchone()[0]
    clean = conn.execute("SELECT COUNT(*) FROM records WHERE dataset_id=? AND is_clean=1", (dataset_id,)).fetchone()[0]

    # Column completeness stats
    col_stats = {}
    rows = conn.execute("SELECT data FROM records WHERE dataset_id=?", (dataset_id,)).fetchall()
    for col in columns:
        missing_col = sum(
            1 for r in rows
            if not json.loads(r["data"]).get(col) or
               (isinstance(json.loads(r["data"]).get(col), str) and json.loads(r["data"]).get(col).strip() == "")
        )
        col_stats[col] = {
            "total": total,
            "missing": missing_col,
            "completeness": round(((total - missing_col) / total * 100), 1) if total else 0
        }

    # All datasets
    datasets = [dict(r) for r in conn.execute("SELECT * FROM datasets ORDER BY uploaded_at DESC").fetchall()]
    for d2 in datasets:
        d2["columns"] = json.loads(d2["columns"])

    # Recent cleaning log
    logs = [dict(r) for r in conn.execute(
        "SELECT * FROM cleaning_log ORDER BY performed_at DESC LIMIT 10"
    ).fetchall()]

    conn.close()
    return success({
        "has_dataset": True,
        "dataset": {**ds, "columns": json.loads(ds["columns"])},
        "total": total,
        "duplicates": dups,
        "missing": missing,
        "clean": clean,
        "datasets": datasets,
        "column_stats": col_stats,
        "columns": columns,
        "recent_logs": logs,
    })


# ── Upload CSV ───────────────────────────────────────────────────

@app.route("/api/upload", methods=["POST"])
def upload_csv():
    if "file" not in request.files:
        return error("No file part")
    f = request.files["file"]
    if not f.filename:
        return error("No file selected")
    if not f.filename.endswith(".csv"):
        return error("Only CSV files are supported")

    filename = secure_filename(f.filename)
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    f.save(filepath)

    try:
        df = pd.read_csv(filepath, dtype=str)
        df = df.where(pd.notnull(df), "")
        columns = list(df.columns)
        dataset_name = os.path.splitext(filename)[0]
    except Exception as e:
        return error(f"Failed to parse CSV: {str(e)}")

    conn = get_connection()
    ts = now_iso()

    cur = conn.execute(
        "INSERT INTO datasets (name, uploaded_at, row_count, columns) VALUES (?,?,?,?)",
        (dataset_name, ts, len(df), json.dumps(columns))
    )
    dataset_id = cur.lastrowid

    for _, row in df.iterrows():
        data = {col: str(row[col]) if row[col] != "" else "" for col in columns}
        has_miss = any(v == "" for v in data.values())
        conn.execute(
            "INSERT INTO records (dataset_id, data, has_missing, created_at, updated_at) VALUES (?,?,?,?,?)",
            (dataset_id, json.dumps(data, ensure_ascii=False), int(has_miss), ts, ts)
        )

    conn.commit()
    _recompute_flags(conn, dataset_id)

    # Take before snapshot
    cleaner = DataCleaner(dataset_id)
    cleaner.save_snapshot("before")
    cleaner.close()

    # Preview
    preview = df.head(10).to_dict(orient="records")
    conn.close()
    return success({
        "dataset_id": dataset_id,
        "name": dataset_name,
        "columns": columns,
        "row_count": len(df),
        "preview": preview
    }, "CSV uploaded successfully")


# ── Records (CRUD) ───────────────────────────────────────────────

@app.route("/api/records")
def get_records():
    conn = get_connection()
    ds = get_active_dataset(conn)
    if not ds:
        conn.close()
        return success({"records": [], "total": 0, "pages": 0, "columns": []})

    dataset_id = request.args.get("dataset_id", ds["id"], type=int)
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 25, type=int)
    search = request.args.get("search", "").strip()
    filter_col = request.args.get("filter_col", "").strip()
    filter_val = request.args.get("filter_val", "").strip()
    sort_col = request.args.get("sort_col", "").strip()
    sort_dir = request.args.get("sort_dir", "asc").strip()
    show_dups = request.args.get("show_dups", "")
    show_missing = request.args.get("show_missing", "")

    columns = get_columns(conn, dataset_id)

    # Fetch all and filter in Python (flexible for JSON data)
    rows = conn.execute(
        "SELECT * FROM records WHERE dataset_id=? ORDER BY id",
        (dataset_id,)
    ).fetchall()
    records = [_record_to_dict(r) for r in rows]

    # Filters
    if show_dups == "1":
        records = [r for r in records if r["is_duplicate"]]
    if show_missing == "1":
        records = [r for r in records if r["has_missing"]]

    if search:
        sl = search.lower()
        records = [r for r in records if any(sl in str(v).lower() for v in r["data"].values())]

    if filter_col and filter_val:
        fvl = filter_val.lower()
        records = [r for r in records if fvl in str(r["data"].get(filter_col, "")).lower()]

    # Sort
    if sort_col and sort_col in columns:
        reverse = sort_dir.lower() == "desc"
        records.sort(key=lambda r: str(r["data"].get(sort_col, "")), reverse=reverse)

    total = len(records)
    pages = math.ceil(total / per_page) if per_page else 1
    start = (page - 1) * per_page
    records = records[start: start + per_page]

    conn.close()
    return success({
        "records": records,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
        "columns": columns,
    })


@app.route("/api/records", methods=["POST"])
def add_record():
    body = request.json or {}
    dataset_id = body.get("dataset_id")
    data = body.get("data", {})

    conn = get_connection()
    if not dataset_id:
        ds = get_active_dataset(conn)
        if not ds:
            conn.close()
            return error("No active dataset")
        dataset_id = ds["id"]

    has_miss = any(
        v is None or (isinstance(v, str) and v.strip() == "")
        for v in data.values()
    )
    ts = now_iso()
    cur = conn.execute(
        "INSERT INTO records (dataset_id, data, has_missing, created_at, updated_at) VALUES (?,?,?,?,?)",
        (dataset_id, json.dumps(data, ensure_ascii=False), int(has_miss), ts, ts)
    )
    new_id = cur.lastrowid
    conn.execute(
        "UPDATE datasets SET row_count = row_count + 1 WHERE id=?", (dataset_id,)
    )
    _recompute_flags(conn, dataset_id)

    row = conn.execute("SELECT * FROM records WHERE id=?", (new_id,)).fetchone()
    conn.close()
    return success(_record_to_dict(row), "Record added")


@app.route("/api/records/<int:record_id>", methods=["PUT"])
def update_record(record_id):
    body = request.json or {}
    data = body.get("data", {})

    conn = get_connection()
    row = conn.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
    if not row:
        conn.close()
        return error("Record not found", 404)

    has_miss = any(
        v is None or (isinstance(v, str) and v.strip() == "")
        for v in data.values()
    )
    conn.execute(
        "UPDATE records SET data=?, has_missing=?, updated_at=? WHERE id=?",
        (json.dumps(data, ensure_ascii=False), int(has_miss), now_iso(), record_id)
    )
    dataset_id = row["dataset_id"]
    _recompute_flags(conn, dataset_id)

    updated = conn.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
    conn.close()
    return success(_record_to_dict(updated), "Record updated")


@app.route("/api/records/<int:record_id>", methods=["DELETE"])
def delete_record(record_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
    if not row:
        conn.close()
        return error("Record not found", 404)

    dataset_id = row["dataset_id"]
    conn.execute("DELETE FROM records WHERE id=?", (record_id,))
    conn.execute("UPDATE datasets SET row_count = row_count - 1 WHERE id=?", (dataset_id,))
    conn.commit()
    conn.close()
    return success(None, "Record deleted")


@app.route("/api/records/bulk-delete", methods=["POST"])
def bulk_delete():
    body = request.json or {}
    ids = body.get("ids", [])
    if not ids:
        return error("No record IDs provided")

    conn = get_connection()
    placeholders = ",".join("?" * len(ids))
    conn.execute(f"DELETE FROM records WHERE id IN ({placeholders})", ids)
    conn.commit()
    conn.close()
    return success(None, f"Deleted {len(ids)} records")


# ── Dataset Management ───────────────────────────────────────────

@app.route("/api/datasets")
def list_datasets():
    conn = get_connection()
    datasets = [dict(r) for r in conn.execute("SELECT * FROM datasets ORDER BY uploaded_at DESC").fetchall()]
    for d in datasets:
        d["columns"] = json.loads(d["columns"])
    conn.close()
    return success(datasets)


@app.route("/api/datasets/<int:dataset_id>", methods=["DELETE"])
def delete_dataset(dataset_id):
    conn = get_connection()
    conn.execute("DELETE FROM records WHERE dataset_id=?", (dataset_id,))
    conn.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
    conn.execute("DELETE FROM cleaning_log WHERE dataset_id=?", (dataset_id,))
    conn.execute("DELETE FROM quality_snapshots WHERE dataset_id=?", (dataset_id,))
    conn.commit()
    conn.close()
    return success(None, "Dataset deleted")


# ── Data Cleaning ────────────────────────────────────────────────

@app.route("/api/clean", methods=["POST"])
def clean_data():
    body = request.json or {}
    operation = body.get("operation")
    options = body.get("options", {})

    conn = get_connection()
    ds = get_active_dataset(conn)
    conn.close()

    if not ds:
        return error("No dataset loaded")

    dataset_id = ds["id"]
    cleaner = DataCleaner(dataset_id)

    results = {}
    try:
        if operation == "remove_duplicates":
            results["removed"] = cleaner.remove_duplicates()
        elif operation == "handle_missing":
            strategy = options.get("strategy", "fill_empty")
            results["affected"] = cleaner.handle_missing_values(strategy)
        elif operation == "trim_whitespace":
            results["affected"] = cleaner.trim_whitespace()
        elif operation == "fix_dates":
            results["affected"] = cleaner.fix_date_formats(options.get("col"))
        elif operation == "normalize_phones":
            results["affected"] = cleaner.normalize_phones(options.get("col"))
        elif operation == "validate_emails":
            results["invalid"] = cleaner.validate_emails()
        elif operation == "convert_types":
            results["affected"] = cleaner.convert_types()
        elif operation == "run_all":
            results["duplicates_removed"] = cleaner.remove_duplicates()
            results["whitespace_fixed"] = cleaner.trim_whitespace()
            results["dates_fixed"] = cleaner.fix_date_formats()
            results["phones_normalized"] = cleaner.normalize_phones()
            results["emails_validated"] = cleaner.validate_emails()
        else:
            cleaner.close()
            return error(f"Unknown operation: {operation}")

        # Save after snapshot
        stats = cleaner.save_snapshot("after")
        results["stats"] = stats
    finally:
        cleaner.close()

    return success(results, f"Operation '{operation}' completed")


# ── Quality Report ───────────────────────────────────────────────

@app.route("/api/quality-report")
def quality_report():
    conn = get_connection()
    ds = get_active_dataset(conn)
    if not ds:
        conn.close()
        return success({"has_data": False})

    dataset_id = ds["id"]
    snapshots = conn.execute(
        """SELECT * FROM quality_snapshots WHERE dataset_id=?
           ORDER BY created_at""",
        (dataset_id,)
    ).fetchall()

    before = None
    after = None
    for s in snapshots:
        sd = dict(s)
        sd["column_stats"] = json.loads(sd["column_stats"])
        if sd["snapshot_type"] == "before" and before is None:
            before = sd
        if sd["snapshot_type"] == "after":
            after = sd

    # If no after snapshot, compute current stats
    if after is None:
        cleaner = DataCleaner(dataset_id)
        current = cleaner.compute_stats()
        cleaner.close()
        after_data = {
            "total_records": current["total"],
            "duplicate_records": current["duplicates"],
            "missing_value_records": current["missing"],
            "clean_records": current["clean"],
            "column_stats": current["column_stats"],
        }
    else:
        after_data = {
            "total_records": after["total_records"],
            "duplicate_records": after["duplicate_records"],
            "missing_value_records": after["missing_value_records"],
            "clean_records": after["clean_records"],
            "column_stats": after["column_stats"],
        }

    logs = [dict(r) for r in conn.execute(
        "SELECT * FROM cleaning_log WHERE dataset_id=? ORDER BY performed_at",
        (dataset_id,)
    ).fetchall()]

    conn.close()
    return success({
        "has_data": True,
        "dataset": {**ds, "columns": json.loads(ds["columns"])},
        "before": {
            "total_records": before["total_records"] if before else 0,
            "duplicate_records": before["duplicate_records"] if before else 0,
            "missing_value_records": before["missing_value_records"] if before else 0,
            "clean_records": before["clean_records"] if before else 0,
            "column_stats": before["column_stats"] if before else {},
        } if before else None,
        "after": after_data,
        "logs": logs,
    })


# ── Downloads ────────────────────────────────────────────────────

@app.route("/api/download/csv")
def download_csv():
    conn = get_connection()
    ds = get_active_dataset(conn)
    if not ds:
        conn.close()
        return error("No dataset")

    dataset_id = ds["id"]
    columns = get_columns(conn, dataset_id)
    rows = conn.execute(
        "SELECT data FROM records WHERE dataset_id=? ORDER BY id", (dataset_id,)
    ).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        data = json.loads(row["data"])
        writer.writerow({c: data.get(c, "") for c in columns})

    output.seek(0)
    return send_file(
        io.BytesIO(output.read().encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"{ds['name']}_cleaned.csv"
    )


@app.route("/api/download/excel")
def download_excel():
    conn = get_connection()
    ds = get_active_dataset(conn)
    if not ds:
        conn.close()
        return error("No dataset")

    dataset_id = ds["id"]
    columns = get_columns(conn, dataset_id)
    rows = conn.execute(
        "SELECT data FROM records WHERE dataset_id=? ORDER BY id", (dataset_id,)
    ).fetchall()
    conn.close()

    records = [json.loads(r["data"]) for r in rows]
    df = pd.DataFrame(records, columns=columns)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Cleaned Data")

    output.seek(0)
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"{ds['name']}_cleaned.xlsx"
    )


@app.route("/api/download/pdf")
def download_pdf():
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError:
        return error("ReportLab not installed")

    conn = get_connection()
    ds = get_active_dataset(conn)
    if not ds:
        conn.close()
        return error("No dataset")

    dataset_id = ds["id"]
    columns = get_columns(conn, dataset_id)
    rows = conn.execute("SELECT * FROM records WHERE dataset_id=?", (dataset_id,)).fetchall()
    logs = conn.execute(
        "SELECT * FROM cleaning_log WHERE dataset_id=? ORDER BY performed_at",
        (dataset_id,)
    ).fetchall()
    conn.close()

    total = len(rows)
    dups = sum(1 for r in rows if r["is_duplicate"])
    missing = sum(1 for r in rows if r["has_missing"])
    clean = sum(1 for r in rows if r["is_clean"])

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.75*inch, rightMargin=0.75*inch)
    styles = getSampleStyleSheet()
    story = []

    title_style = ParagraphStyle("title", parent=styles["Title"], fontSize=20, spaceAfter=12)
    h2_style = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=13, spaceAfter=6)
    normal = styles["Normal"]

    story.append(Paragraph("Data Quality Report", title_style))
    story.append(Paragraph(f"Dataset: <b>{ds['name']}</b>", normal))
    story.append(Paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC", normal))
    story.append(Spacer(1, 0.3*inch))

    story.append(Paragraph("Summary Statistics", h2_style))
    summary_data = [
        ["Metric", "Count", "Percentage"],
        ["Total Records", str(total), "100%"],
        ["Duplicate Records", str(dups), f"{dups/total*100:.1f}%" if total else "0%"],
        ["Missing Values", str(missing), f"{missing/total*100:.1f}%" if total else "0%"],
        ["Clean Records", str(clean), f"{clean/total*100:.1f}%" if total else "0%"],
    ]
    t = Table(summary_data, colWidths=[3*inch, 1.5*inch, 1.5*inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("PADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.3*inch))

    if logs:
        story.append(Paragraph("Cleaning Operations Performed", h2_style))
        log_data = [["Operation", "Records Affected", "Performed At"]]
        for log in logs:
            log_data.append([log["operation"], str(log["records_affected"]), log["performed_at"][:19]])
        lt = Table(log_data, colWidths=[2.5*inch, 1.5*inch, 2.5*inch])
        lt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3b82f6")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#eff6ff"), colors.white]),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(lt)
        story.append(Spacer(1, 0.3*inch))

    story.append(Paragraph("Column Information", h2_style))
    col_data = [["Column Name"]]
    for c in columns:
        col_data.append([c])
    ct = Table(col_data, colWidths=[6*inch])
    ct.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6366f1")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f5f3ff"), colors.white]),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(ct)

    doc.build(story)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{ds['name']}_quality_report.pdf"
    )


# ── Run ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5000)
