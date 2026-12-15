import json
from datetime import datetime
from pathlib import Path
from typing import Dict
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from app.services.reconcile_service import decode_csv_bytes, reconcile_records
from app.services.report_service import generate_html_report, generate_diff_csv_bytes

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
SAMPLE_DIR = BASE_DIR / "sample_data"

app = FastAPI(title="健診データ照合・検証ツール")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.post("/api/reconcile")
async def api_reconcile(
    master_file: UploadFile = File(...),
    input_file: UploadFile = File(...),
    stage: int = Form(3),
    target_date: str = Form(""),
):
    try:
        m_rows = decode_csv_bytes(await master_file.read())
        i_rows = decode_csv_bytes(await input_file.read())
        return reconcile_records(m_rows, i_rows, stage=stage, target_date=target_date or None)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/reconcile/sample")
def api_reconcile_sample(stage: int = Form(3), target_date: str = Form("")):
    m_path = SAMPLE_DIR / "master.csv"
    i_path = SAMPLE_DIR / "input.csv"
    if not m_path.exists() or not i_path.exists():
        raise HTTPException(status_code=404, detail="サンプルCSVが見つかりません。")
    m_rows = decode_csv_bytes(m_path.read_bytes())
    i_rows = decode_csv_bytes(i_path.read_bytes())
    return reconcile_records(m_rows, i_rows, stage=stage, target_date=target_date or None)


@app.post("/api/export/html")
def api_export_html(
    result_json: str = Form(...),
    panic_statuses_json: str = Form("{}"),
):
    result = json.loads(result_json)
    statuses: Dict[str, str] = json.loads(panic_statuses_json)
    html_str = generate_html_report(result, statuses)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        content=html_str.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="reconciliation_report_{ts}.html"'},
    )


@app.post("/api/export/csv")
def api_export_csv(
    result_json: str = Form(...),
    panic_statuses_json: str = Form("{}"),
):
    result = json.loads(result_json)
    statuses: Dict[str, str] = json.loads(panic_statuses_json)
    csv_bytes = generate_diff_csv_bytes(result, statuses)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="diff_list_{ts}.csv"'},
    )
