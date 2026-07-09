# DataClean Pro — Full-Stack Data Cleaning Application

A complete interactive web application for cleaning, editing, and managing CSV data, built with **Flask + SQLite + Vanilla JS**.

---

## 🚀 Quick Start

### Option A: Double-click (Windows)
```
run.bat
```
Then open **http://127.0.0.1:5000** in your browser.

### Option B: Manual setup
```bash
# 1. Create virtual environment
C:\Users\gokil\.local\bin\python3.11.exe -m venv venv

# 2. Activate venv
venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server
python app.py
```

---

## 📁 Project Structure
```
data-cleaner/
├── app.py              ← Flask app (all API routes)
├── database.py         ← SQLite schema & helpers
├── cleaner.py          ← Data cleaning logic
├── requirements.txt    ← Python dependencies
├── sample_data.csv     ← Test CSV file
├── run.bat             ← Windows startup script
├── uploads/            ← Uploaded CSVs
├── exports/            ← Generated exports
├── templates/
│   └── index.html      ← Frontend SPA
└── static/
    ├── css/style.css   ← Premium dark-theme CSS
    └── js/app.js       ← All frontend JS
```

---

## ✨ Features

### Dashboard
- KPI cards: Total, Duplicates, Missing, Clean records
- Doughnut chart (data quality breakdown)
- Bar chart (column completeness)
- Recent activity log

### Upload CSV
- Drag & drop or click to browse
- Preview first 10 rows before importing
- Auto-import into SQLite

### Editable Data Table (like Excel/Google Sheets)
- Click any cell to edit inline
- Per-row Edit / Save / Cancel / Delete buttons
- Add new rows via modal
- Multi-row selection & bulk delete
- Column sorting (click header)
- Global search + per-column filter
- Pagination (25/50/100 rows)
- Show only Duplicates / Missing rows

### Data Cleaning Operations
| Operation | Description |
|---|---|
| Remove Duplicates | Exact row deduplication |
| Handle Missing Values | Fill empty / fill N/A / drop rows |
| Trim Whitespace | Strip leading/trailing spaces |
| Fix Date Formats | Standardize to YYYY-MM-DD |
| Normalize Phones | Standardize phone numbers |
| Validate Emails | Flag invalid email addresses |
| Convert Types | Auto-detect numbers |
| Run All | All operations at once |

### Quality Report
- Before vs. after comparison table
- Visual bar chart comparison
- Cleaning history log
- Download PDF report

### Downloads
- Cleaned CSV
- Excel (.xlsx)
- PDF Quality Report

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/dashboard` | Stats & chart data |
| POST | `/api/upload` | Upload CSV |
| GET | `/api/records` | Paginated records |
| POST | `/api/records` | Add record |
| PUT | `/api/records/<id>` | Update record |
| DELETE | `/api/records/<id>` | Delete record |
| POST | `/api/records/bulk-delete` | Bulk delete |
| GET | `/api/datasets` | List all datasets |
| DELETE | `/api/datasets/<id>` | Delete dataset |
| POST | `/api/clean` | Run cleaning op |
| GET | `/api/quality-report` | Quality report data |
| GET | `/api/download/csv` | Download CSV |
| GET | `/api/download/excel` | Download Excel |
| GET | `/api/download/pdf` | Download PDF Report |

---

## 🧪 Testing with Sample Data
A `sample_data.csv` file is included with intentional data quality issues:
- 3 exact duplicate rows
- Missing values (name, phone, salary)
- Invalid emails (e.g., `gracelee`, `noah@invalid`)
- Various date formats (MM/DD/YYYY, DD.MM.YYYY, text dates)
- Inconsistent phone formats
- Extra whitespace in names
