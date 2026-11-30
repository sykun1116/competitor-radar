"""키워드 종류 분류: brand(브랜드) / generic(일반) / unknown(확인 필요)"""
from pathlib import Path

import yaml

CFG = Path(__file__).resolve().parent.parent / "config" / "brands.yaml"


def _n(s):
    return str(s).replace(" ", "").lower()


CATS = CFG.parent / "categories.yaml"
_GENERIC = None
_INTENT = []


def load():
    global _GENERIC
    d = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    words = {_n(w) for w in d.get("generic_words") or []}
    try:
        cats = yaml.safe_load(CATS.read_text(encoding="utf-8")) or {}
        for cs in cats.get("groups", {}).values():
            for spec in cs.values():
                words |= {_n(w) for w in spec.get("seeds") or []}
    except FileNotFoundError:
        pass
    _GENERIC = sorted((w for w in words if w), key=len, reverse=True)
    global _INTENT
    _INTENT = [_n(w) for w in d.get("intent_words") or []]
    return [_n(b) for b in d.get("brands") or []], [_n(x) for x in d.get("exclude") or []]


def is_generic(keyword):
    """키워드가 일반 단어들로만 이루어져 있으면 True (예: 수분크림추천 = 수분크림+추천)"""
    k = _n(keyword)
    if not _GENERIC:
        return False
    # 앞에서부터 가장 긴 일반 단어를 떼어내는 방식 (간단한 동적계획법)
    n = len(k)
    ok = [False] * (n + 1)
    ok[0] = True
    for i in range(n):
        if not ok[i]:
            continue
        for w in _GENERIC:
            if k.startswith(w, i):
                ok[i + len(w)] = True
        if k[i].isdigit():
            ok[i + 1] = True
    return ok[n]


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
    kind = meta.get("kind", "unknown")
    if kind == "unknown" and (is_generic(keyword) or any(w in _n(keyword) for w in _INTENT)):
        return "generic"
    return kind
