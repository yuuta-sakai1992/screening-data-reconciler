from typing import Dict, Any, List

ALLOWED_QUALITATIVE = {"(-)", "(±)", "(+)", "(++)", "(+++)"}
ALLOWED_RANKS = {"A", "B", "C", "D", "E"}
ALLOWED_IMAGE_JUDGMENTS = {
    "異常なし",
    "軽度異常",
    "要経過観察",
    "要再検査",
    "要精密検査",
    "要治療",
}

# 段階ごとの対象検査項目定義
# stage: 1=当日OCR後, 2=翌日血液・画像USB後, 3=最終手入力後
ITEM_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    # 段階1：当日・OCR経路（7項目）＋ BMI（自動計算）
    "身長": {"stage": 1, "channel": "OCR", "type": "numeric", "phys_min": 100.0, "phys_max": 230.0, "ocr_min": 120.0, "ocr_max": 210.0, "jump_diff": 3.0},
    "体重": {"stage": 1, "channel": "OCR", "type": "numeric", "phys_min": 25.0, "phys_max": 250.0, "ocr_min": 30.0, "ocr_max": 180.0, "jump_diff": 10.0},
    "BMI": {"stage": 1, "channel": "自動計算", "type": "numeric", "phys_min": 10.0, "phys_max": 60.0},
    "腹囲": {"stage": 1, "channel": "OCR", "type": "numeric", "phys_min": 40.0, "phys_max": 180.0, "ocr_min": 45.0, "ocr_max": 150.0, "jump_diff": 10.0},
    "最高血圧": {"stage": 1, "channel": "OCR", "type": "numeric", "phys_min": 30.0, "phys_max": 300.0, "ocr_min": 60.0, "ocr_max": 240.0, "jump_diff": 40.0},
    "最低血圧": {"stage": 1, "channel": "OCR", "type": "numeric", "phys_min": 20.0, "phys_max": 200.0, "ocr_min": 35.0, "ocr_max": 150.0, "jump_diff": 25.0},
    "尿蛋白": {"stage": 1, "channel": "OCR", "type": "qualitative"},
    "尿糖": {"stage": 1, "channel": "OCR", "type": "qualitative"},
    "胸部エックス線フィルム番号": {"stage": 1, "channel": "OCR", "type": "alphanumeric"},
    "マンモグラフィーフィルム番号": {"stage": 1, "channel": "OCR", "type": "alphanumeric", "female_only": True},

    # 段階2：翌日・外注血液USB取込経路（12項目）
    "AST": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 1.0, "phys_max": 5000.0, "jump_diff": 80.0, "panic_high": 500.0},
    "ALT": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 1.0, "phys_max": 5000.0, "jump_diff": 80.0, "panic_high": 500.0},
    "γ-GT": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 1.0, "phys_max": 5000.0, "jump_diff": 150.0, "panic_high": 1500.0},
    "中性脂肪": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 10.0, "phys_max": 3000.0, "jump_diff": 150.0},
    "HDLコレステロール": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 10.0, "phys_max": 200.0, "jump_diff": 30.0},
    "LDLコレステロール": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 10.0, "phys_max": 500.0, "jump_diff": 50.0},
    "空腹時血糖": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 10.0, "phys_max": 1500.0, "jump_diff": 60.0, "panic_low": 50.0, "panic_high": 500.0},
    "HbA1c": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 3.0, "phys_max": 20.0, "jump_diff": 1.5},
    "尿酸": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 0.5, "phys_max": 20.0, "jump_diff": 2.5},
    "クレアチニン": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 0.1, "phys_max": 30.0, "jump_diff": 0.6, "panic_high": 2.0},
    "血色素量": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 2.0, "phys_max": 25.0, "jump_diff": 3.0, "panic_low_lt": 6.0, "panic_high": 20.0},
    "白血球数": {"stage": 2, "channel": "USB取込", "type": "numeric", "phys_min": 0.1, "phys_max": 200.0, "jump_diff": 5.0, "panic_low": 1.0, "panic_high": 30.0},

    # 段階2：翌日・画像系USB取込経路（3項目）
    "胸部エックス線": {"stage": 2, "channel": "USB取込", "type": "judgment"},
    "12誘導心電図": {"stage": 2, "channel": "USB取込", "type": "judgment"},
    "胃部エックス線": {"stage": 2, "channel": "USB取込", "type": "judgment"},

    # 段階3：最終確定・画像系手入力経路（2項目）＋ 総合判定（1項目）
    "眼底検査": {"stage": 3, "channel": "手入力", "type": "judgment"},
    "マンモグラフィー": {"stage": 3, "channel": "手入力", "type": "judgment", "female_only": True},
    "総合判定": {"stage": 3, "channel": "手入力", "type": "rank"},
}


def get_expected_items_for_patient(gender: str, max_stage: int) -> List[str]:
    items: List[str] = []
    for name, rule in ITEM_DEFINITIONS.items():
        if rule["stage"] > max_stage:
            continue
        if rule.get("female_only") and gender != "女":
            continue
        items.append(name)
    return items
