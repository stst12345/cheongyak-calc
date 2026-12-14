# 내집마련 진단기 — 청약가점·예치금·취득세·대출 한도 계산기

2026년 12월 법령 기준으로 만든 **정적(제로 백엔드) 웹 계산기**입니다.
청약 가점(84점), 지역·면적별 청약 예치금, 취득세(지방교육세·농특세), LTV·DSR 주택담보대출 한도를 한 페이지에서 계산합니다.
모든 계산은 브라우저에서만 처리되고 입력값은 서버로 전송되지 않습니다.

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `index.html` | 페이지 본문 + SEO 메타 + JSON-LD(WebApplication·FAQPage) |
| `style.css` | 전체 디자인(반응형, 다크 아님, 인쇄 스타일 포함) |
| `app.js` | 계산 엔진(순수 함수) + UI 바인딩. `window.__DIAG`로 테스트 노출 |
| `data/rates.json` | 금융권 주담대 금리 시세 데이터(기준일·출처·은행 5곳·정책모기지 2종). 매일 이 파일만 갱신하면 화면에 반영 |
| `og-image.png` | 1200×630 OpenGraph 이미지 (`tools/make_og.py`로 재생성) |
| `robots.txt`, `sitemap.xml` | 검색엔진 수집용 |
| `ads.txt` | AdSense 승인 계정 확인용 |
| `_headers` | Cloudflare Pages 보안·캐시 헤더 |
| `tests/test_calc.py` | 계산 로직 검증 56건 (quickjs) |
| `tests/test_rates.py` | 금리 데이터(`data/rates.json`) 구조 + app.js 폴백 일치 검증 |
| `tests/test_update_rates.py` | 금리 자동 갱신 스크립트(파싱·필터·안전장치) 검증 (네트워크 없이) |
| `scripts/update_rates.py` | 금감원 오픈API → `data/rates.json`·`app.js` 자동 갱신 (GitHub Actions 가 매일 실행) |
| `tests/test_ui.py` | 실제 브라우저 조작 검증 35건 + 스크린샷 (Playwright) |
| `tools/make_og.py` | OG 이미지 생성 스크립트 |

## 로컬에서 보기

```bash
cd work/cheongyak-calc
python3 -m http.server 8080
# 브라우저에서 http://localhost:8080
```

`index.html`을 파일로 직접 열어도 동작하지만, 복사 버튼·체크리스트 저장은 http로 열 때 가장 안정적입니다.

## 테스트

```bash
python3 tests/test_calc.py     # 계산 엔진 (별표 1·2, 지방세법, DSR 공식 예시 대조)
python3 tests/test_rates.py    # 금리 데이터 구조 + app.js 폴백 일치
python3 tests/test_ui.py       # 브라우저에서 입력→결과 반영, 저장, 반응형 확인
```

`test_ui.py`는 Playwright와 Chromium이 필요합니다.

## 금리 시세 갱신 (매일 자동)

`.github/workflows/update-rates.yml` 이 매일 08:30 KST(23:30 UTC)에 금융감독원 금융상품한눈에
오픈API(`finlife.fss.or.kr` 주택담보대출상품, 권역 020000 은행)를 호출해 `data/rates.json` 과
`app.js`(`RATES_FALLBACK`·`RATES_VERSION`)를 갱신하고, 바뀐 게 있으면 스스로 커밋·푸시합니다.
푸시하면 Cloudflare Pages 가 자동 배포하므로 사람이 할 일은 없습니다.

- 필요한 저장소 시크릿: **`FINLIFE_API_KEY`** (Settings → Secrets and variables → Actions)
- 수동 실행: Actions 탭 → `주담대 금리 자동 갱신` → Run workflow
- 시크릿이 없으면 워크플로는 실패하지 않고 "건너뜀" 표시로 끝납니다.
- 스크립트는 은행별로 **아파트 담보·분할상환** 상품만 골라 고정(F)/변동(C) 금리 최저~최고를 쓰고,
  직전 값과 2.0%p 넘게 벌어지거나 5곳 중 하나라도 값을 못 찾으면 아무것도 쓰지 않고 멈춥니다(안전장치).

수동으로 고칠 때(API 장애 등):

1. `data/rates.json` 의 `banks[].fixedRange`·`variableRange`, `updatedAt`, `sourceSummary`를 실제 공시값으로 바꿉니다. **없는 숫자를 만들지 않습니다.**
2. `app.js`의 `RATES_FALLBACK`은 `python3 scripts/update_rates.py`가 `data/rates.json`과 함께 다시 씁니다. 손으로 고쳤다면 `python3 tests/test_rates.py`로 둘이 맞는지 확인하세요(어긋나면 실패).
3. `git add -A && git commit -m "rates: 2026-12-15 공시 반영" && git push` → Cloudflare Pages 자동 배포.

정책모기지(`policyRates`)·시장 전체 범위(`marketRange`)·안내문은 이 API에 없어 자동 갱신 대상이 아닙니다.
분기 1회 `bank.hf.go.kr`(보금자리론), `nhuf.molit.go.kr`(디딤돌)에서 확인해 직접 갱신하세요.

`app.js`·`style.css`를 고쳤다면 `index.html`의 `?v=YYYYMMDD`도 같은 날짜로 올려야 방문자 브라우저가 예전 파일을 쓰지 않습니다(`_headers`가 정적 파일을 1시간 캐시).

## 변경 이력

- 2026-12-14: `04 금리 시세 & 대출 바로가기` 섹션 추가(`data/rates.json` 기반). 은행 5곳 공시 금리 표 + 정책모기지 2종 카드, ‘이 금리로 계산기 적용’ 버튼으로 대출 계산기 금리 슬라이더 연동. FAQ 1건, 광고 슬롯 3곳 유지.

## 배포 현황 (2026-12-14 기준, 운영 중)

| 항목 | 값 |
| --- | --- |
| 라이브 주소 | `https://cheongyak.1yeol.com/` |
| Cloudflare Pages 프로젝트 | `cheongyak-calc` (`https://cheongyak-calc.pages.dev`) |
| GitHub 저장소 | `https://github.com/stst12345/cheongyak-calc` (public, `main`) |
| 배포 방식 | **Git 연결 · 자동 배포** — `main`에 푸시하면 Cloudflare Pages가 그대로 서빙(빌드 명령 없음, 출력 디렉터리 `/`) |
| DNS | hosting.kr `1yeol.com` 존에 CNAME `cheongyak` → `cheongyak-calc.pages.dev` (TTL 180) |
| AdSense | 게시자 `ca-pub-3132562341790872`, 광고 단위 `청약 진단기 반응형 1yeol.com`, **슬롯 `6385309786`** (상단·중단·하단 3곳) |
| 개인정보처리방침 | `/privacy` (`privacy.html`) |

### 배포 절차

```bash
cd work/cheongyak-calc
git add -A && git commit -m "..." && git push   # → Cloudflare Pages 자동 배포
```

긴급하게 Git 없이 올려야 할 때만(권장하지 않음) 대시보드에서 zip 직접 업로드가 가능합니다.
`tests/`·`tools/`는 저장소에 포함되어 있고 `robots.txt`에서 수집을 막아 둡니다.

### 도메인을 바꿀 때 손대는 곳

- `index.html`: `<link rel="canonical">`, `og:url`, `og:image`, `twitter:image`, JSON-LD `@id`·`url` (총 7곳)
- `privacy.html`: `canonical`, `og:url`
- `sitemap.xml`의 `<loc>` 2곳, `robots.txt`의 `Sitemap:`

### 남은 선택 사항

- **운영자 연락처(이메일)**: 현재 개인정보처리방침 문의처는 공개 블로그(`1yeol.com`) 링크로만 안내. 전용 이메일을 공개하려면 정해진 주소로 `privacy.html` 10항을 교체.
- **사업자·통신판매 정보**: 광고 수익화를 본격화하면 푸터에 상호·대표·연락처를 넣는 편이 신뢰도에 유리.
- **DNS 이전**: `1yeol.com`은 hosting.kr 무료 DNS를 쓰는데 **2027-01-04에 레코드 기능이 종료**됩니다. 그전에 Cloudflare DNS 등으로 이전 필요.

## AdSense 활성화

- 게시자 ID: `ca-pub-3132562341790872` (`ads.txt`에도 반영됨)
- 광고 위치 3곳: 히어로 아래, 취득세 섹션 아래, FAQ 아래. `index.html`에서 `<!-- ... -->` 주석을 풀고 `data-ad-slot` 값만 발급받은 숫자로 바꾸면 됩니다.
- `<head>`에 AdSense 스크립트를 추가하고, 각 `<ins>` 뒤에 `(adsbygoogle = window.adsbygoogle || []).push({});`를 넣으세요.
- 광고 슬롯은 최소 높이(`min-height:92px`)를 잡아 두어 레이아웃 밀림(CLS)을 줄였습니다. 광고를 켠 뒤 실제 높이가 크게 다르면 `style.css`의 `.ad-slot` 값을 조정하세요.
- 승인 전에는 점선 자리표시자만 보입니다(빈 화면·오류 없음).

## 계산 기준과 출처

| 항목 | 근거 | 화면 기준일 |
| --- | --- | --- |
| 청약 가점 84점 | 「주택공급에 관한 규칙」 별표 1 (개정 2026.11.24, 국토교통부령 제1635호) | 2026.11.24 |
| 청약 예치금 | 같은 규칙 별표 2 (개정 2023.5.10) | 2026.12 |
| 취득세·지방교육세 | 「지방세법」 제11조 제1항 제8호, 제13조의2, 제151조 | 2026.10.1 시행분 |
| 농어촌특별세 | 「농어촌특별세법」 제4조·제5조 | 2026.12 |
| 생애최초 감면 | 「지방세특례제한법」 제36조의3 (2028.12.31까지) | 2026.12 |
| LTV·금액 한도·스트레스 DSR | 금융위원회 가계부채 대책(2025.6.27·2025.10.15), 스트레스 DSR 3단계(공고 제2026-362호) | 2026.12.31까지 적용분 |

핵심 수치:

- 무주택기간 1년 미만 2점 → 15년 이상 32점 (1년마다 +2)
- 부양가족 0명 5점 → 6명 이상 35점 (1명마다 +5)
- 통장 가입기간 6개월 미만 1점 → 15년 이상 17점, 배우자 통장 50% 최대 3점 합산(총 17점 상한)
- 예치금(만원): 85㎡ 이하 300/250/200, 102㎡ 이하 600/400/300, 135㎡ 이하 1,000/700/400, 모든 면적 1,500/1,000/500 (서울·부산 / 기타 광역시 / 기타 시·군)
- 취득세율: 6억 이하 1%, 6~9억 `(가액억원 × 2/3 − 3)%`, 9억 초과 3%, 중과 8%·12%
- 지방교육세: 일반 세율의 10%, 중과 0.4% / 농특세(85㎡ 초과): 0.2%·0.6%·1.0%
- LTV: 규제지역 무주택 40%, 수도권 비규제 70%, 생애최초 70%(지방 80%), 미처분 1주택·다주택 추가구입 0%(지방 60%)
- 금액 한도: 수도권·규제지역 15억 이하 6억 / 15~25억 4억 / 25억 초과 2억
- 스트레스 금리: 수도권·규제지역 +3.0%p, 지방 +0.75%p(2026.12.31까지 50% 완화)

## 갱신 체크리스트 (분기 1회 권장)

1. 국토교통부 조정대상지역 지정·해제 고시 (세금·LTV·대출 한도에 모두 영향)
2. 「주택공급에 관한 규칙」 별표 1·2 개정 (별표 1은 최근 자주 바뀜)
3. 은행연합회 스트레스 금리 (매년 6월·12월 발표)
4. 금융위 가계부채 대책 (LTV·한도·만기)
5. 지방세법·농특세법 세율과 생애최초 감면 만료(2028.12.31)

## 알려진 한계 (페이지에도 고지)

- DTI, 금리유형별 스트레스 반영률(변동형 100% 가정), 신용대출 총잔액 1억 초과 조건은 단순화했습니다.
- 취득세는 개인·유상취득만 다룹니다. 법인, 증여·상속, 시가표준액 1억 이하 중과 제외, 지방세 감면은 반영하지 않습니다.
- 국민주택(공공주택)·특별공급의 자격과 예치금은 다루지 않습니다.
- 중개보수, 이사비, 등기비용, 보유세·양도세는 포함하지 않습니다.
- 당첨 가능성 판단은 하지 않습니다(커트라인은 단지·공고마다 다름).

## 다음 확장 아이디어

- **공고 자동 채우기**: 한국부동산원 청약홈 분양정보 API(data.go.kr 15098547, 활용신청 9,500+)로 공고일·단지를 불러와 가점 기준일을 자동 입력.
- **시세 비교**: 국토교통부 아파트 매매 실거래가 API(15126469, 활용신청 2.7만+)로 매수가 적정성 코멘트.
- **LH·SH 공고**: `k-skill`의 `lh-notice-search`, `sh-notice-search` 흐름을 Cloudflare Pages Functions 프록시로 연결.
- **지면 확장**: 취득세만 떼어낸 `/취득세-계산기`, 지방 케이스 `/지방-청약` 같은 하위 URL로 롱테일 키워드 확보.
- **개인화 저장**: 현재는 체크리스트만 localStorage. 입력값 저장·공유 링크(쿼리스트링)도 서버 없이 가능.
