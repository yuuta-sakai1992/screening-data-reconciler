import csv
import html
import io
from datetime import datetime
from typing import Dict, Any, List


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def build_channel_svg(channel_counts: Dict[str, int]) -> str:
    items = list(channel_counts.items())
    max_val = max([v for _, v in items] + [ 1])
    bar_max_w = 340
    row_h = 38
    height = len(items) * row_h + 24
    colors = {
        "OCR": "#2563eb",
        "USB取込": "#059669",
        "手入力": "#d97706",
        "自動計算": "#7c3aed",
    }

    lines = [
        f'<svg xmlns="http://w3.org" width="560" height="{height}" viewBox="0 0 560 {height}" style="max-width:100%;height:auto;font-family:sans-serif;">'
    ]
    for idx, (label, count) in enumerate(items):
        y = 14 + idx * row_h
        w = int((count / max_val) * bar_max_w) if count > 0 else 4
        color = colors.get(label, "#475569")
        lines.append(
            f'<text x="0" y="{y + 18}" font-size="13" fill="#1e293b" font-weight="bold">{_esc(label)}</text>'
        )
        lines.append(
            f'<rect x="165" y="{y + 3}" width="{w}" height="20" rx="4" fill="{color}" />'
        )
        lines.append(
            f'<text x="{173 + w}" y="{y + 18}" font-size="13" fill="#0f172a" font-weight="bold">{count} 件</text>'
        )
    lines.append("</svg>")
    return "\n".join(lines)


def generate_diff_csv_bytes(result: Dict[str, Any], panic_statuses: Dict[str, str]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(
        [
            "区分",
            "検出種別",
            "処理状態",
            "入力経路",
            "受診者ID",
            "氏名",
            "検査項目",
            "対象項目名",
            "基準・予定",
            "実際の値",
            "詳細メッセージ",
        ]
    )

    for p in result.get("panic_alerts", []):
        st = panic_statuses.get(p.get("panic_id", ""), p.get("status", "未処理"))
        writer.writerow(
            [
                "警告",
                p["type"],
                st,
                p["channel"],
                p["patient_id"],
                p["name"],
                p["item"],
                "測定値",
                p["val"],
                p["val"],
                p["detail"],
            ]
        )

    for w in result.get("warnings", []):
        writer.writerow(
            [
                "警告",
                w["type"],
                "-",
                w["channel"],
                w["patient_id"],
                w["name"],
                w["item"],
                "測定値",
                "-",
                w["val"],
                w["detail"],
            ]
        )

    for e in result.get("errors", []):
        writer.writerow(
            [
                "エラー",
                e["type"],
                "-",
                e["channel"],
                e["patient_id"],
                e["name"],
                e["item"],
                e["field"],
                e["master_val"],
                e["input_val"],
                e["detail"],
            ]
        )

    return ("\ufeff" + buf.getvalue()).encode("utf-8")
def generate_html_report(result: Dict[str, Any], panic_statuses: Dict[str, str]) -> str:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    s = result["summary"]
    svg_chart = build_channel_svg(s["error_by_channel"])

    panic_rows_html = []
    for p in result.get("panic_alerts", []):
        st = panic_statuses.get(p.get("panic_id", ""), p.get("status", "未処理"))
        badge_cls = "badge-done" if st == "処理済" else "badge-todo"
        panic_rows_html.append(
            f"<tr><td><span class='{badge_cls}'>{_esc(st)}</span></td>"
            f"<td>{_esc(p['patient_id'])}</td><td>{_esc(p['name'])}</td>"
            f"<td>{_esc(p['item'])}</td><td><strong>{_esc(p['val'])}</strong></td>"
            f"<td>{_esc(p['channel'])}</td><td>{_esc(p['detail'])}</td></tr>"
        )
    if not panic_rows_html:
        panic_rows_html.append("<tr><td colspan='7'>パニック値は検出されませんでした。</td></tr>")

    warn_rows_html = []
    for w in result.get("warnings", []):
        warn_rows_html.append(
            f"<tr><td>{_esc(w['type'])}</td><td>{_esc(w['priority'])}</td>"
            f"<td>{_esc(w['channel'])}</td><td>{_esc(w['patient_id'])}</td>"
            f"<td>{_esc(w['name'])}</td><td>{_esc(w['item'])}</td>"
            f"<td>{_esc(w['val'])}</td><td>{_esc(w['detail'])}</td></tr>"
        )
    if not warn_rows_html:
        warn_rows_html.append("<tr><td colspan='8'>その他の警告はありません。</td></tr>")

    err_rows_html = []
    for e in result.get("errors", []):
        err_rows_html.append(
            f"<tr><td>{_esc(e['type'])}</td><td>{_esc(e['channel'])}</td>"
            f"<td>{_esc(e['patient_id'])}</td><td>{_esc(e['name'])}</td>"
            f"<td>{_esc(e['item'])}</td><td>{_esc(e['field'])}</td>"
            f"<td>{_esc(e['master_val'])}</td><td class='diff-val'>{_esc(e['input_val'])}</td>"
            f"<td>{_esc(e['detail'])}</td></tr>"
        )
    if not err_rows_html:
        err_rows_html.append("<tr><td colspan='9'>データエラーは検出されませんでした。</td></tr>")

    type_rows = "".join(
        f"<tr><td>{_esc(k)}</td><td>{v} 件</td></tr>"
        for k, v in s["error_by_type"].items()
    ) or "<tr><td colspan='2'>0 件</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>健診データ照合・検証レポート</title>
<style>
  body {{ font-family: "Meiryo", sans-serif; background: #f8fafc; color: #0f172a; margin: 24px; }}
  h1 {{ font-size: 22px; border-bottom: 3px solid #1e40af; padding-bottom: 8px; }}
  h2 {{ font-size: 17px; margin-top: 28px; color: #1e3a8a; }}
  .meta {{ color: #475569; font-size: 13px; margin-bottom: 16px; }}
  .cards {{ display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; }}
  .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px 18px; min-width: 140px; }}
  .card .num {{ font-size: 24px; font-weight: bold; margin-top: 4px; }}
  .panic-box {{ background: #fef2f2; border: 2px solid #dc2626; border-radius: 8px; padding: 14px; margin-bottom: 20px; }}
  .panic-box h2 {{ color: #b91c1c; margin-top: 0; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; font-size: 13px; margin-top: 8px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; }}
  th {{ background: #e2e8f0; }}
  .diff-val {{ color: #dc2626; font-weight: bold; }}
  .badge-todo {{ background: #dc2626; color: #fff; padding: 2px 8px; border-radius: 4px; font-weight: bold; }}
  .badge-done {{ background: #16a34a; color: #fff; padding: 2px 8px; border-radius: 4px; font-weight: bold; }}
  .grid-2 {{ display: flex; gap: 20px; flex-wrap: wrap; }}
  .box {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 16px; flex: 1; min-width: 300px; }}
</style>
</head>
<body>
  <h1>健診データ照合・検証レポート（段階{s.get('stage', 3)}チェック）</h1>
  <div class="meta">出力日時: {_esc(now_str)} ／ 完全オフライン単体レポート</div>
  <div class="cards">
    <div class="card"><div>予定受診者数</div><div class="num">{s['order_patients']} 名</div></div>
    <div class="card"><div>必須検査項目数</div><div class="num">{s['expected_total']} 件</div></div>
    <div class="card"><div>正常完了</div><div class="num" style="color:#16a34a;">{s['matched_count']} 件</div></div>
    <div class="card"><div>データエラー総数</div><div class="num" style="color:#dc2626;">{s['error_total']}</div></div>
    <div class="card"><div>パニック値</div><div class="num" style="color:#b91c1c;">{s['panic_total']}</div></div>
  </div>
  <div class="panic-box">
    <h2>要即時連絡（パニック値）一覧・処理状況</h2>
    <table>
      <thead><tr><th>処理状態</th><th>受診者ID</th><th>氏名</th><th>検査項目</th><th>測定値</th><th>経路</th><th>基準・詳細</th></tr></thead>
      <tbody>{''.join(panic_rows_html)}</tbody>
    </table>
  </div>
  <div class="grid-2">
    <div class="box"><h2>入力経路別エラー集計（合計: {s['error_total']}件）</h2>{svg_chart}</div>
    <div class="box"><h2>エラー種別集計（合計: {s['error_total']}件）</h2>
      <table><thead><tr><th>エラー種別</th><th>件数</th></tr></thead><tbody>{type_rows}</tbody></table>
    </div>
  </div>
  <h2>要確認・読み取りミス疑い（警告一覧）</h2>
  <table>
    <thead><tr><th>警告種別</th><th>優先度</th><th>経路</th><th>受診者ID</th><th>氏名</th><th>検査項目</th><th>測定値</th><th>詳細</th></tr></thead>
    <tbody>{''.join(warn_rows_html)}</tbody>
  </table>
  <h2>データエラー詳細一覧</h2>
  <table>
    <thead><tr><th>エラー種別</th><th>入力経路</th><th>受診者ID</th><th>氏名</th><th>検査項目</th><th>対象項目</th><th>基準・予定</th><th>実際の値</th><th>詳細</th></tr></thead>
    <tbody>{''.join(err_rows_html)}</tbody>
  </table>
</body>
</html>"""
