/* ============================================================
   DataClean Pro — Full-Stack Frontend Application
   ============================================================ */

'use strict';

// ─── State ────────────────────────────────────────────────────
const State = {
  currentPage: 'dashboard',
  records: [],
  columns: [],
  totalRecords: 0,
  totalPages: 0,
  currentTablePage: 1,
  perPage: 25,
  search: '',
  filterCol: '',
  filterVal: '',
  sortCol: '',
  sortDir: 'asc',
  showDups: false,
  showMissing: false,
  editingRow: null,
  editingData: {},
  selectedRows: new Set(),
  activeDatasetId: null,
  dashboard: {},
};

// ─── API ───────────────────────────────────────────────────────
const API = {
  async get(path) {
    const r = await fetch(path);
    return r.json();
  },
  async post(path, body) {
    const r = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    return r.json();
  },
  async put(path, body) {
    const r = await fetch(path, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    return r.json();
  },
  async del(path) {
    const r = await fetch(path, { method: 'DELETE' });
    return r.json();
  },
};

// ─── Toast System ─────────────────────────────────────────────
const Toast = {
  container: null,
  init() {
    this.container = document.getElementById('toast-container');
  },
  show(type, title, message, duration = 4000) {
    const icons = { success: '✅', error: '❌', info: 'ℹ️', warning: '⚠️' };
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.innerHTML = `
      <span class="toast-icon">${icons[type] || 'ℹ️'}</span>
      <div class="toast-body">
        <div class="toast-title">${title}</div>
        ${message ? `<div class="toast-message">${message}</div>` : ''}
      </div>
      <button class="toast-close" onclick="this.parentElement.remove()">×</button>
    `;
    this.container.appendChild(el);
    if (duration) {
      setTimeout(() => {
        el.style.animation = 'toastOut 0.3s ease forwards';
        setTimeout(() => el.remove(), 300);
      }, duration);
    }
    return el;
  },
  success(title, msg) { return this.show('success', title, msg); },
  error(title, msg)   { return this.show('error', title, msg); },
  info(title, msg)    { return this.show('info', title, msg); },
  warning(title, msg) { return this.show('warning', title, msg); },
};

// ─── Loading ───────────────────────────────────────────────────
const Loading = {
  show(msg = 'Processing...') {
    document.getElementById('loading-overlay').classList.add('active');
    document.getElementById('loading-text').textContent = msg;
  },
  hide() {
    document.getElementById('loading-overlay').classList.remove('active');
  },
};

// ─── Router ────────────────────────────────────────────────────
const Router = {
  navigate(page) {
    // Hide all pages
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    // Show target
    const target = document.getElementById(`page-${page}`);
    if (target) target.classList.add('active');

    // Update nav
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    const navItem = document.querySelector(`.nav-item[data-page="${page}"]`);
    if (navItem) navItem.classList.add('active');

    // Update header
    const titles = {
      dashboard: ['📊 Dashboard', 'Overview of your data quality'],
      upload: ['📤 Upload CSV', 'Import a new CSV dataset'],
      data: ['📋 Data Table', 'View, edit, and manage your records'],
      cleaning: ['🧹 Data Cleaning', 'Apply cleaning operations to your data'],
      report: ['📈 Quality Report', 'Before & after cleaning comparison'],
    };
    const [t, s] = titles[page] || ['DataClean Pro', ''];
    document.getElementById('header-title').textContent = t;
    document.getElementById('header-subtitle').textContent = s;

    State.currentPage = page;

    // Load data for the page
    switch (page) {
      case 'dashboard': Dashboard.load(); break;
      case 'data': DataTable.load(); break;
      case 'report': Report.load(); break;
    }
  },
};

// ─── Dashboard ─────────────────────────────────────────────────
const Dashboard = {
  charts: {},
  async load() {
    try {
      const res = await API.get('/api/dashboard');
      if (res.status !== 'success') return;
      State.dashboard = res.data;
      this.render(res.data);
    } catch (e) {
      console.error('Dashboard load error', e);
    }
  },

  render(data) {
    const noData = !data.has_dataset;

    // KPI cards
    this.setKPI('kpi-total',     data.total || 0);
    this.setKPI('kpi-dups',      data.duplicates || 0);
    this.setKPI('kpi-missing',   data.missing || 0);
    this.setKPI('kpi-clean',     data.clean || 0);

    // Dataset selector in sidebar
    this.renderDatasets(data.datasets || []);

    // Column stats progress bars
    this.renderColumnStats(data.column_stats || {}, data.columns || []);

    // Recent logs
    this.renderLogs(data.recent_logs || []);

    // Charts
    this.renderQualityChart(data);
    this.renderCompletenessChart(data.column_stats || {}, data.columns || []);

    // Empty state
    document.getElementById('dashboard-empty').style.display = noData ? 'block' : 'none';
    document.getElementById('dashboard-content').style.display = noData ? 'none' : 'block';
  },

  setKPI(id, value) {
    const el = document.getElementById(id);
    if (!el) return;
    // Animate counter
    const current = parseInt(el.textContent) || 0;
    const diff = value - current;
    const steps = 20;
    const inc = diff / steps;
    let step = 0;
    const timer = setInterval(() => {
      step++;
      el.textContent = Math.round(current + inc * step).toLocaleString();
      if (step >= steps) { el.textContent = value.toLocaleString(); clearInterval(timer); }
    }, 30);
  },

  renderDatasets(datasets) {
    const container = document.getElementById('sidebar-datasets');
    if (!container) return;
    container.innerHTML = datasets.length ? datasets.map((d, i) => `
      <div class="dataset-item ${i === 0 ? 'active' : ''}" onclick="Dashboard.switchDataset(${d.id}, this)">
        <span class="dataset-dot"></span>
        <span class="dataset-name" title="${d.name}">${d.name}</span>
        <span style="color:var(--text-muted);font-size:10px">${d.row_count}</span>
      </div>
    `).join('') : `<div style="padding:10px 20px;font-size:12px;color:var(--text-muted)">No datasets</div>`;
  },

  async switchDataset(id, el) {
    document.querySelectorAll('.dataset-item').forEach(e => e.classList.remove('active'));
    el.classList.add('active');
    State.activeDatasetId = id;
    await this.load();
    if (State.currentPage === 'data') DataTable.load();
  },

  renderColumnStats(stats, cols) {
    const container = document.getElementById('column-stats-list');
    if (!container) return;
    const items = cols.slice(0, 8).map(col => {
      const s = stats[col] || { completeness: 0, missing: 0, total: 0 };
      const pct = s.completeness || 0;
      const color = pct >= 90 ? 'green' : pct >= 60 ? 'amber' : 'red';
      return `
        <div style="margin-bottom:12px">
          <div style="display:flex;justify-content:space-between;margin-bottom:4px">
            <span style="font-size:12px;color:var(--text-secondary);font-family:'Fira Code',monospace">${col}</span>
            <span style="font-size:12px;font-weight:600;color:var(--accent-${color === 'amber' ? 'amber' : color === 'green' ? 'green' : 'red'})">${pct}%</span>
          </div>
          <div class="progress-bar-wrap">
            <div class="progress-bar-fill ${color}" style="width:${pct}%"></div>
          </div>
          <div style="font-size:10px;color:var(--text-muted)">${s.missing || 0} missing of ${s.total || 0}</div>
        </div>
      `;
    }).join('');
    container.innerHTML = items || '<div class="empty-state" style="padding:20px"><div class="empty-icon" style="font-size:28px">📭</div><div class="empty-text">No data</div></div>';
  },

  renderLogs(logs) {
    const container = document.getElementById('recent-logs');
    if (!container) return;
    if (!logs.length) {
      container.innerHTML = '<div style="padding:16px;text-align:center;color:var(--text-muted);font-size:12px">No cleaning operations performed yet</div>';
      return;
    }
    container.innerHTML = `<div class="log-list">${logs.map(l => `
      <div class="log-item">
        <span class="log-dot"></span>
        <span class="log-op">${formatOperation(l.operation)}</span>
        <span class="log-count">−${l.records_affected}</span>
        <span class="log-time">${formatTimeAgo(l.performed_at)}</span>
      </div>
    `).join('')}</div>`;
  },

  renderQualityChart(data) {
    const ctx = document.getElementById('quality-chart');
    if (!ctx) return;
    if (this.charts.quality) this.charts.quality.destroy();

    const total = data.total || 1;
    const clean = data.clean || 0;
    const dups = data.duplicates || 0;
    const missing = data.missing || 0;
    const other = Math.max(0, total - clean - dups - missing);

    this.charts.quality = new Chart(ctx, {
      type: 'doughnut',
      data: {
        labels: ['Clean', 'Duplicates', 'Missing Values', 'Issues'],
        datasets: [{
          data: [clean, dups, missing, other],
          backgroundColor: ['#10b981', '#f59e0b', '#ef4444', '#6366f1'],
          borderColor: '#111827',
          borderWidth: 3,
          hoverOffset: 6,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '65%',
        plugins: {
          legend: { position: 'bottom', labels: { color: '#94a3b8', font: { size: 11 }, padding: 14 } },
          tooltip: {
            callbacks: {
              label(c) { return ` ${c.label}: ${c.raw} (${((c.raw / total) * 100).toFixed(1)}%)`; },
            },
          },
        },
      },
    });
  },

  renderCompletenessChart(stats, cols) {
    const ctx = document.getElementById('completeness-chart');
    if (!ctx) return;
    if (this.charts.completeness) this.charts.completeness.destroy();
    if (!cols.length) return;

    const labels = cols.slice(0, 10);
    const values = labels.map(c => (stats[c] || {}).completeness || 0);
    const bgColors = values.map(v => v >= 90 ? '#10b981' : v >= 60 ? '#f59e0b' : '#ef4444');

    this.charts.completeness = new Chart(ctx, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          label: 'Completeness %',
          data: values,
          backgroundColor: bgColors,
          borderRadius: 5,
          borderSkipped: false,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: '#94a3b8', font: { size: 10 } }, grid: { display: false } },
          y: {
            min: 0, max: 100,
            ticks: { color: '#94a3b8', font: { size: 11 }, callback: v => v + '%' },
            grid: { color: 'rgba(30,45,69,0.8)' },
          },
        },
        plugins: { legend: { display: false } },
      },
    });
  },
};

// ─── Upload ────────────────────────────────────────────────────
const Upload = {
  init() {
    const zone = document.getElementById('upload-zone');
    const input = document.getElementById('file-input');

    zone.addEventListener('dragover', e => {
      e.preventDefault();
      zone.classList.add('drag-over');
    });
    zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
    zone.addEventListener('drop', e => {
      e.preventDefault();
      zone.classList.remove('drag-over');
      const file = e.dataTransfer.files[0];
      if (file) this.handleFile(file);
    });
    input.addEventListener('change', () => {
      if (input.files[0]) this.handleFile(input.files[0]);
    });
  },

  async handleFile(file) {
    if (!file.name.endsWith('.csv')) {
      Toast.error('Invalid File', 'Please upload a CSV file.');
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      Toast.error('File Too Large', 'Maximum file size is 50MB.');
      return;
    }

    Loading.show('Uploading & parsing CSV...');
    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch('/api/upload', { method: 'POST', body: formData });
      const json = await res.json();
      Loading.hide();

      if (json.status !== 'success') {
        Toast.error('Upload Failed', json.message);
        return;
      }

      const data = json.data;
      Toast.success('Upload Successful', `${data.row_count.toLocaleString()} records imported`);
      this.showPreview(data);
    } catch (e) {
      Loading.hide();
      Toast.error('Upload Error', e.message);
    }
  },

  showPreview(data) {
    const section = document.getElementById('upload-preview-section');
    const tbody = document.getElementById('preview-tbody');
    const thead = document.getElementById('preview-thead');
    const info = document.getElementById('upload-info');

    info.innerHTML = `
      <strong>${data.name}</strong> &bull;
      ${data.row_count.toLocaleString()} rows &bull;
      ${data.columns.length} columns
    `;

    thead.innerHTML = `<tr>${data.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr>`;
    tbody.innerHTML = (data.preview || []).map(row =>
      `<tr>${data.columns.map(c => `<td>${esc(row[c] || '')}</td>`).join('')}</tr>`
    ).join('');

    section.style.display = 'block';
    section.scrollIntoView({ behavior: 'smooth' });
  },
};

// ─── Data Table ────────────────────────────────────────────────
const DataTable = {
  async load(page) {
    if (page) State.currentTablePage = page;
    const params = new URLSearchParams({
      page: State.currentTablePage,
      per_page: State.perPage,
      search: State.search,
      filter_col: State.filterCol,
      filter_val: State.filterVal,
      sort_col: State.sortCol,
      sort_dir: State.sortDir,
      show_dups: State.showDups ? '1' : '',
      show_missing: State.showMissing ? '1' : '',
    });
    if (State.activeDatasetId) params.append('dataset_id', State.activeDatasetId);

    try {
      const res = await API.get(`/api/records?${params}`);
      if (res.status !== 'success') return;
      const data = res.data;

      State.records    = data.records;
      State.columns    = data.columns;
      State.totalRecords = data.total;
      State.totalPages   = data.pages;

      this.renderTable();
      this.renderPagination();
      this.updateFilterCols();
    } catch (e) {
      console.error('Table load error', e);
    }
  },

  renderTable() {
    const thead = document.getElementById('data-thead');
    const tbody = document.getElementById('data-tbody');

    if (!State.columns.length) {
      tbody.innerHTML = `<tr><td colspan="10" style="text-align:center;padding:40px;color:var(--text-muted)">No data loaded. <a href="#" onclick="Router.navigate('upload')">Upload a CSV</a> to get started.</td></tr>`;
      thead.innerHTML = '';
      return;
    }

    // Header
    const checkAll = `<th><input type="checkbox" class="select-checkbox" id="check-all" onchange="DataTable.toggleSelectAll(this)"></th>`;
    const cols = State.columns.map(c => {
      const sorted = State.sortCol === c;
      const icon = sorted ? (State.sortDir === 'asc' ? '▲' : '▼') : '⇅';
      return `<th class="${sorted ? 'sorted' : ''}" onclick="DataTable.sort('${esc(c)}')">
        ${esc(c)} <span class="sort-icon">${icon}</span>
      </th>`;
    }).join('');
    thead.innerHTML = `<tr>${checkAll}${cols}<th>Status</th><th style="text-align:center">Actions</th></tr>`;

    // Body
    if (!State.records.length) {
      tbody.innerHTML = `<tr><td colspan="${State.columns.length + 3}" style="text-align:center;padding:48px;color:var(--text-muted)">No records match your search/filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = State.records.map((row, idx) => {
      const isEditing = State.editingRow === row.id;
      const isDup     = row.is_duplicate;
      const isMiss    = row.has_missing;
      const isClean   = row.is_clean;
      const rowClass  = isEditing ? 'editing-row' : (isDup ? 'dup-row' : isMiss ? 'missing-row' : (idx % 2 ? 'alt-row' : ''));
      const isSelected = State.selectedRows.has(row.id);

      const cells = State.columns.map(col => {
        const val = row.data[col] ?? '';
        if (isEditing) {
          return `<td><input class="cell-input" data-col="${esc(col)}" value="${esc(String(val))}" onkeydown="DataTable.cellKeydown(event, ${row.id})"></td>`;
        }
        const highlighted = State.search ? highlightText(String(val), State.search) : esc(String(val));
        return `<td class="editable-cell" ondblclick="DataTable.startEdit(${row.id})" title="${esc(String(val))}">${highlighted}</td>`;
      }).join('');

      const badge = isDup ? '<span class="row-badge badge-dup">DUP</span>' :
                    isMiss ? '<span class="row-badge badge-miss">MISS</span>' :
                    '<span class="row-badge badge-ok">OK</span>';

      const actions = isEditing ? `
        <button class="btn btn-success btn-xs" onclick="DataTable.saveEdit(${row.id})" title="Save"><span>💾</span> Save</button>
        <button class="btn btn-ghost btn-xs" onclick="DataTable.cancelEdit()" title="Cancel"><span>✕</span> Cancel</button>
      ` : `
        <button class="btn btn-outline btn-xs" onclick="DataTable.startEdit(${row.id})" title="Edit Row" id="edit-btn-${row.id}">✏️ Edit</button>
        <button class="btn btn-danger btn-xs" onclick="DataTable.deleteRecord(${row.id})" title="Delete Row">🗑 Del</button>
      `;

      return `<tr class="${rowClass}" id="row-${row.id}" data-id="${row.id}">
        <td><input type="checkbox" class="select-checkbox row-check" data-id="${row.id}" ${isSelected ? 'checked' : ''} onchange="DataTable.toggleRow(${row.id}, this.checked)"></td>
        ${cells}
        <td>${badge}</td>
        <td class="actions-cell">${actions}</td>
      </tr>`;
    }).join('');
  },

  renderPagination() {
    const container = document.getElementById('pagination');
    const info = document.getElementById('pagination-info');
    const p = State.currentTablePage;
    const total = State.totalPages;
    const count = State.totalRecords;
    const start = (p - 1) * State.perPage + 1;
    const end = Math.min(p * State.perPage, count);

    info.textContent = count ? `Showing ${start}–${end} of ${count.toLocaleString()} records` : 'No records';

    const pages = [];
    pages.push(`<button class="page-btn" onclick="DataTable.load(1)" ${p === 1 ? 'disabled' : ''}>«</button>`);
    pages.push(`<button class="page-btn" onclick="DataTable.load(${p - 1})" ${p === 1 ? 'disabled' : ''}>‹</button>`);

    let start_p = Math.max(1, p - 2);
    let end_p = Math.min(total, start_p + 4);
    start_p = Math.max(1, end_p - 4);
    for (let i = start_p; i <= end_p; i++) {
      pages.push(`<button class="page-btn ${i === p ? 'active' : ''}" onclick="DataTable.load(${i})">${i}</button>`);
    }

    pages.push(`<button class="page-btn" onclick="DataTable.load(${p + 1})" ${p >= total ? 'disabled' : ''}>›</button>`);
    pages.push(`<button class="page-btn" onclick="DataTable.load(${total})" ${p >= total ? 'disabled' : ''}>»</button>`);

    container.innerHTML = pages.join('');
  },

  updateFilterCols() {
    const sel = document.getElementById('filter-col-select');
    if (!sel) return;
    const current = sel.value;
    sel.innerHTML = `<option value="">All columns</option>` +
      State.columns.map(c => `<option value="${esc(c)}" ${current === c ? 'selected' : ''}>${esc(c)}</option>`).join('');
  },

  sort(col) {
    if (State.sortCol === col) {
      State.sortDir = State.sortDir === 'asc' ? 'desc' : 'asc';
    } else {
      State.sortCol = col;
      State.sortDir = 'asc';
    }
    this.load(1);
  },

  startEdit(id) {
    if (State.editingRow !== null && State.editingRow !== id) {
      this.cancelEdit();
    }
    const record = State.records.find(r => r.id === id);
    if (!record) return;
    State.editingRow = id;
    State.editingData = { ...record.data };
    this.renderTable();

    // Focus first input
    setTimeout(() => {
      const first = document.querySelector(`#row-${id} .cell-input`);
      if (first) first.focus();
    }, 50);
  },

  cancelEdit() {
    State.editingRow = null;
    State.editingData = {};
    this.renderTable();
  },

  async saveEdit(id) {
    // Collect values from inputs
    const row = document.getElementById(`row-${id}`);
    const inputs = row.querySelectorAll('.cell-input');
    const data = {};
    inputs.forEach(inp => { data[inp.dataset.col] = inp.value; });

    Loading.show('Saving changes...');
    const res = await API.put(`/api/records/${id}`, { data });
    Loading.hide();

    if (res.status === 'success') {
      Toast.success('Saved', 'Record updated successfully');
      State.editingRow = null;
      State.editingData = {};
      await this.load();
    } else {
      Toast.error('Save Failed', res.message);
    }
  },

  cellKeydown(e, id) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      this.saveEdit(id);
    }
    if (e.key === 'Escape') {
      this.cancelEdit();
    }
    if (e.key === 'Tab') {
      // Tab to next cell
    }
  },

  async deleteRecord(id) {
    if (!confirm('Delete this record? This cannot be undone.')) return;
    Loading.show('Deleting...');
    const res = await API.del(`/api/records/${id}`);
    Loading.hide();
    if (res.status === 'success') {
      Toast.success('Deleted', 'Record removed');
      await this.load();
    } else {
      Toast.error('Delete Failed', res.message);
    }
  },

  async deleteSelected() {
    const ids = [...State.selectedRows];
    if (!ids.length) { Toast.warning('No Selection', 'Select rows to delete'); return; }
    if (!confirm(`Delete ${ids.length} selected records?`)) return;
    Loading.show('Deleting selected...');
    const res = await API.post('/api/records/bulk-delete', { ids });
    Loading.hide();
    if (res.status === 'success') {
      State.selectedRows.clear();
      Toast.success('Deleted', res.message);
      await this.load();
    } else {
      Toast.error('Delete Failed', res.message);
    }
  },

  toggleRow(id, checked) {
    if (checked) State.selectedRows.add(id);
    else State.selectedRows.delete(id);
    this.updateBulkBar();
  },

  toggleSelectAll(checkbox) {
    State.records.forEach(r => {
      if (checkbox.checked) State.selectedRows.add(r.id);
      else State.selectedRows.delete(r.id);
    });
    document.querySelectorAll('.row-check').forEach(c => c.checked = checkbox.checked);
    this.updateBulkBar();
  },

  updateBulkBar() {
    const bar = document.getElementById('bulk-bar');
    const cnt = document.getElementById('bulk-count');
    if (State.selectedRows.size > 0) {
      bar.style.display = 'flex';
      cnt.textContent = State.selectedRows.size;
    } else {
      bar.style.display = 'none';
    }
  },

  applySearch(val) {
    State.search = val;
    State.currentTablePage = 1;
    this.load();
  },

  applyFilter() {
    State.filterCol = document.getElementById('filter-col-select').value;
    State.filterVal = document.getElementById('filter-val-input').value;
    State.currentTablePage = 1;
    this.load();
  },

  clearFilters() {
    State.search = '';
    State.filterCol = '';
    State.filterVal = '';
    State.showDups = false;
    State.showMissing = false;
    document.getElementById('table-search').value = '';
    document.getElementById('filter-col-select').value = '';
    document.getElementById('filter-val-input').value = '';
    document.getElementById('toggle-dups').classList.remove('btn-warning');
    document.getElementById('toggle-missing').classList.remove('btn-danger');
    this.load();
  },

  toggleDups() {
    State.showDups = !State.showDups;
    const btn = document.getElementById('toggle-dups');
    btn.classList.toggle('btn-warning', State.showDups);
    this.load(1);
  },

  toggleMissing() {
    State.showMissing = !State.showMissing;
    const btn = document.getElementById('toggle-missing');
    btn.classList.toggle('btn-danger', State.showMissing);
    this.load(1);
  },
};

// ─── Add Record Modal ──────────────────────────────────────────
const AddRecord = {
  open() {
    if (!State.columns.length) {
      Toast.warning('No Dataset', 'Upload a CSV first');
      Router.navigate('upload');
      return;
    }
    const body = document.getElementById('add-record-fields');
    body.innerHTML = State.columns.map(col => `
      <div class="form-group">
        <label class="form-label">${esc(col)}</label>
        <input class="form-input" id="add-field-${esc(col)}" data-col="${esc(col)}" placeholder="Enter ${esc(col)}...">
      </div>
    `).join('');
    document.getElementById('add-record-modal').classList.add('open');
  },

  close() {
    document.getElementById('add-record-modal').classList.remove('open');
  },

  async save() {
    const data = {};
    document.querySelectorAll('#add-record-fields input').forEach(inp => {
      data[inp.dataset.col] = inp.value;
    });

    Loading.show('Adding record...');
    const res = await API.post('/api/records', { data });
    Loading.hide();

    if (res.status === 'success') {
      Toast.success('Record Added', 'New record saved to database');
      this.close();
      DataTable.load();
    } else {
      Toast.error('Failed', res.message);
    }
  },
};

// ─── Cleaning ──────────────────────────────────────────────────
const Cleaning = {
  async run(operation, options = {}, cardId) {
    if (!State.dashboard.has_dataset) {
      Toast.warning('No Dataset', 'Upload a CSV first');
      return;
    }

    const card = cardId ? document.getElementById(cardId) : null;
    const btn = card ? card.querySelector('.btn') : null;
    if (btn) { btn.disabled = true; btn.innerHTML = '⏳ Running...'; }

    Loading.show(`Running: ${formatOperation(operation)}...`);
    const res = await API.post('/api/clean', { operation, options });
    Loading.hide();

    if (btn) { btn.disabled = false; btn.innerHTML = getCleanBtnLabel(operation); }

    if (res.status === 'success') {
      const d = res.data;
      let msg = '';
      if (d.removed !== undefined) msg = `${d.removed} duplicates removed`;
      else if (d.affected !== undefined) msg = `${d.affected} records processed`;
      else if (d.invalid !== undefined) msg = `${d.invalid} invalid entries flagged`;
      else if (d.duplicates_removed !== undefined) {
        msg = `Dups: ${d.duplicates_removed}, Spaces: ${d.whitespace_fixed}, Emails: ${d.emails_validated}`;
      }

      Toast.success('Cleaning Complete', msg);

      if (card) {
        const resultEl = card.querySelector('.clean-card-result');
        if (resultEl) { resultEl.textContent = msg; resultEl.classList.add('visible'); }
      }

      // Refresh dashboard stats
      Dashboard.load();

      if (d.stats) {
        document.getElementById('kpi-total').textContent   = (d.stats.total || 0).toLocaleString();
        document.getElementById('kpi-dups').textContent    = (d.stats.duplicates || 0).toLocaleString();
        document.getElementById('kpi-missing').textContent = (d.stats.missing || 0).toLocaleString();
        document.getElementById('kpi-clean').textContent   = (d.stats.clean || 0).toLocaleString();
      }
    } else {
      Toast.error('Cleaning Failed', res.message);
    }
  },

  openMissingDialog() {
    document.getElementById('missing-modal').classList.add('open');
  },

  async runMissingStrategy() {
    const strategy = document.getElementById('missing-strategy').value;
    document.getElementById('missing-modal').classList.remove('open');
    await this.run('handle_missing', { strategy }, 'card-missing');
  },
};

// ─── Quality Report ────────────────────────────────────────────
const Report = {
  charts: {},
  async load() {
    const res = await API.get('/api/quality-report');
    if (res.status !== 'success') return;
    const data = res.data;

    if (!data.has_data) {
      document.getElementById('report-empty').style.display = 'block';
      document.getElementById('report-content').style.display = 'none';
      return;
    }
    document.getElementById('report-empty').style.display = 'none';
    document.getElementById('report-content').style.display = 'block';

    this.renderComparison(data.before, data.after);
    this.renderLogs(data.logs);
    this.renderComparisonChart(data.before, data.after);
  },

  renderComparison(before, after) {
    const metrics = [
      { key: 'total_records',         label: 'Total Records',    icon: '📊' },
      { key: 'duplicate_records',     label: 'Duplicates',       icon: '🔁', lower_is_better: true },
      { key: 'missing_value_records', label: 'Missing Values',   icon: '❓', lower_is_better: true },
      { key: 'clean_records',         label: 'Clean Records',    icon: '✅' },
    ];

    const tbody = document.getElementById('report-table-body');
    if (!tbody) return;

    const b = before || {};
    tbody.innerHTML = metrics.map(m => {
      const bVal = b[m.key] ?? '—';
      const aVal = after[m.key] ?? 0;
      const diff = typeof bVal === 'number' ? aVal - bVal : null;
      let diffHtml = '';
      if (diff !== null) {
        const isGood = m.lower_is_better ? diff <= 0 : diff >= 0;
        const sign = diff > 0 ? '+' : '';
        diffHtml = `<span class="${isGood ? 'diff-positive' : 'diff-negative'}">${sign}${diff}</span>`;
      }
      return `<tr>
        <td>${m.icon} ${m.label}</td>
        <td>${typeof bVal === 'number' ? bVal.toLocaleString() : bVal}</td>
        <td>${aVal.toLocaleString()}</td>
        <td>${diffHtml}</td>
      </tr>`;
    }).join('');
  },

  renderLogs(logs) {
    const el = document.getElementById('report-logs');
    if (!el) return;
    el.innerHTML = logs.length ? `<div class="log-list">${logs.map(l => `
      <div class="log-item">
        <span class="log-dot"></span>
        <span class="log-op">${formatOperation(l.operation)}</span>
        <span class="log-count">−${l.records_affected} records</span>
        <span class="log-time">${l.performed_at.slice(0, 19)}</span>
      </div>`).join('')}</div>` : '<p style="color:var(--text-muted);font-size:13px;padding:12px">No operations recorded.</p>';
  },

  renderComparisonChart(before, after) {
    const ctx = document.getElementById('report-chart');
    if (!ctx) return;
    if (this.charts.report) this.charts.report.destroy();
    const b = before || {};
    this.charts.report = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: ['Total Records', 'Duplicates', 'Missing Values', 'Clean Records'],
        datasets: [
          {
            label: 'Before',
            data: [b.total_records || 0, b.duplicate_records || 0, b.missing_value_records || 0, b.clean_records || 0],
            backgroundColor: 'rgba(239,68,68,0.7)', borderRadius: 4,
          },
          {
            label: 'After',
            data: [after.total_records || 0, after.duplicate_records || 0, after.missing_value_records || 0, after.clean_records || 0],
            backgroundColor: 'rgba(16,185,129,0.7)', borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { labels: { color: '#94a3b8' } } },
        scales: {
          x: { ticks: { color: '#94a3b8' }, grid: { display: false } },
          y: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(30,45,69,0.8)' } },
        },
      },
    });
  },
};

// ─── Downloads ─────────────────────────────────────────────────
async function downloadFile(type) {
  const urls = { csv: '/api/download/csv', excel: '/api/download/excel', pdf: '/api/download/pdf' };
  if (!urls[type]) return;
  Loading.show(`Preparing ${type.toUpperCase()} download...`);
  try {
    const a = document.createElement('a');
    a.href = urls[type];
    a.click();
    setTimeout(() => Loading.hide(), 800);
    Toast.success('Download Started', `Your ${type.toUpperCase()} is downloading`);
  } catch (e) {
    Loading.hide();
    Toast.error('Download Failed', e.message);
  }
}

// ─── Utilities ─────────────────────────────────────────────────
function esc(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function highlightText(text, query) {
  if (!query) return esc(text);
  const re = new RegExp(`(${query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
  return esc(text).replace(re, '<mark>$1</mark>');
}

function formatOperation(op) {
  const names = {
    remove_duplicates: '🔁 Remove Duplicates',
    handle_missing: '❓ Handle Missing Values',
    trim_whitespace: '✂️ Trim Whitespace',
    fix_dates: '📅 Fix Date Formats',
    normalize_phones: '📱 Normalize Phones',
    validate_emails: '📧 Validate Emails',
    convert_types: '🔄 Convert Types',
    run_all: '⚡ Run All Cleaning',
  };
  return names[op] || op;
}

function getCleanBtnLabel(op) {
  const labels = {
    remove_duplicates: '🗑 Remove Duplicates',
    handle_missing: '🔧 Handle Missing',
    trim_whitespace: '✂️ Trim Spaces',
    fix_dates: '📅 Fix Dates',
    normalize_phones: '📱 Normalize',
    validate_emails: '✅ Validate Emails',
    convert_types: '🔄 Convert Types',
    run_all: '⚡ Run All',
  };
  return labels[op] || 'Run';
}

function formatTimeAgo(isoStr) {
  const d = new Date(isoStr + 'Z');
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

// ─── Search Debounce ───────────────────────────────────────────
let searchTimer;
function onSearchInput(val) {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => DataTable.applySearch(val), 350);
}

// ─── Init ──────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  Toast.init();
  Upload.init();
  Router.navigate('dashboard');

  // Per-page selector
  const perPageSel = document.getElementById('per-page-select');
  if (perPageSel) {
    perPageSel.addEventListener('change', () => {
      State.perPage = parseInt(perPageSel.value);
      State.currentTablePage = 1;
      DataTable.load();
    });
  }
});
