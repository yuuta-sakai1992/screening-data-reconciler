let currentResult = null;
let panicStatuses = {};
let lastRunMode = null;
let userSelectedDate = false;

const esc = (s) =>
  String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

function renderChannelSvg(channelCounts) {
  const entries = Object.entries(channelCounts);
  const maxVal = Math.max(...entries.map(([, v]) => v), 1);
  const colors = {
    "OCR": "#2563eb",
    "USB取込": "#059669",
    "手入力": "#d97706",
    "自動計算": "#7c3aed",
  };
  const h = entries.length * 38 + 20;
  let svg = `<svg width="500" height="${h}" viewBox="0 0 500 ${h}" style="max-width:100%;height:auto;">`;
  entries.forEach(([label, count], i) => {
    const y = 12 + i * 38;
    const w = count > 0 ? Math.round((count / maxVal) * 280) : 4;
    const c = colors[label] || "#475569";
    svg += `<text x="0" y="${y + 18}" font-size="13" font-weight="bold" fill="#1e293b">${esc(label)}</text>`;
    svg += `<rect x="145" y="${y + 3}" width="${w}" height="20" rx="4" fill="${c}"></rect>`;
    svg += `<text x="${153 + w}" y="${y + 18}" font-size="13" font-weight="bold" fill="#0f172a">${count} 件</text>`;
  });
  svg += "</svg>";
  document.getElementById("channelChart").innerHTML = svg;
}

function updatePanicSummary() {
  if (!currentResult) return;
  const alerts = currentResult.panic_alerts || [];
  const todoCount = alerts.filter((p) => (panicStatuses[p.panic_id] || "未処理") === "未処理").length;
  document.getElementById("sumPanic").textContent = `${todoCount} / ${alerts.length}`;
}

function renderPanicTable() {
  const tbody = document.getElementById("panicBody");
  const alerts = currentResult.panic_alerts || [];
  if (!alerts.length) {
    tbody.innerHTML = `<tr><td colspan="7">パニック値は検出されませんでした。</td></tr>`;
    return;
  }
  tbody.innerHTML = alerts
    .map((p) => {
      const st = panicStatuses[p.panic_id] || "未処理";
      const cls = st === "処理済" ? "st-done" : "st-todo";
      return `<tr>
        <td class="nowrap"><button type="button" class="toggle-btn ${cls}" data-pid="${esc(p.panic_id)}">${esc(st)}</button></td>
        <td class="nowrap">${esc(p.patient_id)}</td>
        <td class="nowrap">${esc(p.name)}</td>
        <td class="nowrap">${esc(p.item)}</td>
        <td class="nowrap"><strong>${esc(p.val)}</strong></td>
        <td class="nowrap">${esc(p.channel)}</td>
        <td>${esc(p.detail)}</td>
      </tr>`;
    })
    .join("");

  tbody.querySelectorAll(".toggle-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pid = btn.getAttribute("data-pid");
      panicStatuses[pid] = panicStatuses[pid] === "処理済" ? "未処理" : "処理済";
      renderPanicTable();
      updatePanicSummary();
    });
  });
}

function renderErrorTable() {
  const chFilter = document.getElementById("filterChannel").value;
  const typeFilter = document.getElementById("filterType").value;
  const rows = (currentResult.errors || []).filter((e) => {
    if (chFilter && e.channel !== chFilter) return false;
    if (typeFilter && e.type !== typeFilter) return false;
    return true;
  });
  const tbody = document.getElementById("errorBody");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="9">該当するデータエラーはありません。</td></tr>`;
    return;
  }
  tbody.innerHTML = rows
    .map(
      (e) => `<tr>
        <td class="nowrap">${esc(e.type)}</td>
        <td class="nowrap">${esc(e.channel)}</td>
        <td class="nowrap">${esc(e.patient_id)}</td>
        <td class="nowrap">${esc(e.name)}</td>
        <td class="nowrap">${esc(e.item)}</td>
        <td class="nowrap">${esc(e.field)}</td>
        <td class="nowrap">${esc(e.master_val)}</td>
        <td class="diff-cell nowrap">${esc(e.input_val)}</td>
        <td>${esc(e.detail)}</td>
      </tr>`
    )
    .join("");
}

function renderAll(data) {
  currentResult = data;
  panicStatuses = {};
  (data.panic_alerts || []).forEach((p) => {
    panicStatuses[p.panic_id] = "未処理";
  });

  const s = data.summary;
  const dateSelect = document.getElementById("targetDateSelect");
  if (dateSelect) {
    const dates = s.available_dates || [];
    dateSelect.innerHTML =
      `<option value="">自動判定（段階基準）</option>` +
      dates.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
    dateSelect.value = s.selected_date || "";
    dateSelect.disabled = dates.length === 0;
  }

  document.getElementById("sumPatients").textContent = `${s.order_patients} 名`;
  document.getElementById("sumExpected").textContent = `${s.expected_total} 件`;
  document.getElementById("sumMatched").textContent = `${s.matched_count} 件`;
  document.getElementById("sumError").textContent = `${s.error_total} 件`;
  updatePanicSummary();

  renderPanicTable();
  renderChannelSvg(s.error_by_channel);

  const typeBody = document.getElementById("typeSummaryBody");
  const typeEntries = Object.entries(s.error_by_type);
  typeBody.innerHTML = typeEntries.length
    ? typeEntries.map(([k, v]) => `<tr><td>${esc(k)}</td><td class="nowrap">${v} 件</td></tr>`).join("")
    : `<tr><td colspan="2">0 件</td></tr>`;

  const typeSelect = document.getElementById("filterType");
  typeSelect.innerHTML =
    `<option value="">すべてのエラー種別</option>` +
    typeEntries.map(([k]) => `<option value="${esc(k)}">${esc(k)}</option>`).join("");

  const warnBody = document.getElementById("warnBody");
  const warns = data.warnings || [];
  warnBody.innerHTML = warns.length
    ? warns
        .map(
          (w) => `<tr>
            <td class="nowrap">${esc(w.type)}</td><td class="nowrap">${esc(w.priority)}</td><td class="nowrap">${esc(w.channel)}</td>
            <td class="nowrap">${esc(w.patient_id)}</td><td class="nowrap">${esc(w.name)}</td><td class="nowrap">${esc(w.item)}</td>
            <td class="nowrap">${esc(w.val)}</td><td>${esc(w.detail)}</td>
          </tr>`
        )
        .join("")
    : `<tr><td colspan="8">警告はありません。</td></tr>`;

  renderErrorTable();
  document.getElementById("resultArea").classList.remove("hidden");
}

async function runUpload(targetDate = "") {
  const mFile = document.getElementById("masterFile").files[0];
  const iFile = document.getElementById("inputFile").files[0];
  const stage = document.getElementById("stageSelect").value;
  const msg = document.getElementById("statusMsg");
  if (!mFile || !iFile) {
    msg.textContent = "受診者予定CSVと健診結果CSVの両方を選択してください。";
    return;
  }
  msg.textContent = "照合を実行中...";
  const fd = new FormData();
  fd.append("master_file", mFile);
  fd.append("input_file", iFile);
  fd.append("stage", stage);
  if (targetDate) fd.append("target_date", targetDate);
  const res = await fetch("/api/reconcile", { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json();
    msg.textContent = `エラー: ${err.detail}`;
    return;
  }
  const data = await res.json();
  lastRunMode = "upload";
  msg.textContent = `段階${stage}の照合が完了しました。`;
  renderAll(data);
}

async function runSample(targetDate = "") {
  const stage = document.getElementById("stageSelect").value;
  const msg = document.getElementById("statusMsg");
  msg.textContent = "サンプルデータを読み込み中...";
  const fd = new FormData();
  fd.append("stage", stage);
  if (targetDate) fd.append("target_date", targetDate);
  const res = await fetch("/api/reconcile/sample", { method: "POST", body: fd });
  if (!res.ok) {
    msg.textContent = "サンプルデータの読み込みに失敗しました。";
    return;
  }
  const data = await res.json();
  lastRunMode = "sample";
  msg.textContent = `サンプルデータ（段階${stage}モード）で照合を実行しました。`;
  renderAll(data);
}

document.getElementById("btnRun").addEventListener("click", () => runUpload(""));
document.getElementById("btnSample").addEventListener("click", () => runSample(""));

document.getElementById("stageSelect").addEventListener("change", () => {
  if (!lastRunMode) return;
  const currentDate = targetDateSelectEl ? targetDateSelectEl.value : "";
  if (lastRunMode === "sample") runSample(currentDate);
  else if (lastRunMode === "upload") runUpload(currentDate);
});

const targetDateSelectEl = document.getElementById("targetDateSelect");
if (targetDateSelectEl) {
  targetDateSelectEl.addEventListener("change", () => {
    if (!lastRunMode) return;
    const selectedDate = targetDateSelectEl.value;
    userSelectedDate = selectedDate !== "";
    if (lastRunMode === "sample") runSample(selectedDate);
    else if (lastRunMode === "upload") runUpload(selectedDate);
  });
}

const btnClearEl = document.getElementById("btnClear");
if (btnClearEl) {
  btnClearEl.addEventListener("click", () => {
    document.getElementById("masterFile").value = "";
    document.getElementById("inputFile").value = "";
    currentResult = null;
    panicStatuses = {};
    lastRunMode = null;
    userSelectedDate = false;
    if (targetDateSelectEl) {
      targetDateSelectEl.innerHTML = `<option value="">自動判定（段階基準）</option>`;
      targetDateSelectEl.value = "";
      targetDateSelectEl.disabled = true;
    }
    document.getElementById("filterChannel").value = "";
    document.getElementById("filterType").innerHTML = `<option value="">すべてのエラー種別</option>`;
    document.getElementById("statusMsg").textContent = "";
    document.getElementById("resultArea").classList.add("hidden");
  });
}

document.getElementById("filterChannel").addEventListener("change", renderErrorTable);
document.getElementById("filterType").addEventListener("change", renderErrorTable);

function submitDownload(url) {
  if (!currentResult) return;
  const form = document.createElement("form");
  form.method = "POST";
  form.action = url;
  const in1 = document.createElement("input");
  in1.type = "hidden";
  in1.name = "result_json";
  in1.value = JSON.stringify(currentResult);
  const in2 = document.createElement("input");
  in2.type = "hidden";
  in2.name = "panic_statuses_json";
  in2.value = JSON.stringify(panicStatuses);
  form.appendChild(in1);
  form.appendChild(in2);
  document.body.appendChild(form);
  form.submit();
  form.remove();
}

document.getElementById("btnExportHtml").addEventListener("click", () => submitDownload("/api/export/html"));
document.getElementById("btnExportCsv").addEventListener("click", () => submitDownload("/api/export/csv"));
