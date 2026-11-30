"""등급 / 트렌드 패턴 / 신생도 / 추정매출 계산

입력: 월 검색량(검색광고 API) + 월별 추이(데이터랩, 2016~)
"""
from statistics import mean, pstdev

# ── 트렌드 패턴 ────────────────────────────────────────────
# 신규      : 검색이 처음 잡힌 지 12개월 이하
# 급가속    : 최근 3개월 평균이 그 전 9개월 평균의 3배 이상
# 재부상    : 한동안 고점 대비 떨어졌다가 최근 3개월이 직전 3개월보다 50%+ 상승
# 성장중    : 최근 3개월이 직전 3개월보다 30%+ 상승
# 고점→하락 : 최근 12개월 고점 대비 현재 60% 이하
# 하락중    : 3개월 연속 감소 & 직전 3개월 대비 15%+ 하락
# 안정      : 최근 12개월 변동계수 15% 미만
# 변동      : 그 외

GROWING = {"신규", "급가속", "재부상", "성장중"}
FALLING = {"고점→하락", "하락중"}


def _safe_mean(xs):
    xs = [x for x in xs]
    return mean(xs) if xs else 0.0


def normalize(series):
    m = max(series) if series else 0
    return [x / m for x in series] if m else [0.0] * len(series)


def age_months(series):
    """처음으로 검색이 잡힌 달부터 현재까지 개월 수 (최고점의 3% 이상을 '잡힘'으로 봄)"""
    s = normalize(series)
    for i, v in enumerate(s):
        if v >= 0.03:
            return len(s) - i
    return 0


def pattern(series):
    """반환: (패턴명, 변화율%)"""
    s = normalize(series)
    if len(s) < 6 or max(s) == 0:
        return "변동", 0
    age = age_months(series)
    last3 = _safe_mean(s[-3:])
    prev3 = _safe_mean(s[-6:-3])
    prev9 = _safe_mean(s[-12:-3])
    growth = (last3 / prev3 - 1) if prev3 > 0 else (9.99 if last3 > 0 else 0)

    if age <= 12:
        return "신규", round(growth * 100)
    if prev9 > 0 and last3 >= 3 * prev9:
        return "급가속", round((last3 / prev9 - 1) * 100)
    hist_peak = max(s[:-3]) if len(s) > 3 else 0
    trough = min(s[-12:-3]) if len(s) >= 12 else min(s[:-3])
    if growth >= 0.5 and hist_peak > 0 and trough <= 0.7 * hist_peak:
        return "재부상", round(growth * 100)
    if growth >= 0.3:
        return "성장중", round(growth * 100)
    peak12 = max(s[-12:])
    if peak12 > 0 and s[-1] <= 0.6 * peak12:
        return "고점→하락", round((s[-1] / peak12 - 1) * 100)
    if len(s) >= 4 and s[-1] < s[-2] < s[-3] < s[-4] and growth <= -0.15:
        return "하락중", round(growth * 100)
    last12 = s[-12:]
    m12 = _safe_mean(last12)
    if m12 > 0 and pstdev(last12) / m12 < 0.15:
        return "안정", round(growth * 100)
    return "변동", round(growth * 100)


def grade(volume, pat, cfg):
    g = cfg["grade"]
    if volume >= g["ss_min"]:
        return "SS"
    if volume >= g["a_min"]:
        if pat in GROWING:
            return "A"
        if pat in FALLING:
            return "1.5"
        return "A-안정"
    if volume >= g["b_min"]:
        if pat in GROWING:
            return "B"
        if pat in FALLING:
            return "B-하락"
        return "B-안정"
    if volume >= g.get("c_min", 10**9):
        return "C"
    return None  # 기준 미달 (저장은 하되 알림·대시보드 기본 화면에선 제외)


GRADE_ORDER = {"SS": 0, "A": 1, "1.5": 2, "A-안정": 3, "B": 4, "B-하락": 5, "B-안정": 6, "C": 7, None: 9}


def status_label(pat, change, age):
    """슬랙/대시보드에 보여줄 한 줄 상태 (스크린샷 형식)"""
    if pat == "신규":
        return f"신규 {age}개월"
    if pat in ("급가속", "재부상", "성장중"):
        return f"{pat} +{change}%"
    if pat == "안정":
        return "🔵안정 1년+"
    if pat == "고점→하락":
        return f"고점→하락 {change}%"
    if pat == "하락중":
        return f"하락중 {change}%"
    return "변동"


def freshness(age):
    if age <= 6:
        return "0-6개월"
    if age <= 12:
        return "7-12개월"
    if age <= 24:
        return "1-2년"
    return "2년+"


def analyze_keyword(kw, meta, volume, series, cfg, products=None):
    pat, change = pattern(series)
    age = age_months(series)
    gr = grade(volume, pat, cfg)
    s = normalize(series)
    return {
        "keyword": kw,
        "group": meta["group"],
        "category": meta["category"],
        "source": meta.get("source", "track"),
        "kind": meta.get("kind", "unknown"),
        "first_seen": meta.get("first_seen"),
        "volume": volume,
        "revenue": volume * cfg["revenue_per_search"],
        "grade": gr,
        "pattern": pat,
        "change": change,
        "age": age,
        "freshness": freshness(age),
        "status": status_label(pat, change, age),
        "products": products,
        "trend": [round(x * 100, 1) for x in s[-24:]],  # 최근 24개월 (자기 최고점=100)
    }
