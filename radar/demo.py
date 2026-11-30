"""샘플 데이터 생성기 — API 키 없이 대시보드·슬랙 형식을 확인하기 위한 가짜 데이터.
(브랜드명은 'A사 세럼' 처럼 가상 이름이고 숫자도 임의로 만든 값입니다)
"""
import datetime as dt
import math
import random

from .analyze import analyze_keyword

PRODUCTS = {
    "건강식품": ["유산균", "오메가3", "멀티비타민", "콜라겐", "마그네슘", "루테인", "밀크씨슬", "홍삼스틱"],
    "다이어트식품": ["단백질쉐이크", "단백질바", "곤약젤리", "슬림컷", "식사대용", "카테킨"],
    "스킨케어": ["수분크림", "재생크림", "세럼", "앰플", "토너패드", "아이크림", "주름크림", "진정크림"],
    "마스크팩": ["시트마스크", "모델링팩", "슬리핑팩", "패드마스크"],
    "베이스메이크업": ["쿠션", "파운데이션", "컨실러", "톤업크림"],
    "색조메이크업": ["립틴트", "립스틱", "섀도우팔레트", "블러셔"],
    "선케어": ["선크림", "선스틱", "선쿠션", "톤업선"],
    "남성화장품": ["올인원", "남자쿠션", "남자선크림"],
    "향수": ["오드퍼퓸", "바디미스트", "니치향수"],
    "헤어케어": ["탈모샴푸", "트리트먼트", "헤어에센스"],
    "바디케어": ["바디로션", "바디워시", "핸드크림"],
}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
N = 70  # 개월 수


def _series(kind, rnd):
    t = list(range(N))
    noise = lambda: rnd.uniform(0.92, 1.08)
    if kind == "stable":
        return [50 * noise() for _ in t]
    if kind == "new":
        start = N - rnd.randint(3, 11)
        return [0 if i < start else (10 + 12 * (i - start)) * noise() for i in t]
    if kind == "accel":
        return [8 * noise() if i < N - 3 else (40 + 15 * (i - N + 3)) * noise() for i in t]
    if kind == "resurge":
        return [(60 if i < 30 else 20 if i < N - 3 else 45) * noise() for i in t]
    if kind == "peak":
        return [(30 + 70 * math.exp(-((i - (N - 8)) ** 2) / 8)) * noise() for i in t]
    if kind == "decline":
        return [(80 - 0.6 * i) * (0.9 if i >= N - 4 else 1) ** (i - N + 5 if i >= N - 4 else 0) for i in t]
    return [50 * rnd.uniform(0.5, 1.5) for _ in t]


def _make(cats, seed):
    rnd = random.Random(seed)
    kinds = ["stable"] * 5 + ["new", "accel", "resurge", "peak", "decline", "vol"]
    out, li = [], 0
    for g, cs in cats["groups"].items():
        for c in cs:
            pool = PRODUCTS.get(c, ["제품"])
            n = 14 if g == "식품" or c == "스킨케어" else 8
            for j in range(n):
                name = f"{LETTERS[li % 26]}사 {pool[j % len(pool)]}"
                li += 1
                kind = rnd.choice(kinds)
                big = rnd.random()
                vol = int(rnd.choice([rnd.uniform(5200, 9800), rnd.uniform(10500, 48000),
                                      rnd.uniform(50000, 210000) if big > 0.6 else rnd.uniform(12000, 40000)]))
                out.append((name, g, c, kind, vol, _series(kind, rnd)))
    return out


def demo_weeks(today, cfg, cats):
    """지난주 + 이번주 두 개의 스냅샷 생성 (변화 비교가 보이도록)"""
    base = _make(cats, seed=42)
    prev_date = (dt.date.fromisoformat(today) - dt.timedelta(days=7)).isoformat()
    rnd = random.Random(7)
    weeks = []
    for wi, date in enumerate([prev_date, today]):
        rows = []
        for name, g, c, kind, vol, s in base:
            if wi == 0 and kind in ("new", "accel"):
                v = int(vol * rnd.uniform(0.35, 0.6))  # 지난주엔 기준 미달 → 이번 주 '신규 진입'
                ss = s[:-1] + [s[-2]]
            else:
                v = vol if wi == 1 else int(vol * rnd.uniform(0.9, 1.05))
                ss = s
            meta = {"group": g, "category": c, "source": "auto", "first_seen": prev_date, "kind": "brand"}
            r = analyze_keyword(name, meta, v, ss, cfg, products=rnd.randint(40, 60000))
            rows.append(r)
        weeks.append((date, rows))
    return weeks
