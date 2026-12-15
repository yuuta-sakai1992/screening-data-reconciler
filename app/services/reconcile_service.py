import csv
import io
import re
from collections import defaultdict
from typing import Dict, List, Any, Tuple, Optional
from .item_rules import (
    ITEM_DEFINITIONS,
    ALLOWED_QUALITATIVE,
    ALLOWED_RANKS,
    ALLOWED_IMAGE_JUDGMENTS,
    get_expected_items_for_patient,
)

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NUM_PATTERN = re.compile(r"^-?\d+(\.\d+)?$")
ALNUM_PATTERN = re.compile(r"^[A-Za-z0-9]+$")


def decode_csv_bytes(raw: bytes) -> List[Dict[str, str]]:
    text = None
    for enc in ("utf-8-sig", "cp932", "utf-8"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("CSVの文字コードを判別できませんでした（UTF-8またはShift_JISを使用してください）。")

    reader = csv.DictReader(io.StringIO(text))
    rows: List[Dict[str, str]] = []
    for row in reader:
        cleaned = {
            (k.strip() if k else ""): (v.strip() if v is not None else "")
            for k, v in row.items()
        }
        if any(cleaned.values()):
            rows.append(cleaned)
    return rows


def _is_valid_date(val: str) -> bool:
    if not DATE_PATTERN.match(val):
        return False
    y, m, d = map(int, val.split("-"))
    return 1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31


def _check_panic(item_name: str, val: float) -> Tuple[bool, str]:
    rule = ITEM_DEFINITIONS.get(item_name, {})
    if "panic_high" in rule and val >= rule["panic_high"]:
        return True, f"パニック値上限基準（{rule['panic_high']}以上）を超過（測定値: {val}）"
    if "panic_low" in rule and val <= rule["panic_low"]:
        return True, f"パニック値下限基準（{rule['panic_low']}以下）を下回る（測定値: {val}）"
    if "panic_low_lt" in rule and val < rule["panic_low_lt"]:
        return True, f"パニック値下限基準（{rule['panic_low_lt']}未満）を下回る（測定値: {val}）"
    return False, ""


def reconcile_records(
    order_rows: List[Dict[str, str]],
    result_rows: List[Dict[str, str]],
    stage: int = 3,
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    def add_error(
        err_type: str,
        channel: str,
        pid: str,
        name: str,
        item: str,
        field: str,
        expected_val: str,
        actual_val: str,
        detail: str,
    ):
        errors.append(
            {
                "category": "エラー",
                "type": err_type,
                "channel": channel,
                "patient_id": pid,
                "name": name,
                "item": item,
                "field": field,
                "master_val": expected_val,
                "input_val": actual_val,
                "detail": detail,
            }
        )

    def add_warning(
        warn_type: str,
        channel: str,
        row: Dict[str, str],
        val_str: str,
        detail: str,
        priority: str = "通常",
        panic_id: str = "",
    ):
        warnings.append(
            {
                "category": "警告",
                "type": warn_type,
                "priority": priority,
                "status": "未処理",
                "panic_id": panic_id,
                "channel": channel,
                "patient_id": row.get("受診者ID", ""),
                "name": row.get("氏名", ""),
                "item": row.get("検査項目", ""),
                "val": val_str,
                "detail": detail,
            }
        )

    # 1. 受診者予定リスト（order_rows）の重複確認とマップ化
    order_map: Dict[str, Dict[str, str]] = {}
    dup_order_ids = set()
    order_groups: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for r in order_rows:
        order_groups[r.get("受診者ID", "")].append(r)

    for pid, rows in order_groups.items():
        if len(rows) > 1:
            dup_order_ids.add(pid)
            r0 = rows[0]
            add_error(
                "キー重複（予定側）",
                "自動計算",
                pid,
                r0.get("氏名", ""),
                "受診者予定",
                "受診者ID",
                f"重複（{len(rows)}件検出）",
                "-",
                f"受診者予定リスト内に同一IDが{len(rows)}件重複しています",
            )
        else:
            order_map[pid] = rows[0]
    # 2. 健診結果データ（result_rows）のキー重複確認（OCR・USB取込経路のみ対象）
    result_groups: Dict[Tuple[str, str], List[Dict[str, str]]] = defaultdict(list)
    for r in result_rows:
        result_groups[(r.get("受診者ID", ""), r.get("検査項目", ""))].append(r)

    unique_dates = sorted({r.get("受診日", "") for r in order_map.values() if r.get("受診日", "")}, reverse=True)
    active_target_date = target_date.strip() if target_date else ""
    if not active_target_date and len(unique_dates) >= 3:
        if stage == 1:
            active_target_date = unique_dates[0]
        elif stage == 2:
            active_target_date = unique_dates[1]
        elif len(unique_dates) == 3:
            active_target_date = unique_dates[2]

    def _is_item_in_stage(item_name: str) -> bool:
        rule = ITEM_DEFINITIONS.get(item_name)
        if not rule:
            return True
        return rule.get("stage", 1) <= stage

    def _is_target_date(d: str) -> bool:
        if target_date and target_date.strip():
            return d == target_date.strip()
        if len(unique_dates) < 3:
            return True
        if stage == 1:
            return d == unique_dates[0]
        if stage == 2:
            return d == unique_dates[1]
        return d in unique_dates[2:]

    dup_result_keys = set()
    for key, rows in result_groups.items():
        item_name = key[1]
        ch = ITEM_DEFINITIONS.get(item_name, {}).get("channel", "不明")
        row_date = rows[0].get("受診日", "")
        if len(rows) > 1 and ch in ("OCR", "USB取込") and _is_item_in_stage(item_name) and _is_target_date(row_date):
            dup_result_keys.add(key)
            r0 = rows[0]
            distinct_vals: List[str] = []
            for r in rows:
                v = r.get("測定値", "") or "（空欄）"
                if v not in distinct_vals:
                    distinct_vals.append(v)
            val_display = f"{' / '.join(distinct_vals)}（{len(rows)}件検出）"
            add_error(
                "キー重複（結果側）",
                ch,
                key[0],
                r0.get("氏名", ""),
                item_name,
                "受診者ID+検査項目",
                "-",
                val_display,
                f"すでにデータが入力されています（二重取り込みの疑い：{len(rows)}件検出）",
            )

    valid_results = {k: v[0] for k, v in result_groups.items() if k not in dup_result_keys}

    # 3. 受付未登録の結果チェック（受診者ID単位で1行に集約）
    unregistered_by_pid: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for (pid, item_name), r_row in valid_results.items():
        if pid not in order_map and pid not in dup_order_ids and _is_item_in_stage(item_name):
            unregistered_by_pid[pid].append(r_row)

    for pid, u_rows in unregistered_by_pid.items():
        r0 = u_rows[0]
        if not _is_target_date(r0.get("受診日", "")):
            continue
        channels = []
        for r in u_rows:
            c = ITEM_DEFINITIONS.get(r.get("検査項目", ""), {}).get("channel", "不明")
            if c not in channels:
                channels.append(c)
        ch_display = channels[0] if len(channels) == 1 else "複数経路"
        add_error(
            "受付未登録の結果",
            ch_display,
            pid,
            r0.get("氏名", ""),
            "（全項目）",
            "受診者ID",
            "（予定リストなし）",
            f"結果{len(u_rows)}項目あり",
            "予定リストにありません。飛び込み・日程変更なら受付登録を確認してください。そうでなければIDの入力ミスの疑いがあります",
        )

    # 4. 受診日ごとの進捗グループ判定（最新日=段階1, 2番目=段階2, 3番目以前=段階3）
    target_order_map: Dict[str, Dict[str, str]] = {}
    for pid, o_row in order_map.items():
        d = o_row.get("受診日", "")
        if _is_target_date(d):
            target_order_map[pid] = o_row

    # 段階（stage）に応じた必須項目の未入力チェック＆各レコードの異常・警告判定
    matched_count = 0
    expected_total = 0

    for pid, o_row in target_order_map.items():
        gender = o_row.get("性別", "")
        o_name = o_row.get("氏名", "")
        o_date = o_row.get("受診日", "")
        expected_items = get_expected_items_for_patient(gender, stage)
        expected_total += len(expected_items)

        # BMI自動計算検証用に身長・体重を保持
        height_val = None
        weight_val = None

        for item_name in expected_items:
            rule = ITEM_DEFINITIONS.get(item_name, {})
            ch = rule.get("channel", "不明")
            key = (pid, item_name)

            if key in dup_result_keys:
                continue

            if key not in valid_results:
                itype_missing = rule.get("type", "")
                if itype_missing == "judgment":
                    field_name, what = "判定結果", "判定結果"
                elif itype_missing == "numeric":
                    field_name, what = "測定値", "測定値"
                else:
                    field_name, what = "測定値", "値"
                add_error(
                    "未入力（欠落）",
                    ch,
                    pid,
                    o_name,
                    item_name,
                    field_name,
                    f"段階{stage}必須項目",
                    "（未入力）",
                    f"段階{stage}時点で登録されているべき「{item_name}」の{what}が未入力です",
                )
                continue

            r_row = valid_results[key]
            has_row_error = False

            # 予定マスタとの基本属性（氏名・性別・受診日）整合チェック
            for attr, expected_v in (("氏名", o_name), ("性別", gender), ("受診日", o_date)):
                actual_v = r_row.get(attr, "")
                if actual_v != expected_v:
                    has_row_error = True
                    add_error(
                        "属性不一致",
                        ch,
                        pid,
                        o_name,
                        item_name,
                        attr,
                        expected_v,
                        actual_v or "（空欄）",
                        f"受診者予定の「{attr}」と一致しません",
                    )

            # 必須項目空白チェック（測定値・所見コメント）
            i_val = r_row.get("測定値", "")
            comment_val = r_row.get("所見コメント", "")
            if not i_val:
                has_row_error = True
                add_error("必須項目空白", ch, pid, o_name, item_name, "測定値", "必須入力", "（空欄）", "「測定値」が空欄です")
            if not comment_val:
                has_row_error = True
                add_error("必須項目空白", ch, pid, o_name, item_name, "所見コメント", "必須入力", "（空欄）", "「所見コメント」が空欄です")

            # 形式・範囲・OCR誤読・パニック値・急変チェック
            itype = rule.get("type", "")
            if i_val:
                if itype == "numeric":
                    if not NUM_PATTERN.match(i_val):
                        has_row_error = True
                        add_error("形式・範囲異常", ch, pid, o_name, item_name, "測定値", "半角数値", i_val, "数値項目に数字以外の文字が混入しています")
                    else:
                        num_val = float(i_val)
                        if item_name == "身長":
                            height_val = num_val
                        elif item_name == "体重":
                            weight_val = num_val

                        p_min = rule.get("phys_min", -1e9)
                        p_max = rule.get("phys_max", 1e9)
                        ocr_min = rule.get("ocr_min")
                        ocr_max = rule.get("ocr_max")

                        if ch == "OCR" and ocr_min is not None and (num_val < ocr_min or num_val > ocr_max):
                            add_warning(
                                "読み取りミス疑い",
                                ch,
                                r_row,
                                i_val,
                                f"OCR数値が通常範囲外（{ocr_min}〜{ocr_max}）です。桁落ち・誤読の可能性があるため紙の原票を確認してください",
                                priority="要原票確認",
                            )
                        elif num_val < p_min or num_val > p_max:
                            has_row_error = True
                            add_error("形式・範囲異常", ch, pid, o_name, item_name, "測定値", f"{p_min}〜{p_max}", i_val, f"許容範囲外（{p_min}〜{p_max}）の数値です")
                        else:
                            # BMI自動計算との整合チェック
                            if item_name == "BMI" and height_val and weight_val and height_val > 0:
                                calc_bmi = round(weight_val / ((height_val / 100.0) ** 2), 1)
                                if abs(num_val - calc_bmi) >= 0.5:
                                    has_row_error = True
                                    add_error(
                                        "計算不整合（BMI）",
                                        ch,
                                        pid,
                                        o_name,
                                        "BMI",
                                        "測定値",
                                        f"計算値: {calc_bmi}",
                                        i_val,
                                        f"身長({height_val}cm)・体重({weight_val}kg)からの自動計算値({calc_bmi})と一致しません",
                                    )

                            is_panic = False
                            if stage >= 2:
                                is_panic, panic_msg = _check_panic(item_name, num_val)
                                if is_panic:
                                    pid_item = f"{pid}_{item_name}"
                                    add_warning("要即時連絡（パニック値）", ch, r_row, i_val, panic_msg, priority="最優先", panic_id=pid_item)

                            if stage >= 2:
                                prev_str = r_row.get("前回値", "")
                                jump_th = rule.get("jump_diff")
                                if prev_str and NUM_PATTERN.match(prev_str) and jump_th is not None:
                                    diff = abs(num_val - float(prev_str))
                                    if diff >= jump_th:
                                        treating = r_row.get("問診_治療中", "")
                                        if treating == "あり":
                                            add_warning(
                                                "要確認（前回値からの急変）",
                                                ch,
                                                r_row,
                                                i_val,
                                                f"前回値（{prev_str}）から {diff:.1f} 変動【治療中・定期受診あり（優先度：低）】" + (" ※要即時連絡（パニック値）にも該当しています" if is_panic else ""),
                                                priority="低（治療中）",
                                            )
                                        else:
                                            add_warning(
                                                "要確認（前回値からの急変）",
                                                ch,
                                                r_row,
                                                i_val,
                                                f"前回値（{prev_str}）から {diff:.1f} 変動（問診_治療中: {treating or '記載なし'}）" + (" ※要即時連絡（パニック値）にも該当しています" if is_panic else ""),
                                                priority="中",
                                            )
                elif itype == "rank":
                    if i_val not in ALLOWED_RANKS:
                        has_row_error = True
                        add_error("形式・範囲異常", ch, pid, o_name, item_name, "測定値", "A〜E", i_val, "総合判定は半角英字 A〜E のみ許可されています")
                elif itype == "qualitative":
                    if i_val not in ALLOWED_QUALITATIVE:
                        has_row_error = True
                        add_error("形式・範囲異常", ch, pid, o_name, item_name, "測定値", "(-)/(±)/(+)/(++)/(+++)", i_val, "定性項目は規定記号のみ許可されています")
                elif itype == "judgment":
                    if i_val not in ALLOWED_IMAGE_JUDGMENTS:
                        has_row_error = True
                        add_error("形式・範囲異常", ch, pid, o_name, item_name, "測定値", "規定6区分", i_val, "画像判定区分が規定外です（異常なし/軽度異常/要経過観察/要再検査/要精密検査/要治療）")

                elif itype == "alphanumeric":
                    if not ALNUM_PATTERN.match(i_val):
                        has_row_error = True
                        add_error("形式・範囲異常", ch, pid, o_name, item_name, "測定値", "半角英数字", i_val, "フィルム番号は半角英数字のみで入力してください")

            if not has_row_error:
                matched_count += 1

    # 5. 集計（エラー総数 == 種別合計 == 経路別合計）
    error_by_type: Dict[str, int] = defaultdict(int)
    error_by_channel: Dict[str, int] = {
        "OCR": 0,
        "USB取込": 0,
        "手入力": 0,
        "自動計算": 0,
    }
    for e in errors:
        error_by_type[e["type"]] += 1
        ch = e["channel"]
        if ch not in error_by_channel:
            error_by_channel[ch] = 0
        error_by_channel[ch] += 1

    panic_list = [w for w in warnings if w["type"] == "要即時連絡（パニック値）"]
    other_warnings = [w for w in warnings if w["type"] != "要即時連絡（パニック値）"]

    return {
        "summary": {
            "stage": stage,
            "available_dates": unique_dates,
            "selected_date": active_target_date,
            "order_patients": len(target_order_map),
            "expected_total": expected_total,
            "result_total": len(result_rows),
            "matched_count": matched_count,
            "error_total": len(errors),
            "warning_total": len(warnings),
            "panic_total": len(panic_list),
            "error_by_type": dict(error_by_type),
            "error_by_channel": error_by_channel,
        },
        "panic_alerts": panic_list,
        "warnings": other_warnings,
        "errors": errors,
    }
