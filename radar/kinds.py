"""키워드 종류 분류: brand(브랜드) / generic(일반) / unknown(확인 필요)"""
from pathlib import Path

import yaml

CFG = Path(__file__).resolve().parent.parent / "config" / "brands.yaml"


def _n(s):
    return str(s).replace(" ", "").lower()


def load():
    d = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    return [_n(b) for b in d.get("brands") or []], [_n(x) for x in d.get("exclude") or []]


def brand_of(keyword, brands):
    k = _n(keyword)
    return max((b for b in brands if b in k), key=len, default=None)


def classify(keyword, meta, brands, exclude):
    k = _n(keyword)
    # 리쥬란앰플 처럼 exclude 단어(리쥬란)를 포함한 브랜드가 있으므로 brand를 먼저, 단 brand보다 긴 exclude는 우선
    hit_b = max((b for b in brands if b in k), key=len, default=None)
    hit_x = max((x for x in exclude if x in k), key=len, default=None)
    if hit_b and (not hit_x or len(hit_b) >= len(hit_x)):
        return "brand"
    if hit_x:
        return "generic"
    return meta.get("kind", "unknown")
