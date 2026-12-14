#!/usr/bin/env python3
"""금융감독원 금융상품한눈에 오픈API → data/rates.json 갱신.

사용:
    FINLIFE_API_KEY=... python3 scripts/update_rates.py            # 실제 갱신
    FINLIFE_API_KEY=... python3 scripts/update_rates.py --dry-run  # 파일 안 쓰고 결과만 출력
    python3 scripts/update_rates.py --fixture 응답.json            # 저장해 둔 API 응답으로 연습

소스는 금융감독원 금융상품통합비교공시 「금융상품한눈에」 주택담보대출상품 API
(mortgageLoanProductsSearch, 권역 020000=은행) 하나뿐입니다.
- 은행별 범위 = 그 은행이 공시한 **아파트 담보 · 분할상환** 상품 전체의 최저~최고 금리
- 고정금리(lend_rate_type F) → fixedRange, 변동금리(C) → variableRange
- 표에 적히는 상품명은 그 범위의 최저 금리를 낸 실제 공시 상품 이름 (지어내지 않음)
정책모기지(policyRates)·시장 전체 범위(marketRange)·안내문(notes)은 이 API에 없으므로
기존 값을 그대로 둡니다(자동 갱신 대상 아님).

API 키는 환경변수 FINLIFE_API_KEY 로만 받고, 어떤 경로로도 출력하지 않습니다.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
RATES_PATH = ROOT / "data" / "rates.json"
APP_PATH = ROOT / "app.js"
HTML_PATH = ROOT / "index.html"

API_URL = "https://finlife.fss.or.kr/finlifeapi/mortgageLoanProductsSearch.json"
API_URL_HTTP = "http://finlife.fss.or.kr/finlifeapi/mortgageLoanProductsSearch.json"  # 문서에 적힌 주소, https 가 막힐 때 대체
USER_AGENT = "Mozilla/5.0 (compatible; cheongyak-calc-rates/1.0)"
TOP_FIN_GRP_NO = "020000"  # 은행
KST = datetime.timezone(datetime.timedelta(hours=9))

# rates.json 의 은행 id → 공시 금융회사명에서 찾을 조각
BANK_MATCH = {
    "kb": "국민",
    "shinhan": "신한",
    "hana": "하나",
    "woori": "우리",
    "nh": "농협",
}

# 표에 올릴 대표 상품(지금 rates.json 에 적힌 상품). 공시에서 사라지면 최저금리가 가장 낮은 상품으로 대체한다.
PREFERRED_PRODUCT = {
    "kb": "KB스타 아파트담보대출",
    "shinhan": "신한주택대출(아파트)",
    "hana": "하나원큐아파트론2",
    "woori": "우리아파트론",
    "nh": "NH주택담보대출",
}

ATTRIBUTION = "금융상품통합비교공시시스템(금융감독원) 금융회사 상품정보"
RANGE_NOTE = "표의 금리는 은행이 공시한 아파트 담보·분할상환 상품의 최저~최고 금리입니다."

# API 응답 형식이 바뀌어 엉뚱한 값이 실리지 않도록 하는 안전장치
MAX_DELTA = 2.0      # 직전 값과 2.0%p 넘게 벌어지면 중단 (--force 로 무시)
RATE_FLOOR, RATE_CEIL = 0.5, 15.0


class UpdateError(Exception):
    pass


# ---------------------------------------------------------------- API 호출
def _fetch_page(key, page, retries=3):
    query = urllib.parse.urlencode(
        {"auth": key, "topFinGrpNo": TOP_FIN_GRP_NO, "pageNo": str(page)}
    )
    last = None
    for attempt in range(1, retries + 1):
        for base in (API_URL, API_URL_HTTP):
            request = urllib.request.Request(
                f"{base}?{query}", headers={"User-Agent": USER_AGENT}
            )
            try:
                with urllib.request.urlopen(request, timeout=25) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if "result" in payload:
                    return payload["result"]
                last = "응답 형식 다름"
            except Exception as exc:  # noqa: BLE001 - 메시지에 인증키가 섞이지 않게 형태만 남긴다
                last = type(exc).__name__
        if attempt < retries:
            time.sleep(2 * attempt)
    raise UpdateError(f"API 요청이 {retries}번 모두 실패했습니다 ({last})")


def fetch_all(key):
    """모든 페이지의 result 를 모아 돌려준다."""
    pages = []
    first = _fetch_page(key, 1)
    pages.append(first)
    _check_err(first)
    try:
        max_page = int(first.get("max_page_no") or 1)
    except (TypeError, ValueError):
        max_page = 1
    for page in range(2, max_page + 1):
        result = _fetch_page(key, page)
        _check_err(result)
        pages.append(result)
    return pages


def _check_err(result):
    code = str(result.get("err_cd", ""))
    if code == "000":
        return
    message = str(result.get("err_msg", ""))[:60]
    hint = {
        "010": "등록되지 않은 인증키입니다. GitHub Secret FINLIFE_API_KEY 값을 확인하세요.",
        "011": "중지된 인증키입니다.",
        "012": "삭제된 인증키입니다.",
        "013": "샘플 인증키는 실제 데이터를 주지 않습니다.",
        "020": "일일 조회 한도(1만건)를 넘었습니다.",
        "021": "허용된 IP가 아닙니다(단체 인증키).",
    }.get(code, "")
    raise UpdateError(f"API 오류 {code} {message}".strip() + (f" — {hint}" if hint else ""))


# ------------------------------------------------------- 응답 → 은행별 범위
def _one_line(text):
    """공시 원문의 줄바꿈·연속 공백을 한 칸으로 눌러 한 줄로 만든다.

    실제 공시에는 'KB주택담보대출변동\\n(일반자금)' 처럼 상품명이 여러 줄로
    들어오는 경우가 있다. 그대로 JS 문자열에 넣으면 문자열이 끊겨 앱 전체가
    실행되지 않으므로, 표시용 이름은 한 줄로 정리해 둔다.
    """
    return re.sub(r"\s+", " ", str(text)).strip()


def index_products(pages):
    """(회사코드, 상품코드) → {상품명, 회사명} 표와 옵션 목록을 펼친다.

    optionList 에는 상품명·회사명이 없어서 baseList 로 이어 붙인다.
    """
    products = {}
    options = []
    for result in pages:
        for item in result.get("baseList") or []:
            products[(item.get("fin_co_no"), item.get("fin_prdt_cd"))] = {
                "name": _one_line(item.get("fin_prdt_nm") or ""),
                "company": _one_line(item.get("kor_co_nm") or ""),
            }
        for option in result.get("optionList") or []:
            options.append(option)
    return products, options


def aggregate(bank_id, bank_name, products, options):
    """한 은행의 아파트·분할상환 옵션에서 (고정/변동) 범위와 대표 상품명을 만든다."""
    needle = BANK_MATCH.get(bank_id)
    if not needle:
        raise UpdateError(f"{bank_name}: 은행 매칭 규칙이 없습니다(id={bank_id})")

    picked = {"고정금리": [], "변동금리": []}
    for option in options:
        info = products.get((option.get("fin_co_no"), option.get("fin_prdt_cd")))
        if not info or not info["name"]:
            continue
        if option.get("mrtg_type_nm") != "아파트":
            continue
        if option.get("rpay_type_nm") != "분할상환방식":
            continue
        rate_type = option.get("lend_rate_type_nm")
        if rate_type not in picked:
            continue
        try:
            low = float(option.get("lend_rate_min"))
            high = float(option.get("lend_rate_max"))
        except (TypeError, ValueError):
            continue
        if not (RATE_FLOOR < low <= high < RATE_CEIL):
            continue
        picked[rate_type].append((low, high, info["name"], info["company"]))

    preferred = PREFERRED_PRODUCT.get(bank_id, "")
    result = {}
    for rate_type, rows in picked.items():
        mine = [row for row in rows if needle in row[3]]
        if not mine:
            continue
        hits = [row for row in mine if preferred and preferred in row[2]]
        chosen = sorted(hits or mine, key=lambda row: (row[0], row[2]))[0]
        result[rate_type] = {
            "range": [round(chosen[0], 2), round(chosen[1], 2)],
            "product": f"{chosen[2]} {rate_type}",
            "count": len(mine),
            "preferred": bool(hits),
        }
    return result


def disclosure_month(pages):
    months = set()
    for result in pages:
        for item in result.get("baseList") or []:
            month = str(item.get("dcls_month") or "")
            if re.fullmatch(r"\d{6}", month):
                months.add(month)
    return max(months) if months else ""


# --------------------------------------------------------------- 파일 쓰기
def build_rates(current, pages, today):
    products, options = index_products(pages)
    banks = []
    changed = []
    warnings = []
    for bank in current.get("banks", []):
        bank_id = bank.get("id")
        stats = aggregate(bank_id, bank.get("name", bank_id), products, options)
        fixed = stats.get("고정금리")
        variable = stats.get("변동금리")
        if not fixed or not variable:
            raise UpdateError(
                f"{bank.get('name', bank_id)}: 아파트·분할상환 공시값을 찾지 못했습니다 "
                f"(고정 {bool(fixed)}, 변동 {bool(variable)})"
            )
        for rate_type, stat in (("고정금리", fixed), ("변동금리", variable)):
            if not stat.get("preferred"):
                warnings.append(
                    f"{bank.get('name', bank_id)} {rate_type}: 대표 상품"
                    f"('{PREFERRED_PRODUCT.get(bank_id, '')}')을 공시에서 찾지 못해"
                    f" '{stat['product']}'로 대체했습니다."
                )
        new = dict(bank)
        new["fixedRange"] = fixed["range"]
        new["fixedProduct"] = fixed["product"]
        new["variableRange"] = variable["range"]
        new["variableProduct"] = variable["product"]
        for key in ("fixedRange", "variableRange"):
            old, fresh = bank.get(key) or [], new[key]
            if len(old) == 2 and max(abs(fresh[0] - old[0]), abs(fresh[1] - old[1])) > MAX_DELTA:
                changed.append(f"{bank.get('short') or bank_id} {key} {old} → {fresh}")
        banks.append(new)

    if len(banks) != len(current.get("banks", [])):
        raise UpdateError("은행 수가 줄어 갱신을 중단했습니다")

    month = disclosure_month(pages)
    month_label = f"{month[:4]}년 {int(month[4:])}월" if re.fullmatch(r"\d{6}", month) else "최신"

    data = dict(current)
    data["updatedAt"] = today.isoformat()
    if month:
        data["dclsMonth"] = f"{month[:4]}-{month[4:]}"
    data["attribution"] = ATTRIBUTION
    data["sourceSummary"] = (
        f"{ATTRIBUTION} · finlife.fss.or.kr {month_label} 공시 · "
        f"아파트 담보·분할상환 최저~최고 금리 · {today.isoformat()} 확인"
    )
    data["banks"] = banks
    notes = [n for n in (data.get("notes") or []) if not n.startswith("은행별 범위는")]
    if RANGE_NOTE not in notes:
        notes.insert(0, RANGE_NOTE)
    data["notes"] = notes
    return data, changed, warnings


def _short_list(value):
    return isinstance(value, list) and 0 < len(value) <= 4 and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) for x in value
    )


def _simple(value):
    return isinstance(value, (str, int, float, bool)) or _short_list(value)


def js_literal(value, indent=2):
    """JS 객체 리터럴로 렌더링 (짧은 객체·숫자 배열은 한 줄로)."""
    pad = " " * indent
    if isinstance(value, dict):
        if all(_simple(v) for v in value.values()):
            inner = ", ".join(f"{k}: {js_literal(v)}" for k, v in value.items())
            return "{ " + inner + " }"
        lines = []
        for key, item in value.items():
            lines.append(f"{pad}  {key}: {js_literal(item, indent + 2)},")
        return "{\n" + "\n".join(lines) + f"\n{pad}}}"
    if isinstance(value, list):
        if not value:
            return "[]"
        if _short_list(value):
            return "[" + ", ".join(js_literal(x) for x in value) + "]"
        lines = [f"{pad}  {js_literal(x, indent + 2)}," for x in value]
        return "[\n" + "\n".join(lines) + f"\n{pad}]"
    if isinstance(value, str):
        # 줄바꿈·탭 같은 제어문자를 그대로 넣으면 JS 문자열이 끊긴다 → 이스케이프
        escaped = (
            value.replace("\\", "\\\\")
            .replace("'", "\\'")
            .replace("\r", "\\r")
            .replace("\n", "\\n")
            .replace("\t", "\\t")
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029")
        )
        return "'" + escaped + "'"
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    return json.dumps(value)


FALLBACK_KEYS = ("updatedAt", "sourceSummary", "marketRange", "banks", "policyRates", "notes")
FALLBACK_RE = re.compile(
    r"  const RATES_VERSION = '[^']*';\n\n"
    r"  // data/rates\.json 을 못 불러와도.*?const RATES_FALLBACK = \{.*?\n  \};\n",
    re.S,
)


def render_app_block(data):
    payload = {key: data[key] for key in FALLBACK_KEYS if key in data}
    version = str(data["updatedAt"]).replace("-", "")
    body = js_literal(payload, indent=2)
    return (
        f"  const RATES_VERSION = '{version}';\n\n"
        "  // data/rates.json 을 못 불러와도 화면이 비지 않도록 같은 값으로 대체합니다.\n"
        "  // 이 블록은 scripts/update_rates.py 가 data/rates.json 과 함께 다시 씁니다. 손으로 고치지 마세요.\n"
        f"  const RATES_FALLBACK = {body};\n"
    )


def dump_json(data):
    """사람이 읽기 좋게: 숫자 두 개짜리 배열([4.79, 5.29])은 한 줄로 유지."""
    text = json.dumps(data, ensure_ascii=False, indent=2)
    return re.sub(
        r"\[\n\s+(-?\d+(?:\.\d+)?),\n\s+(-?\d+(?:\.\d+)?)\n\s+\]",
        lambda m: f"[{m.group(1)}, {m.group(2)}]",
        text,
    ) + "\n"


def patch_html(data):
    """자바스크립트 없이 읽히는 기본 텍스트(기준일·출처)도 같은 값으로 맞춥니다."""
    source = HTML_PATH.read_text(encoding="utf-8")
    source = re.sub(
        r'(<b id="rates-updated">)[^<]*(</b>)',
        lambda m: f"{m.group(1)}{data['updatedAt']}{m.group(2)}",
        source,
        count=1,
    )
    source = re.sub(
        r'(<p class="rates-src" id="rates-source">)[^<]*(</p>)',
        lambda m: f"{m.group(1)}{data['sourceSummary']}{m.group(2)}",
        source,
        count=1,
    )
    return source


def patch_app_js(data):
    source = APP_PATH.read_text(encoding="utf-8")
    block = render_app_block(data)
    if not FALLBACK_RE.search(source):
        raise UpdateError("app.js 에서 RATES_FALLBACK 블록을 찾지 못했습니다")
    return FALLBACK_RE.sub(lambda _: block, source, count=1)


# --------------------------------------------------------------------- main
def load_fixture(path):
    payload = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "result" in payload:
        payload = payload["result"]
    if isinstance(payload, list):
        return payload
    return [payload]


def main(argv=None):
    parser = argparse.ArgumentParser(description="주담대 공시 금리로 data/rates.json 갱신")
    parser.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 결과만 출력")
    parser.add_argument("--fixture", help="저장해 둔 API 응답(JSON)으로 실행")
    parser.add_argument("--force", action="store_true", help="급변 안전장치를 무시")
    parser.add_argument("--date", help="기준일 강제 지정 (YYYY-MM-DD)")
    args = parser.parse_args(argv)

    if args.date:
        today = datetime.date.fromisoformat(args.date)
    else:
        today = datetime.datetime.now(KST).date()

    current = json.loads(RATES_PATH.read_text(encoding="utf-8"))

    if args.fixture:
        pages = load_fixture(args.fixture)
    else:
        key = os.environ.get("FINLIFE_API_KEY", "").strip()
        if not key:
            print("FINLIFE_API_KEY 가 없어 건너뜁니다.", file=sys.stderr)
            return 2
        pages = fetch_all(key)

    data, changed, warnings = build_rates(current, pages, today)
    for line in warnings:
        print("주의: " + line, file=sys.stderr)
    if not args.force and changed:
        print("금리가 직전 값과 크게 달라 갱신을 중단했습니다 (--force 로 강제 가능):", file=sys.stderr)
        for line in changed:
            print("  - " + line, file=sys.stderr)
        return 3

    print(f"기준일 {data['updatedAt']} · 공시 {data.get('dclsMonth', '-')} · {data['sourceSummary']}")
    for bank in data["banks"]:
        print(
            f"  {bank['name']:<8} 고정 {bank['fixedRange'][0]:.2f}~{bank['fixedRange'][1]:.2f}"
            f" | 변동 {bank['variableRange'][0]:.2f}~{bank['variableRange'][1]:.2f}"
        )

    if args.dry_run:
        print("\n--dry-run: 파일을 쓰지 않았습니다.")
        return 0

    RATES_PATH.write_text(dump_json(data), encoding="utf-8")
    APP_PATH.write_text(patch_app_js(data), encoding="utf-8")
    HTML_PATH.write_text(patch_html(data), encoding="utf-8")
    print(f"\n저장 완료: {RATES_PATH.relative_to(ROOT)}, {APP_PATH.name}, {HTML_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except UpdateError as exc:
        print(f"중단: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
