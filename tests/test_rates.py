#!/usr/bin/env python3
"""data/rates.json 검증 + app.js 기본값(폴백)과의 일치 확인. 실행: python3 tests/test_rates.py"""
import json
import pathlib
import re
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
RATES = json.loads((ROOT / "data" / "rates.json").read_text(encoding="utf-8"))
APP = (ROOT / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "index.html").read_text(encoding="utf-8")

fails = []


def check(name, got, want):
    ok = got == want
    print(("  PASS " if ok else "  FAIL ") + f"{name}: {got}" + ("" if ok else f" (기대 {want})"))
    if not ok:
        fails.append(name)


def is_range(v):
    return isinstance(v, list) and len(v) == 2 and 0 < v[0] < v[1] < 20


print("\n[1] data/rates.json 구조")
# 기준일은 매일 자동 갱신되므로 날짜를 고정하지 않고 형식만 본다.
check("updatedAt 형식(YYYY-MM-DD)", bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", RATES.get("updatedAt") or "")), True)
version = re.search(r"const RATES_VERSION = '(\d{8})';", APP)
check("RATES_VERSION = 기준일", version.group(1) if version else None,
      (RATES.get("updatedAt") or "").replace("-", ""))
check("출처 표기(금융감독원)", "금융감독원" in RATES.get("sourceSummary", "") and "finlife" in RATES.get("sourceSummary", ""), True)
check("은행 5곳", len(RATES.get("banks", [])), 5)
check("은행 이름", [b["name"] for b in RATES["banks"]],
      ["KB국민은행", "신한은행", "하나은행", "우리은행", "NH농협은행"])
check("모든 은행 고정금리 범위", all(is_range(b["fixedRange"]) for b in RATES["banks"]), True)
check("모든 은행 변동금리 범위", all(is_range(b["variableRange"]) for b in RATES["banks"]), True)
check("모든 은행 공식 URL https", all(b["url"].startswith("https://") for b in RATES["banks"]), True)
check("정책모기지 2종", [p["id"] for p in RATES["policyRates"]], ["didimdol", "bogeumjari"])
check("정책모기지 금리 범위", all(is_range(p["rateRange"]) for p in RATES["policyRates"]), True)
check("정책모기지 적용금리가 범위 안", all(
    p["rateRange"][0] <= p["applyRate"] <= p["rateRange"][1] for p in RATES["policyRates"]), True)
check("시장 전체 범위", is_range(RATES["marketRange"]["fixedRange"]) and is_range(RATES["marketRange"]["variableRange"]), True)
check("출처 문구에 finlife", "finlife" in RATES["sourceSummary"], True)
check("주의 문구 3개 이상", len(RATES.get("notes", [])) >= 3, True)

print("\n[2] app.js 폴백 ↔ rates.json 일치")
ctx = quickjs.Context()
ctx.eval("""
var Intl = { NumberFormat: function(){ this.format = function(n){ return String(n); }; } };
var window = {};
var document = { readyState: 'loading', addEventListener: function(){} };
""")
ctx.eval(APP)
fallback = json.loads(ctx.eval("JSON.stringify(window.__DIAG.RATES_FALLBACK)"))
check("폴백 updatedAt", fallback["updatedAt"], RATES["updatedAt"])
check("폴백 은행 수", len(fallback["banks"]), len(RATES["banks"]))
check("폴백 은행별 금리 동일", [b["fixedRange"] + b["variableRange"] for b in fallback["banks"]],
      [b["fixedRange"] + b["variableRange"] for b in RATES["banks"]])
check("폴백 정책모기지 동일", [(p["rateRange"], p["applyRate"], p["url"]) for p in fallback["policyRates"]],
      [(p["rateRange"], p["applyRate"], p["url"]) for p in RATES["policyRates"]])
check("폴백 시장 범위 동일", fallback["marketRange"]["fixedRange"] + fallback["marketRange"]["variableRange"],
      RATES["marketRange"]["fixedRange"] + RATES["marketRange"]["variableRange"])
check("중간값 계산(4.79~5.29)", ctx.eval("window.__DIAG.rateMid([4.79,5.29])"), 5.04)
check("범위 표기(4.8~6)", ctx.eval("window.__DIAG.fmtRange([4.8,6])"), "4.80~6.00%")

print("\n[3] 화면 연결")
check("금리 섹션 존재", 'id="rates"' in HTML, True)
check("네비게이션 링크", 'href="#rates"' in HTML, True)
check("표 본문 컨테이너", 'id="rate-bank-body"' in HTML, True)
check("정책 카드 컨테이너", 'id="policy-grid"' in HTML, True)
check("적용 안내 문구 자리", 'id="rate-apply-note"' in HTML, True)
nums = re.findall(r'<span class="sec-num">(\d+)</span>', HTML)
check("섹션 번호 중복 없음", len(nums) == len(set(nums)), True)
check("광고 슬롯 3곳 유지", HTML.count('data-ad-slot="6385309786"'), 3)

print("\n" + ("금리 데이터 테스트 통과 ✅" if not fails else f"실패 {len(fails)}건: {fails}"))
sys.exit(1 if fails else 0)
