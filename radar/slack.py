"""슬랙 알림 — Incoming Webhook으로 카테고리별 주간 리포트 전송 (스크린샷 형식)"""
import os
import unicodedata

import requests


def _w(s):
    """한글은 2칸으로 계산 (코드블록 정렬용)"""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _pad(s, width):
    s = str(s)
    while _w(s) > width:  # 너무 길면 자름
        s = s[:-1]
    return s + " " * (width - _w(s))


def _eok(won):
    return f"~{round(won / 1e8):,}억" if won >= 1e8 else f"~{round(won / 1e4):,}만"


def build_messages(latest, top_n=15, dashboard_url=None):
    allg = [r for r in latest["rows"] if r["grade"]]
    rows = [r for r in allg if r.get("kind") == "brand"]
    review = sorted([r for r in allg if r.get("kind") == "unknown"], key=lambda r: -r["volume"])[:10]
    ch = latest["changes"]
    brand_kw = {r["keyword"] for r in rows}
    ch = {k: [x for x in v if x in brand_kw] for k, v in ch.items()}
    head = [
        f"*A급 경쟁사 주간 업데이트* — {latest['updated']}",
        "_브랜드 키워드 · 검색량·추정매출 (검색량 높은 순)_",
    ]
    if ch["new_entries"] or ch["upgrades"]:
        head.append(
            f"⭐ 이번 주 신규 진입 {len(ch['new_entries'])}개 · 등급 상승 {len(ch['upgrades'])}개"
        )
    if review:
        head.append("🔎 새로 발견 · 브랜드인지 확인 필요: " + ", ".join(r["keyword"] for r in review))
    if dashboard_url:
        head.append(f"<{dashboard_url}|📊 대시보드에서 전체 보기>")

    messages, buf = [], "\n".join(head) + "\n"
    for group, cats in latest["structure"].items():
        section = f"\n——— {group} ———\n"
        for cat in cats:
            items = sorted(
                [r for r in rows if r["group"] == group and r["category"] == cat],
                key=lambda r: -r["volume"],
            )[:top_n]
            if not items:
                continue
            lines = []
            for r in items:
                star = " ⭐" if r.get("is_new") else ""
                lines.append(
                    f"{_pad(r['keyword'], 22)} {r['volume']:>8,}  {_pad(_eok(r['revenue']), 7)}  {r['status']}{star}"
                )
            block = f"*{cat}*\n```\n" + "\n".join(lines) + "\n```\n"
            # 슬랙 메시지 길이 제한 대비 → 길면 나눠서 보냄
            if len(buf) + len(section) + len(block) > 3500:
                messages.append(buf)
                buf = ""
            buf += section + block
            section = ""
    if buf.strip():
        messages.append(buf)
    return messages


def send(latest, top_n=15):
    url = os.environ.get("SLACK_WEBHOOK_URL")
    msgs = build_messages(latest, top_n, os.environ.get("DASHBOARD_URL"))
    if not url:
        print("[slack] SLACK_WEBHOOK_URL 없음 → 전송 생략. 미리보기:\n")
        print("\n".join(msgs))
        return
    for m in msgs:
        r = requests.post(url, json={"text": m}, timeout=20)
        r.raise_for_status()
    print(f"[slack] {len(msgs)}개 메시지 전송 완료")
