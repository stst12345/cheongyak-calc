#!/usr/bin/env python3
"""app.js 계산 엔진 검증 (quickjs). 실행: python3 tests/test_calc.py"""
import json
import pathlib
import re
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "index.html").read_text(encoding="utf-8")

ctx = quickjs.Context()
ctx.eval("""
var Intl = { NumberFormat: function(){ this.format = function(n){ return String(n).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ','); }; } };
var window = {};
var document = { readyState: 'loading', addEventListener: function(){} };
""")
ctx.eval(APP)
D = ctx.get("window.__DIAG")

fails = []


def check(name, got, want, tol=0):
    ok = abs(got - want) <= tol if isinstance(want, (int, float)) else got == want
    print(("  PASS " if ok else "  FAIL ") + f"{name}: {got}" + ("" if ok else f" (기대 {want})"))
    if not ok:
        fails.append(name)


def call(fn, *args):
    ctx.set("__args", json.dumps(list(args)))
    return ctx.eval(f"JSON.stringify(window.__DIAG.{fn}.apply(null, JSON.parse(__args)))")


def j(fn, *args):
    return json.loads(call(fn, *args))


print("\n[1] 청약가점 — 규칙 별표 1 기준 예시")
r = j("calcScore", {
    "birth": "1980-01-01", "marriage": "", "disposal": "",
    "base": "2020-01-01", "dependents": 2, "account": "2019-01-01", "spouseAccount": "",
})
check("무주택 10년 점수", r["homelessScore"], 22)
check("부양가족 2명 점수", r["dependentScore"], 15)
check("통장 1년 점수", r["accountTotal"], 3)
check("합계 40점", r["total"], 40)

r = j("calcScore", {
    "birth": "2000-01-01", "marriage": "", "disposal": "",
    "base": "2026-12-14", "dependents": 0, "account": "2024-01-01", "spouseAccount": "",
})
check("만 30세 미만 미혼 → 무주택 0점", r["homelessScore"], 0)
check("만 30세 미만 부양 0명 → 5점", r["dependentScore"], 5)

r = j("calcScore", {
    "birth": "1990-01-01", "marriage": "2017-06-01", "disposal": "",
    "base": "2026-12-14", "dependents": 0, "account": "2016-01-01", "spouseAccount": "",
})
check("30세 전 혼인 → 혼인신고일부터 9년", r["homelessYears"], 9)
check("9년 점수 20", r["homelessScore"], 20)

r = j("calcScore", {
    "birth": "1990-01-01", "marriage": "", "disposal": "2023-05-20",
    "base": "2026-12-14", "dependents": 0, "account": "2016-01-01", "spouseAccount": "",
})
check("주택 처분 후 기산 3년", r["homelessYears"], 3)
check("3년 점수 8", r["homelessScore"], 8)

r = j("calcScore", {
    "birth": "1975-05-05", "marriage": "", "disposal": "",
    "base": "2026-12-14", "dependents": 7, "account": "2005-01-01", "spouseAccount": "2015-01-01",
})
check("부양가족 7명 → 35점 상한", r["dependentScore"], 35)
check("통장 17점 상한(본인+배우자)", r["accountTotal"], 17)
check("총점 84점 만점", r["total"], 84)
check("배우자 보너스 최대 3점", r["spouseBonus"], 3)

r = j("calcScore", {
    "birth": "1980-01-01", "marriage": "", "disposal": "",
    "base": "2026-12-14", "dependents": 2, "account": "2010-01-01", "spouseAccount": "",
    "ownsHouse": True,
})
check("주택 보유 → 무주택기간 0점", r["homelessScore"], 0)
check("주택 보유 → 부양가족 점수는 유지", r["dependentScore"], 15)

print("\n[2] 청약 예치금 — 별표 2")
check("서울 85.0㎡ → 300만원", j("calcDeposit", "seoul_busan", 85)["amount"], 300)
check("서울 85.01㎡ → 600만원", j("calcDeposit", "seoul_busan", 85.01)["amount"], 600)
check("기타 시·군 84.9㎡ → 200만원", j("calcDeposit", "city", 84.9)["amount"], 200)
check("기타 광역시 102㎡ → 400만원", j("calcDeposit", "metro", 102)["amount"], 400)
check("기타 시·군 135㎡ → 400만원", j("calcDeposit", "city", 135)["amount"], 400)
check("기타 시·군 150㎡ → 500만원", j("calcDeposit", "city", 150)["amount"], 500)
check("서울 135.1㎡ → 1,500만원", j("calcDeposit", "seoul_busan", 135.1)["amount"], 1500)

print("\n[3] 취득세 — 지방세법·농특세법")
T = lambda **kw: j("calcTax", {
    "price": kw.get("price"), "homes": kw.get("homes", 1), "region": kw.get("region", "capital"),
    "over85": kw.get("over85", False), "firstHome": kw.get("firstHome", False),
    "temporaryTwo": kw.get("temporaryTwo", False),
})
r = T(price=300_000_000)
check("3억 1주택 85㎡이하 합계", r["total"], 3_300_000)
check("3억 1주택 취득세", r["base"], 3_000_000)
check("3억 1주택 지방교육세", r["edu"], 300_000)
r = T(price=800_000_000, over85=True)
check("8억 85㎡초과 합계", r["total"], 22_133_040)
check("8억 세율 2.3333%", round(r["ratePct"], 4), 2.3333)
check("8억 농특세 0.2%", r["agri"], 1_600_000)
r = T(price=700_000_000, over85=True)
check("7억 85㎡초과 합계", r["total"], 14_233_590)
r = T(price=900_000_000)
check("9억 1주택 85㎡이하 합계", r["total"], 29_700_000)
r = T(price=1_000_000_000)
check("10억 1주택 합계(3.3%)", r["total"], 33_000_000)
r = T(price=300_000_000, homes=2, region="regulated")
check("3억 2주택 조정 8.4%", r["total"], 25_200_000)
r = T(price=300_000_000, homes=2, region="capital")
check("3억 2주택 비조정 1.1%", r["total"], 3_300_000)
r = T(price=300_000_000, homes=3, region="capital")
check("3억 3주택 비조정 8.4%", r["total"], 25_200_000)
r = T(price=300_000_000, homes=3, region="regulated")
check("3억 3주택 조정 12.4%", r["total"], 37_200_000)
r = T(price=300_000_000, homes=2, region="regulated", temporaryTwo=True)
check("일시적 2주택 → 일반세율", r["total"], 3_300_000)
r = T(price=300_000_000, firstHome=True)
check("생애최초 3억 85㎡이하 (200만 감면)", r["total"], 1_300_000)
check("생애최초 감면액", r["relief"], 2_000_000)
r = T(price=1_300_000_000, firstHome=True)
check("12억 초과 생애최초 → 감면 없음", r["relief"], 0)

print("\n[4] 주담대 한도 — LTV·금액한도·스트레스 DSR")
L = lambda **kw: j("calcLoan", {
    "price": kw["price"], "region": kw.get("region", "regulated"), "homes": kw.get("homes", 1),
    "firstHome": kw.get("firstHome", False), "temporaryTwo": kw.get("temporaryTwo", False),
    "income": kw.get("income", 70_000_000), "existing": kw.get("existing", 0),
    "ratePct": kw.get("ratePct", 4.9), "term": kw.get("term", 30),
})
r = L(price=800_000_000, region="regulated")
check("서울 8억 무주택 연 7천 → LTV 40%가 한도", r["binding"], "ltv")
check("서울 8억 무주택 한도 3.2억", r["limit"], 320_000_000)
check("DSR 한도 약 3.21억", round(r["byDsr"] / 100_000_000, 3), 3.21, tol=0.03)
check("월 상환액 약 170만", round(r["monthly"] / 10_000, 1), 169.9, tol=1.5)
r = L(price=1_600_000_000, region="regulated", income=300_000_000)
check("16억 → 금액한도 4억", r["limit"], 400_000_000)
check("16억 한도 결정 요인", r["binding"], "cap")
r = L(price=400_000_000, region="local", firstHome=True, income=50_000_000)
check("지방 4억 생애최초 LTV 80%", r["ltvPct"], 80)
check("지방 생애최초 DSR이 한도", r["binding"], "dsr")
r = L(price=800_000_000, region="capital", homes=2, income=100_000_000)
check("수도권 2주택(처분 없이) 대출 불가", r["limit"], 0)
r = L(price=800_000_000, region="local", homes=2, income=100_000_000)
check("지방 2주택 LTV 60%", r["ltvPct"], 60)
r = L(price=800_000_000, region="capital", term=40)
check("수도권 40년 → 30년으로 제한", r["term"], 30)

print("\n[5] 월 원리금 계산")
check("3.2억·4.88%·30년", round(ctx.eval("window.__DIAG.pmt(320000000, 4.88, 360)")), 1_694_477, tol=3000)
check("원금 0", ctx.eval("window.__DIAG.pmt(0, 4.9, 360)"), 0)
check("금리 0%", ctx.eval("window.__DIAG.pmt(120000000, 0, 120)"), 1_000_000)

print("\n[6] HTML ↔ app.js 연결 점검")
used = sorted(set(re.findall(r"""\$\(['"]([a-z0-9\-]+)['"]\)""", APP)))
missing = [i for i in used if f'id="{i}"' not in HTML]
check("app.js가 참조하는 모든 id가 HTML에 존재", missing, [])
ids = re.findall(r'id="([^"]+)"', HTML)
dupes = sorted({i for i in ids if ids.count(i) > 1 and i != ""})
check("중복 id 없음", dupes, [])

print("\n" + ("모든 테스트 통과 ✅" if not fails else f"실패 {len(fails)}건: {fails}"))
sys.exit(1 if fails else 0)
