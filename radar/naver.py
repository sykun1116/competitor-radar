"""네이버 API 클라이언트

- 검색광고 API  (keywordstool) : 월간 검색량(PC+모바일) + 연관 키워드
- 데이터랩 검색어 트렌드        : 월별 검색 추이 (2016년~)
  → 2026년 6월부터 네이버 개발자센터가 아니라 NAVER API HUB(네이버 클라우드)에서 제공
- 쇼핑 상품수                    : API HUB에 쇼핑 검색이 없어 기본은 생략
  (예전 개발자센터 키가 있으면 NAVER_LEGACY_CLIENT_ID/SECRET 로 사용 가능)
"""
import base64
import hashlib
import hmac
import os
import time

import requests

SEARCHAD_BASE = "https://api.searchad.naver.com"
HUB_BASE = "https://naverapihub.apigw.ntruss.com"
LEGACY_BASE = "https://openapi.naver.com"


def _to_int(v):
    """검색량이 '< 10' 처럼 문자열로 오는 경우 처리"""
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).replace(",", "").strip()
    if s.startswith("<"):
        return 5
    try:
        return int(float(s))
    except ValueError:
        return 0


class SearchAdClient:
    """네이버 검색광고 API — 키워드 도구"""

    def __init__(self, api_key=None, secret=None, customer_id=None):
        self.api_key = (api_key or os.environ["NAVER_AD_API_KEY"]).strip()
        self.secret = (secret or os.environ["NAVER_AD_SECRET"]).strip()
        import re
        self.customer_id = re.sub(r"\D", "", str(customer_id or os.environ["NAVER_AD_CUSTOMER_ID"]))  # 숫자만

    def _headers(self, method, uri):
        ts = str(int(time.time() * 1000))
        msg = f"{ts}.{method}.{uri}"
        sig = base64.b64encode(
            hmac.new(self.secret.encode(), msg.encode(), hashlib.sha256).digest()
        ).decode()
        return {
            "X-Timestamp": ts,
            "X-API-KEY": self.api_key,
            "X-Customer": str(self.customer_id),
            "X-Signature": sig,
        }

    def keyword_tool(self, hints):
        """hints: 최대 5개 키워드 (띄어쓰기 제거됨)
        반환: [{keyword, volume, pc, mobile}, ...]  (입력 키워드 + 연관 키워드)
        """
        hints = [h.replace(" ", "") for h in hints if h.strip()][:5]
        uri = "/keywordstool"
        for attempt in range(4):
            r = requests.get(
                SEARCHAD_BASE + uri,
                params={"hintKeywords": ",".join(hints), "showDetail": 1},
                headers=self._headers("GET", uri),
                timeout=30,
            )
            if r.status_code == 429:  # 호출 제한 → 잠깐 쉬고 재시도
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"[검색광고 API 오류 {r.status_code}] {r.text[:500]}")
            break
        out = []
        for row in r.json().get("keywordList", []):
            pc = _to_int(row.get("monthlyPcQcCnt", 0))
            mo = _to_int(row.get("monthlyMobileQcCnt", 0))
            out.append({"keyword": row["relKeyword"], "volume": pc + mo, "pc": pc, "mobile": mo})
        time.sleep(0.25)
        return out


class OpenApiClient:
    """NAVER API HUB — 데이터랩 검색어 트렌드 (+ 선택: 예전 개발자센터 키로 쇼핑 상품수)"""

    def __init__(self, client_id=None, client_secret=None):
        self.headers = {
            "X-NCP-APIGW-API-KEY-ID": (client_id or os.environ["NAVER_CLIENT_ID"]).strip(),
            "X-NCP-APIGW-API-KEY": (client_secret or os.environ["NAVER_CLIENT_SECRET"]).strip(),
        }
        lid, lsec = os.environ.get("NAVER_LEGACY_CLIENT_ID"), os.environ.get("NAVER_LEGACY_CLIENT_SECRET")
        self.legacy = {"X-Naver-Client-Id": lid, "X-Naver-Client-Secret": lsec} if lid and lsec else None

    def trend(self, keywords, start, end):
        """5개 묶음으로 조회하고, 묶음이 실패하면 키워드별로 다시 시도. 끝까지 실패한 키워드는 건너뜀."""
        try:
            return self._trend(keywords, start, end)
        except RuntimeError as e:
            if len(keywords) == 1:
                print(f"[추이] 건너뜀: {keywords[0]} ({str(e)[:80]})")
                return {}
            out = {}
            for k in keywords:
                out.update(self.trend([k], start, end))
            return out

    def _trend(self, keywords, start, end):
        """keywords: 최대 5개. 각 키워드를 별도 그룹으로 넣어 월별 비율을 받음.
        반환: {keyword: {"2024-01": ratio, ...}}
        (그룹끼리 상대값이지만, 분석은 키워드별 자기 최고점 기준으로 정규화하므로 문제 없음)
        """
        body = {
            "startDate": start,
            "endDate": end,
            "timeUnit": "month",
            "keywordGroups": [{"groupName": k, "keywords": [k]} for k in keywords[:5]],
        }
        for attempt in range(4):
            r = requests.post(
                HUB_BASE + "/search-trend/v1/search",
                json=body,
                headers={**self.headers, "Content-Type": "application/json"},
                timeout=30,
            )
            if r.status_code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"[API HUB 검색어 트렌드 오류 {r.status_code}] {r.text[:500]}")
            break
        out = {}
        for res in r.json().get("results", []):
            out[res["title"]] = {d["period"][:7]: d["ratio"] for d in res.get("data", [])}
        time.sleep(0.15)
        return out

    def product_count(self, keyword):
        """네이버쇼핑 상품수 — 예전 개발자센터 키가 있을 때만"""
        if not self.legacy:
            return None
        try:
            r = requests.get(
                LEGACY_BASE + "/v1/search/shop.json",
                params={"query": keyword, "display": 1},
                headers=self.legacy,
                timeout=20,
            )
            r.raise_for_status()
            time.sleep(0.1)
            return int(r.json().get("total", 0))
        except Exception:
            return None
