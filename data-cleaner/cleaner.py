import json
import re
from datetime import datetime
from database import get_connection, get_columns, now_iso

# ─────────────────────────── helpers ────────────────────────────

EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
PHONE_RE = re.compile(r'^\+?[\d\s\-().]{7,20}$')

DATE_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y",
    "%Y/%m/%d", "%d.%m.%Y", "%m.%d.%Y",
    "%Y-%m-%dT%H:%M:%S", "%d-%b-%Y", "%B %d, %Y",
]


def parse_date(val):
    if not val or not isinstance(val, str):
        return None
    v = val.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(v, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def normalize_phone(phone):
    if not phone or not isinstance(phone, str):
        return phone
    digits = re.sub(r'[^\d+]', '', phone.strip())
    if len(digits) == 10 and not digits.startswith('+'):
        return f"+1{digits}"
    return digits


def validate_email(email):
    if not email or not isinstance(email, str):
        return False
    return bool(EMAIL_RE.match(email.strip()))


def validate_phone(phone):
    if not phone or not isinstance(phone, str):
        return False
    return bool(PHONE_RE.match(phone.strip()))


# ─────────────────────────── main cleaner ───────────────────────

class DataCleaner:
    def __init__(self, dataset_id):
        self.dataset_id = dataset_id
        self.conn = get_connection()
        self.columns = get_columns(self.conn, dataset_id)

    def _fetch_all(self):
        rows = self.conn.execute(
            "SELECT id, data FROM records WHERE dataset_id=?",
            (self.dataset_id,)
        ).fetchall()
        return [(r["id"], json.loads(r["data"])) for r in rows]

    def _update_record(self, rid, data, is_dup=None, has_missing=None, is_clean=None):
        upd = "UPDATE records SET data=?, updated_at=?"
        params = [json.dumps(data, ensure_ascii=False), now_iso()]
        if is_dup is not None:
            upd += ", is_duplicate=?"
            params.append(int(is_dup))
        if has_missing is not None:
            upd += ", has_missing=?"
            params.append(int(has_missing))
        if is_clean is not None:
            upd += ", is_clean=?"
            params.append(int(is_clean))
        upd += " WHERE id=?"
        params.append(rid)
        self.conn.execute(upd, params)

    def _log(self, operation, count):
        self.conn.execute(
            "INSERT INTO cleaning_log (dataset_id, operation, records_affected, performed_at) VALUES (?,?,?,?)",
            (self.dataset_id, operation, count, now_iso())
        )

    # ── operations ──────────────────────────────────────────────

    def remove_duplicates(self):
        rows = self._fetch_all()
        seen = {}
        dup_ids = []
        for rid, data in rows:
            key = json.dumps(data, sort_keys=True)
            if key in seen:
                dup_ids.append(rid)
            else:
                seen[key] = rid
        if dup_ids:
            placeholders = ",".join("?" * len(dup_ids))
            self.conn.execute(
                f"DELETE FROM records WHERE id IN ({placeholders})", dup_ids
            )
        # Mark remaining as not duplicate
        self.conn.execute(
            "UPDATE records SET is_duplicate=0, updated_at=? WHERE dataset_id=?",
            (now_iso(), self.dataset_id)
        )
        self._log("remove_duplicates", len(dup_ids))
        self.conn.commit()
        return len(dup_ids)

    def handle_missing_values(self, strategy="fill_empty"):
        """strategy: fill_empty | drop_rows | fill_na"""
        rows = self._fetch_all()
        affected = 0
        drop_ids = []
        for rid, data in rows:
            missing = any(
                v is None or (isinstance(v, str) and v.strip() == "")
                for v in data.values()
            )
            if missing:
                affected += 1
                if strategy == "drop_rows":
                    drop_ids.append(rid)
                else:
                    for k, v in data.items():
                        if v is None or (isinstance(v, str) and v.strip() == ""):
                            data[k] = "N/A" if strategy == "fill_na" else ""
                    self._update_record(rid, data, has_missing=False, is_clean=True)
        if drop_ids:
            placeholders = ",".join("?" * len(drop_ids))
            self.conn.execute(
                f"DELETE FROM records WHERE id IN ({placeholders})", drop_ids
            )
        self._log("handle_missing_values", affected)
        self.conn.commit()
        return affected

    def trim_whitespace(self):
        rows = self._fetch_all()
        affected = 0
        for rid, data in rows:
            cleaned = {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}
            if cleaned != data:
                self._update_record(rid, cleaned)
                affected += 1
        self._log("trim_whitespace", affected)
        self.conn.commit()
        return affected

    def fix_date_formats(self, target_col=None):
        rows = self._fetch_all()
        affected = 0
        for rid, data in rows:
            changed = False
            for k, v in data.items():
                if target_col and k != target_col:
                    continue
                if isinstance(v, str):
                    parsed = parse_date(v)
                    if parsed and parsed != v:
                        data[k] = parsed
                        changed = True
            if changed:
                self._update_record(rid, data)
                affected += 1
        self._log("fix_date_formats", affected)
        self.conn.commit()
        return affected

    def normalize_phones(self, col=None):
        rows = self._fetch_all()
        affected = 0
        phone_cols = [c for c in self.columns if any(x in c.lower() for x in ["phone", "tel", "mobile", "contact"])]
        if col:
            phone_cols = [col]
        for rid, data in rows:
            changed = False
            for k in phone_cols:
                if k in data:
                    normalized = normalize_phone(str(data[k]))
                    if normalized != data[k]:
                        data[k] = normalized
                        changed = True
            if changed:
                self._update_record(rid, data)
                affected += 1
        self._log("normalize_phones", affected)
        self.conn.commit()
        return affected

    def validate_emails(self):
        rows = self._fetch_all()
        invalid = 0
        email_cols = [c for c in self.columns if "email" in c.lower() or "mail" in c.lower()]
        for rid, data in rows:
            for k in email_cols:
                if k in data and data[k]:
                    if not validate_email(str(data[k])):
                        data[k] = f"[INVALID]{data[k]}"
                        invalid += 1
                        self._update_record(rid, data, is_clean=False)
        self._log("validate_emails", invalid)
        self.conn.commit()
        return invalid

    def convert_types(self):
        rows = self._fetch_all()
        affected = 0
        for rid, data in rows:
            changed = False
            for k, v in data.items():
                if isinstance(v, str):
                    stripped = v.strip()
                    # Try int
                    try:
                        data[k] = int(stripped)
                        changed = True
                        continue
                    except (ValueError, TypeError):
                        pass
                    # Try float
                    try:
                        data[k] = float(stripped)
                        changed = True
                        continue
                    except (ValueError, TypeError):
                        pass
            if changed:
                self._update_record(rid, data)
                affected += 1
        self._log("convert_types", affected)
        self.conn.commit()
        return affected

    # ── stats ────────────────────────────────────────────────────

    def compute_stats(self):
        rows = self.conn.execute(
            "SELECT id, data, is_duplicate, has_missing, is_clean FROM records WHERE dataset_id=?",
            (self.dataset_id,)
        ).fetchall()

        total = len(rows)
        dup_count = sum(1 for r in rows if r["is_duplicate"])
        missing_count = 0
        clean_count = 0
        col_stats = {c: {"total": total, "missing": 0, "invalid_email": 0, "invalid_phone": 0} for c in self.columns}

        email_cols = [c for c in self.columns if "email" in c.lower() or "mail" in c.lower()]
        phone_cols = [c for c in self.columns if any(x in c.lower() for x in ["phone", "tel", "mobile"])]

        for r in rows:
            data = json.loads(r["data"])
            has_miss = any(
                v is None or (isinstance(v, str) and v.strip() == "")
                for v in data.values()
            )
            if has_miss:
                missing_count += 1

            # Per column stats
            for c in self.columns:
                v = data.get(c)
                if v is None or (isinstance(v, str) and v.strip() == ""):
                    col_stats[c]["missing"] += 1
                if c in email_cols and v and not validate_email(str(v)):
                    col_stats[c]["invalid_email"] += 1
                if c in phone_cols and v and not validate_phone(str(v)):
                    col_stats[c]["invalid_phone"] += 1

            # Check is_clean: no missing values and not duplicate
            if not has_miss and not r["is_duplicate"]:
                clean_count += 1

        return {
            "total": total,
            "duplicates": dup_count,
            "missing": missing_count,
            "clean": clean_count,
            "column_stats": col_stats,
        }

    def save_snapshot(self, snapshot_type):
        stats = self.compute_stats()
        self.conn.execute(
            """INSERT INTO quality_snapshots
               (dataset_id, snapshot_type, total_records, duplicate_records,
                missing_value_records, clean_records, column_stats, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                self.dataset_id,
                snapshot_type,
                stats["total"],
                stats["duplicates"],
                stats["missing"],
                stats["clean"],
                json.dumps(stats["column_stats"]),
                now_iso(),
            )
        )
        self.conn.commit()
        return stats

    def close(self):
        self.conn.close()
