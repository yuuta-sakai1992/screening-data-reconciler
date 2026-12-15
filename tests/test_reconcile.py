from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app
from app.services.reconcile_service import decode_csv_bytes, reconcile_records
from app.services.report_service import generate_html_report, generate_diff_csv_bytes

BASE_DIR = Path(__file__).resolve().parent.parent

def test_clean_stage1_zero_errors_and_warnings():
    orders = [
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03"},
    ]
    results = [
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "身長", "測定値": "170.0", "前回値": "170.0", "前々回値": "170.0", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "体重", "測定値": "65.0", "前回値": "65.0", "前々回値": "65.0", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "BMI", "測定値": "22.5", "前回値": "22.5", "前々回値": "22.5", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "腹囲", "測定値": "80.0", "前回値": "80.0", "前々回値": "80.0", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "最高血圧", "測定値": "120", "前回値": "118", "前々回値": "115", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "最低血圧", "測定値": "78", "前回値": "76", "前々回値": "75", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "尿蛋白", "測定値": "(-)", "前回値": "(-)", "前々回値": "(-)", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "尿糖", "測定値": "(-)", "前回値": "(-)", "前々回値": "(-)", "所見コメント": "異常なし", "問診_治療中": "なし"},
        {"受診者ID": "P100", "氏名": "正常 太郎", "性別": "男", "受診日": "2026-12-03", "検査項目": "胸部エックス線フィルム番号", "測定値": "XR26120399", "前回値": "", "前々回値": "", "所見コメント": "異常なし", "問診_治療中": "なし"},
    ]
    res = reconcile_records(orders, results, stage=1)
    assert res["summary"]["error_total"] == 0
    assert res["summary"]["warning_total"] == 0
    assert res["summary"]["matched_count"] == 9

def test_sample_data_three_date_groups():
    m_rows = decode_csv_bytes((BASE_DIR / "sample_data" / "master.csv").read_bytes())
    i_rows = decode_csv_bytes((BASE_DIR / "sample_data" / "input.csv").read_bytes())

    # 段階1（本日受診4名）：エラー6件（欠落1, 形式1, 空白1, 重複2, 受付未登録1）・警告1件（OCR桁落ち1）
    res1 = reconcile_records(m_rows, i_rows, stage=1)
    assert res1["summary"]["error_total"] == 6
    assert res1["summary"]["error_by_type"]["受付未登録の結果"] == 1
    assert res1["summary"]["warning_total"] == 1
    assert res1["summary"]["panic_total"] == 0

    # 段階2（前日受診4名）：エラー13件（血液12項目の重複を集約表示12件＋属性不一致1件）・警告2件（パニック値1件＋前回値急変1件）
    res2 = reconcile_records(m_rows, i_rows, stage=2)
    assert res2["summary"]["error_total"] == 13
    assert res2["summary"]["warning_total"] == 2
    assert res2["summary"]["panic_total"] == 1

    # 段階3（数日前受診4名）：エラー3件（手入力：眼底空白1, マンモ欠落1, 総合判定形式1）・警告2件（前回値急変2件：優先度中1＋治療中あり優先度低1）
    res3 = reconcile_records(m_rows, i_rows, stage=3)
    assert res3["summary"]["error_total"] == 3
    assert res3["summary"]["error_by_channel"]["手入力"] == 3
    assert res3["summary"]["warning_total"] == 2
    assert res3["summary"]["panic_total"] == 0

def test_report_and_api_endpoints():
    client = TestClient(app)
    r_sample = client.post("/api/reconcile/sample", data={"stage": "2"})
    assert r_sample.status_code == 200
    data = r_sample.json()
    assert data["summary"]["panic_total"] == 1

    statuses = {"P202_AST": "処理済"}
    html_out = generate_html_report(data, statuses)
    assert "健診データ照合・検証レポート" in html_out
    assert "<svg" in html_out
    assert "処理済" in html_out

    csv_bytes = generate_diff_csv_bytes(data, statuses)
    assert csv_bytes.startswith(b"\xef\xbb\xbf")

