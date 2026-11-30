"""저장소 — 엑셀 대신 JSON 파일로 주차별 스냅샷을 쌓습니다.

docs/data/
  keywords.json              추적 중인 키워드 목록 (카테고리, 처음 발견일)
  snapshots/2026-11-30.json  주차별 분석 결과 전체
  latest.json                대시보드가 읽는 최신 결과 + 지난주 대비 변화
  index.json                 스냅샷 날짜 목록
"""
import json
from pathlib import Path

from .analyze import GRADE_ORDER

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"


def _read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def load_keywords():
    return _read(DATA / "keywords.json", {})


def save_keywords(kws):
    _write(DATA / "keywords.json", kws)


def previous_snapshot(before_date):
    idx = _read(DATA / "index.json", {"dates": []})
    prev = [d for d in idx["dates"] if d < before_date]
    if not prev:
        return None, []
    d = prev[-1]
    return d, _read(DATA / "snapshots" / f"{d}.json", [])


def compare(rows, prev_rows):
    """지난주 대비 변화 계산 → rows에 delta 필드 추가, 변화 요약 반환"""
    prev = {r["keyword"]: r for r in prev_rows}
    new_entries, upgrades, downgrades = [], [], []
    for r in rows:
        p = prev.get(r["keyword"])
        if p and p.get("volume"):
            r["vol_delta"] = round((r["volume"] / p["volume"] - 1) * 100, 1)
        else:
            r["vol_delta"] = None
        r["prev_grade"] = p.get("grade") if p else None
        r["is_new"] = False
        if r["grade"] is None:
            continue
        if not prev_rows:
            continue  # 첫 주는 비교 대상 없음
        if p is None or p.get("grade") is None:
            r["is_new"] = True
            new_entries.append(r["keyword"])
        elif GRADE_ORDER[r["grade"]] < GRADE_ORDER[p["grade"]]:
            upgrades.append(r["keyword"])
        elif GRADE_ORDER[r["grade"]] > GRADE_ORDER[p["grade"]]:
            downgrades.append(r["keyword"])
    return {"new_entries": new_entries, "upgrades": upgrades, "downgrades": downgrades}


def save_snapshot(date, rows, changes, prev_date, structure):
    _write(DATA / "snapshots" / f"{date}.json", rows)
    idx = _read(DATA / "index.json", {"dates": []})
    if date not in idx["dates"]:
        idx["dates"] = sorted(idx["dates"] + [date])
    _write(DATA / "index.json", idx)
    _write(
        DATA / "latest.json",
        {
            "updated": date,
            "prev_date": prev_date,
            "structure": structure,
            "changes": changes,
            # 대시보드용: 일반 키워드는 빼고, 확인 필요 키워드는 추이 그래프 생략 → 파일 크기 줄이기
            "rows": [
                (r if r.get("kind") == "brand" else {**r, "trend": []})
                for r in rows if r.get("kind") != "generic"
            ],
        },
    )
