# 급등 경쟁사 레이더

네이버쇼핑 대분류 10개(패션의류·패션잡화·화장품/미용·디지털/가전·가구/인테리어·출산/육아·식품·스포츠/레저·생활/건강·여가/생활편의), 중분류 55개별로 네이버 검색량을 매주 쌓아서 **급등·신규 경쟁 브랜드를 자동으로 찾고**,
매주 월요일 오전 8시에 **슬랙으로 알림** + **웹 대시보드**를 갱신합니다. 엑셀이나 구글시트는 쓰지 않습니다.

```
[매주 월 08:00, GitHub Actions]
  씨앗 키워드(크림, 세럼…) ──▶ 네이버 검색광고 API ──▶ 연관 키워드 중 검색량 1,000+ 자동 발굴 (찾은 브랜드도 다시 씨앗으로)
                                                 └▶ 월간 검색량
  추적 키워드 ──▶ NAVER API HUB 검색어 트렌드 ──▶ 2016년~ 월별 추이 → 패턴·신생도
  ──▶ 등급·추정매출 계산 ──▶ docs/data/*.json 저장 ──▶ 대시보드 갱신 + 슬랙 알림
```

## 등급 · 패턴 기준

| 등급 | 기준 |
|---|---|
| 🔥🔥SS | 월 검색량 50,000+ |
| 🔥A | 10,000+ & 성장 중 (신규·급가속·재부상·성장중) |
| 📊1.5등급 | 10,000+ & 고점→하락 / 하락중 |
| 🔵A-안정 | 10,000+ & 안정·변동 |
| 📌B / 📉B-하락 / 🔵B-안정 | 5,000~10,000 (위와 같은 방식) |
| ⚪C | 1,000~5,000 (작은 브랜드) |

| 패턴 | 판단 방법 (데이터랩 월별 추이) |
|---|---|
| 신규 N개월 | 검색이 처음 잡힌 지 12개월 이하 |
| 급가속 | 최근 3개월 평균 ≥ 그 전 9개월 평균 × 3 |
| 재부상 | 한동안 고점보다 떨어졌다가, 최근 3개월이 직전 3개월보다 50%+ 상승 |
| 성장중 | 최근 3개월이 직전 3개월보다 30%+ 상승 |
| 고점→하락 | 현재가 최근 12개월 고점의 60% 이하 |
| 하락중 | 3개월 연속 감소 & 15%+ 하락 |
| 안정 | 최근 12개월 변동이 작음 |

**추정매출 = 월 검색량 × 10만원** (스크린샷의 99,600 → ~100억 비율). 규모 비교용 대략치이고 `config/settings.yaml`에서 바꿀 수 있습니다.
모든 기준 숫자는 `config/settings.yaml` 한 곳에서 수정합니다.

---

## 설치 방법 (처음 한 번, 약 30분)

### 1. API 키 발급 (모두 무료)

**① 네이버 검색광고 API** — 월간 검색량, 연관 키워드
1. [searchad.naver.com](https://searchad.naver.com) 가입 (광고를 집행하지 않아도 가입 가능)
2. 로그인 → 상단 **도구 → API 사용 관리** → 네이버 검색광고 API 서비스 신청
3. 나오는 **액세스라이선스**, **비밀키**, **CUSTOMER_ID** 세 가지를 복사

**② NAVER API HUB (네이버 클라우드)** — 데이터랩 검색어 트렌드
> 2026년 6월부터 데이터랩 API는 네이버 개발자센터가 아니라 **NAVER API HUB**에서 발급합니다.
1. [ncloud.com](https://www.ncloud.com) 가입 → 콘솔 접속
2. 좌측 상단 **Menu → All Services → Application Services → NAVER API HUB**
3. 좌측 **Application → Application 등록** → API 목록에서 **검색어 트렌드** 선택 → 다음 → 이름 입력 → 완료
4. 등록한 Application 선택 → **API 관리 → 인증 정보**에서 **Client ID**, **Client Secret** 복사
   (현재 한시적 무료. 유료 전환 시 사전 공지 예정)

> 쇼핑 상품수: API HUB에는 쇼핑 검색 API가 없어서 기본은 생략합니다.
> 예전에 개발자센터에서 '검색' API 키를 받아둔 게 있으면 `NAVER_LEGACY_CLIENT_ID`, `NAVER_LEGACY_CLIENT_SECRET` Secret으로 넣으면 상품수도 나옵니다.

**③ 슬랙 Webhook** — 알림 받을 채널
1. [api.slack.com/apps](https://api.slack.com/apps) → **Create New App → From scratch**
2. **Incoming Webhooks** 켜기 → **Add New Webhook to Workspace** → 알림 받을 채널(예: `#a급경쟁사_알림`) 선택
3. 생성된 `https://hooks.slack.com/services/...` 주소 복사

> 메뉴 이름은 사이트 개편에 따라 조금 다를 수 있어요.

### 2. GitHub에 올리기

1. [github.com](https://github.com) 가입 → **New repository** (이름 예: `competitor-radar`)
2. 이 폴더 전체를 업로드 (**Add file → Upload files** 로 드래그해도 됩니다. `.github` 폴더도 꼭 포함)
3. 저장소 **Settings → Secrets and variables → Actions → New repository secret** 에 아래 6개 등록

| 이름 | 값 |
|---|---|
| `NAVER_AD_API_KEY` | 검색광고 액세스라이선스 |
| `NAVER_AD_SECRET` | 검색광고 비밀키 |
| `NAVER_AD_CUSTOMER_ID` | 검색광고 CUSTOMER_ID |
| `NAVER_CLIENT_ID` | API HUB Client ID |
| `NAVER_CLIENT_SECRET` | API HUB Client Secret |
| `SLACK_WEBHOOK_URL` | 슬랙 Webhook 주소 |

### 3. 대시보드 켜기 (GitHub Pages)

1. 저장소 **Settings → Pages** → Source: **Deploy from a branch** → Branch: `main` / 폴더: `/docs` → Save
2. 1~2분 뒤 `https://<아이디>.github.io/competitor-radar/` 주소가 생깁니다
3. (선택) 슬랙 알림에 대시보드 링크를 넣으려면 **Settings → Secrets and variables → Actions → Variables** 탭에서 `DASHBOARD_URL` 에 위 주소 등록

> ⚠️ **공개 범위 주의**: 무료 계정에서 Pages를 쓰려면 저장소가 **Public**이어야 하고, 그러면 주소를 아는 누구나 대시보드를 볼 수 있습니다.
> 경쟁사 데이터를 비공개로 두려면 GitHub Pro(월 $4)로 Private 저장소 + Pages를 쓰거나, 대시보드 없이 슬랙 알림만 쓰세요.

### 4. 첫 실행

1. 저장소 **Actions** 탭 → (처음이면 워크플로 활성화 버튼 클릭) → **주간 급등 경쟁사 수집 → Run workflow**
2. 몇 분 뒤 슬랙에 알림이 오고 대시보드가 실제 데이터로 바뀝니다
3. 이후로는 **매주 월요일 오전 8시**에 자동 실행

> 첫 주는 비교할 지난주 데이터가 없어서 ⭐신규 진입 표시가 없습니다. 두 번째 주부터 지난주 대비 변화가 나옵니다.
> 저장소에 들어있는 `docs/data`는 샘플 데이터예요. 첫 실행 때 실제 데이터로 덮어씌워집니다
> (샘플을 먼저 지우고 싶으면 `docs/data` 폴더를 삭제한 뒤 실행).

---

## 키워드 관리

`config/categories.yaml` 에서:
- **seeds** — 카테고리 대표 키워드. 여기서 연관 키워드를 뽑아 새 브랜드를 자동 발굴 (띄어쓰기 없이)
- **track** — 꼭 지켜볼 경쟁 브랜드 키워드를 직접 추가
- **exclude** — 쿠팡, 올리브영 같은 유통채널 등 빼고 싶은 키워드

## 내 컴퓨터에서 테스트

```bash
pip install -r requirements.txt
python weekly.py --demo                      # 키 없이 샘플 데이터 생성 + 슬랙 미리보기 출력
cd docs && python -m http.server 8000        # http://localhost:8000 에서 대시보드 확인

# 실제 키로 실행하려면 .env.example 을 참고해 환경변수 설정 후
python weekly.py --no-slack
```

## 파일 구성

```
weekly.py                    매주 실행되는 메인 스크립트
config/categories.yaml       카테고리 · 씨앗 키워드 · 추적 키워드
config/settings.yaml         등급 기준 · 추정매출 단가 · 알림 개수
radar/naver.py               네이버 API (검색광고 / API HUB 검색어 트렌드)
radar/analyze.py             등급 · 패턴 · 신생도 · 추정매출 계산
radar/store.py               주차별 스냅샷 저장 + 지난주 대비 변화
radar/slack.py               슬랙 알림 포맷
radar/demo.py                샘플 데이터 생성기
docs/index.html              웹 대시보드
docs/data/                   수집 결과 (JSON)
.github/workflows/weekly.yml 매주 월요일 자동 실행
```
