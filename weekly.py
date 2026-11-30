"""매주 실행: 수집 → 분석 → 저장 → 슬랙 알림

  python weekly.py          # 실제 네이버 API로 실행 (키 필요)
  python weekly.py --demo   # 키 없이 샘플 데이터로 화면/알림 확인
  python weekly.py --no-slack
"""
import argparse
from collections import defaultdict
import datetime as dt
from pathlib import Path

import yaml

from radar import store
from radar.analyze import analyze_keyword, GRADE_ORDER
from radar import slack
from radar import kinds

ROOT = Path(__file__).resolve().parent
KST = dt.timezone(dt.timedelta(hours=9))


def load_config():
    cfg = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    cats = yaml.safe_load((ROOT / "config" / "categories.yaml").read_text(encoding="utf-8"))
    return cfg, cats


def structure_of(cats):
    return {g: list(c.keys()) for g, c in cats["groups"].items()}


def month_keys(start, end_month):
    y, m = int(start[:4]), int(start[5:7])
    out = []
    while (y, m) <= end_month:
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _norm(k):
    return k.replace(" ", "").upper()


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i : i + n]


def run_live(today, cfg, cats):
    from radar.naver import SearchAdClient, OpenApiClient

    ad, oa = SearchAdClient(), OpenApiClient()
    # 시작 전에 두 API 키가 맞는지 먼저 확인
    errs = []
    for name, fn in [("검색광고 API", lambda: ad.keyword_tool(["크림"])[:1]),
                     ("API HUB 검색어 트렌드", lambda: list(oa.trend(["크림"], "2026-01-01", "2026-02-28")))]:
        try:
            print(f"[점검] {name}: OK", fn())
        except Exception as e:
            print(f"[점검] {name}: 실패 → {e}")
            errs.append(name)
    if errs:
        raise SystemExit(f"키 확인 필요: {', '.join(errs)}")
    kws = store.load_keywords()
    exclude = {_norm(x) for x in cats.get("exclude", [])}
    volumes = {}

    # 1) 직접 지정한 추적 키워드 등록
    for g, cs in cats["groups"].items():
        for c, spec in cs.items():
            for k in spec.get("track") or []:
                kws.setdefault(k, {"group": g, "category": c, "source": "track", "first_seen": today, "kind": "brand"})

    # 2) 씨앗 키워드 → 연관 키워드에서 신규 발굴
    #    씨앗 = 설정한 일반 키워드 + 이미 찾은 브랜드 키워드(브랜드 연쇄 발굴)
    brand_seeds = {}
    for k, m in sorted(kws.items(), key=lambda kv: kv[1].get("last_volume", 0), reverse=True):
        if m.get("kind") == "brand":
            brand_seeds.setdefault((m["group"], m["category"]), []).append(k)
    budget = cfg.get("max_brand_seeds", 400)
    seedwords = {(g, c): [_norm(w) for w in (spec.get("seeds") or [])]
                 for g, cs in cats["groups"].items() for c, spec in cs.items()}

    def best_cat(k, cands, current=None):
        """여러 카테고리에서 발견되면, 카테고리 씨앗 단어가 가장 길게 들어간 곳으로"""
        nk = _norm(k)
        scored = [(max([len(w) for w in seedwords.get(gc, []) if w in nk] or [0]), gc) for gc in dict.fromkeys(cands)]
        top = max(sc for sc, _ in scored)
        if top == 0:
            return current or cands[0]
        winners = [gc for sc, gc in scored if sc == top]
        return current if current in winners else winners[0]

    found = defaultdict(list)
    for g, cs in cats["groups"].items():
        for c, spec in cs.items():
            bs = brand_seeds.get((g, c), [])[: max(0, budget)]
            budget -= len(bs)
            seeds = list(dict.fromkeys((spec.get("seeds") or []) + bs))
            for batch in chunks(seeds, 5):
                for row in ad.keyword_tool(batch):
                    volumes[_norm(row["keyword"])] = row["volume"]
                    found[row["keyword"]].append((g, c))

    added = moved = 0
    for k, cands in found.items():
        v = volumes.get(_norm(k), 0)
        if k in kws:
            m = kws[k]
            if m.get("source") == "auto":
                g, c = best_cat(k, cands, (m["group"], m["category"]))
                if (g, c) != (m["group"], m["category"]):
                    m["group"], m["category"] = g, c
                    moved += 1
            continue
        if v < cfg["discover_min_volume"] or _norm(k) in exclude:
            continue
        g, c = best_cat(k, cands)
        kws[k] = {"group": g, "category": c, "source": "auto", "first_seen": today, "kind": "unknown"}
        added += 1
    print(f"[발굴] 카테고리 이동 {moved}개")
    b, x = kinds.load()
    for k, m in kws.items():
        m["kind"] = kinds.classify(k, m, b, x)
    print(f"[발굴] 신규 키워드 {added}개 추가 (총 {len(kws)}개 추적) · 브랜드 씨앗 {sum(len(v) for v in brand_seeds.values())}개 사용")

    # 3) 아직 검색량 없는 추적 키워드 조회
    missing = [k for k in kws if _norm(k) not in volumes]
    for batch in chunks(missing, 5):
        for row in ad.keyword_tool(batch):
            volumes.setdefault(_norm(row["keyword"]), row["volume"])

    # 4) 데이터랩 추이 (기준 근처 이상인 키워드만 → 일일 호출 한도 1,000회 절약)
    last = (dt.date.fromisoformat(today).replace(day=1) - dt.timedelta(days=1))
    months = month_keys(cfg["trend_start"], (last.year, last.month))
    # 일반 키워드는 대시보드에 안 나오므로 추이 조회 생략 (브랜드·확인 필요만) → 실행 시간 단축
    candidates = [k for k in kws if kws[k].get("kind") != "generic"
                  and volumes.get(_norm(k), 0) >= cfg["grade"].get("c_min", cfg["grade"]["b_min"])]
    series = {}
    for batch in chunks(candidates, 5):
        res = oa.trend(batch, cfg["trend_start"], last.isoformat())
        for k in batch:
            m = res.get(k, {})
            series[k] = [m.get(mk, 0.0) for mk in months]
    print(f"[추이] {len(series)}개 키워드 데이터랩 조회")

    # 5) 분석 + 상품수
    rows = []
    for k, meta in kws.items():
        v = volumes.get(_norm(k), 0)
        meta["last_volume"] = v
        r = analyze_keyword(k, meta, v, series.get(k, []), cfg)
        if r["grade"]:
            r["products"] = oa.product_count(k)
        rows.append(r)
    store.save_keywords(kws)
    return rows


def finish(today, rows, cfg, cats, send_slack=True):
    b, x = kinds.load()
    for r in rows:
        r["kind"] = kinds.classify(r["keyword"], {"kind": r.get("kind", "unknown")}, b, x)
        r["brand"] = kinds.brand_of(r["keyword"], b) if r["kind"] == "brand" else None
    rows.sort(key=lambda r: (GRADE_ORDER[r["grade"]], -r["volume"]))
    prev_date, prev_rows = store.previous_snapshot(today)
    changes = store.compare(rows, prev_rows)
    store.save_snapshot(today, rows, changes, prev_date, structure_of(cats))
    graded = sum(1 for r in rows if r["grade"])
    print(
        f"[저장] {today}: 등급 키워드 {graded}개 / 신규 진입 {len(changes['new_entries'])} "
        f"/ 상승 {len(changes['upgrades'])} / 하락 {len(changes['downgrades'])}"
    )
    if send_slack:
        latest = {"updated": today, "structure": structure_of(cats), "changes": changes, "rows": rows}
        slack.send(latest, cfg["alert_top_n"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="샘플 데이터로 실행")
    ap.add_argument("--no-slack", action="store_true")
    ap.add_argument("--date", help="기록 날짜 (기본: 오늘, KST)")
    a = ap.parse_args()

    cfg, cats = load_config()
    today = a.date or dt.datetime.now(KST).date().isoformat()

    if a.demo:
        from radar.demo import demo_weeks

        for date, rows in demo_weeks(today, cfg, cats):
            finish(date, rows, cfg, cats, send_slack=(date == today and not a.no_slack))
    else:
        rows = run_live(today, cfg, cats)
        finish(today, rows, cfg, cats, send_slack=not a.no_slack)


if __name__ == "__main__":
    main()
