#!/usr/bin/env python3
"""scripts/update_rates.py 검증 (네트워크·인증키 없이).

실행: python3 tests/test_update_rates.py

API 응답 형태는 금융감독원 금융상품한눈에 주택담보대출상품 API 문서(2026-12 확인)를 따르고,
값은 2026-12-14 현재 data/rates.json 과 같은 공시값을 쓴다. 담보유형(아파트외)·상환방식(일시상환)이
다른 옵션과 다른 은행(저축은행)을 섞어 두어 필터가 실제로 동작하는지 확인한다.
"""
import datetime
import importlib.util
import json
import pathlib
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("update_rates", ROOT / "scripts" / "update_rates.py")
UR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UR)

fails = []


def check(name, got, want):
    ok = got == want
    print(("  PASS " if ok else "  FAIL ") + f"{name}: {got}" + ("" if ok else f" (기대 {want})"))
    if not ok:
        fails.append(name)


def product(no, code, company, name, fixed, variable):
    """상품 하나 + 옵션 8종(아파트/아파트외 × 분할/일시 × 고정/변동)."""
    base = {
        "dcls_month": "202611",
        "fin_co_no": no,
        "fin_prdt_cd": code,
        "kor_co_nm": company,
        "fin_prdt_nm": name,
        "join_way": "인터넷,스마트폰",
        "loan_lmt": "LTV 70%",
        "dcls_strt_day": "20261101",
        "dcls_end_day": None,
    }
    options = []
    for mrtg, mrtg_nm in (("A", "아파트"), ("E", "아파트외")):
        for rpay, rpay_nm in (("D", "분할상환방식"), ("S", "만기일시상환방식")):
            for rtype, rtype_nm, (low, high) in (
                ("F", "고정금리", fixed),
                ("C", "변동금리", variable),
            ):
                if mrtg == "E":  # 담보유형이 다르면 값도 다르게 → 필터 확인용
                    low, high = round(low + 0.4, 2), round(high + 0.7, 2)
                if rpay == "S":  # 일시상환은 조금 더 높게 → 필터 확인용
                    low, high = round(low + 0.2, 2), round(high + 0.3, 2)
                options.append({
                    "dcls_month": "202611",
                    "fin_co_no": no,
                    "fin_prdt_cd": code,
                    "mrtg_type": mrtg,
                    "mrtg_type_nm": mrtg_nm,
                    "rpay_type": rpay,
                    "rpay_type_nm": rpay_nm,
                    "lend_rate_type": rtype,
                    "lend_rate_type_nm": rtype_nm,
                    "lend_rate_min": low,
                    "lend_rate_max": high,
                    "lend_rate_avg": round((low + high) / 2, 2),
                })
    return base, options


def sample_result():
    rows = [
        product("0010927", "KB01", "국민은행", "KB스타 아파트담보대출", (4.79, 5.29), (5.24, 6.14)),
        product("0010927", "KB02", "국민은행", "KB주택담보대출변동(일반자금)", (5.01, 5.51), (5.24, 6.14)),
        product("0011625", "SH01", "신한은행", "신한주택대출(아파트)", (4.48, 5.88), (4.45, 5.85)),
        product("0015130", "HA01", "하나은행", "하나원큐아파트론2", (4.80, 6.00), (4.77, 5.97)),
        product("0010001", "WR01", "우리은행", "우리아파트론", (4.96, 6.16), (4.32, 5.52)),
        product("0013175", "NH01", "농협은행주식회사", "NH주택담보대출", (4.56, 6.36), (4.48, 6.48)),
        product("0013175", "NH02", "농협은행주식회사", "NH모바일주택담보대출", (4.60, 6.30), (4.50, 6.40)),
        product("0030300", "SB01", "SBI저축은행", "SBI주택대출", (3.00, 3.50), (3.00, 3.50)),
    ]
    base, options = [], []
    for row, opts in rows:
        base.append(row)
        options.extend(opts)
    return {
        "prdt_div": "M",
        "total_count": str(len(base)),
        "max_page_no": "1",
        "now_page_no": "1",
        "err_cd": "000",
        "err_msg": "정상",
        "baseList": base,
        "optionList": options,
    }


def main():
    current = json.loads((ROOT / "data" / "rates.json").read_text(encoding="utf-8"))
    today = datetime.date(2026, 12, 14)
    data, changed, warnings = UR.build_rates(current, [sample_result()], today)

    print("\n[1] 아파트·분할상환 옵션에서만 범위를 뽑는가")
    banks = {b["id"]: b for b in data["banks"]}
    check("KB 고정 범위", banks["kb"]["fixedRange"], [4.79, 5.29])
    check("KB 변동 범위", banks["kb"]["variableRange"], [5.24, 6.14])
    check("KB 고정 상품(최저금리 상품)", banks["kb"]["fixedProduct"], "KB스타 아파트담보대출 고정금리")
    check("신한 고정 범위", banks["shinhan"]["fixedRange"], [4.48, 5.88])
    check("우리 변동 범위", banks["woori"]["variableRange"], [4.32, 5.52])
    check("NH 범위(저축은행 제외)", banks["nh"]["variableRange"], [4.48, 6.48])
    check("은행 5곳 유지", [b["id"] for b in data["banks"]], [b["id"] for b in current["banks"]])

    print("\n[2] 메타데이터")
    check("기준일", data["updatedAt"], "2026-12-14")
    check("공시월", data.get("dclsMonth"), "2026-11")
    check("출처 표기", data["attribution"], UR.ATTRIBUTION)
    check("출처 문구에 finlife", "finlife" in data["sourceSummary"], True)
    check("범위 안내문", data["notes"][0], UR.RANGE_NOTE)
    check("대체 상품 경고 없음", warnings, [])
    check("정책모기지 유지", [p["id"] for p in data["policyRates"]],
          [p["id"] for p in current["policyRates"]])
    check("은행 URL 유지", [b["url"] for b in data["banks"]], [b["url"] for b in current["banks"]])
    check("급변 감지 없음", changed, [])

    print("\n[3] app.js 블록")
    patched = UR.patch_app_js(data)
    check("RATES_VERSION", "const RATES_VERSION = '20261214';" in patched, True)
    ctx = quickjs.Context()
    ctx.eval("var Intl = { NumberFormat: function(){ this.format = function(n){ return String(n); }; } };"
             "var window = {}; var document = { readyState: 'loading', addEventListener: function(){} };")
    ctx.eval(patched)
    fallback = json.loads(ctx.eval("JSON.stringify(window.__DIAG.RATES_FALLBACK)"))
    check("폴백 기준일", fallback["updatedAt"], data["updatedAt"])
    check("폴백 은행 금리", [b["fixedRange"] + b["variableRange"] for b in fallback["banks"]],
          [b["fixedRange"] + b["variableRange"] for b in data["banks"]])

    print("\n[4] index.html 기본 텍스트")
    html = UR.patch_html(data)
    check("기본 기준일", '<b id="rates-updated">2026-12-14</b>' in html, True)
    check("기본 출처", f'id="rates-source">{data["sourceSummary"]}</p>' in html, True)

    print("\n[5] 안전장치")
    odd = sample_result()
    for option in odd["optionList"]:
        if (option["fin_co_no"] == "0010927" and option["mrtg_type_nm"] == "아파트"
                and option["rpay_type_nm"] == "분할상환방식"
                and option["lend_rate_type_nm"] == "고정금리"):
            option["lend_rate_min"], option["lend_rate_max"] = 1.5, 2.0
    _, changed2, _warn2 = UR.build_rates(current, [odd], today)
    check("급변 감지", any("KB국민" in line for line in changed2), True)

    print("\n[6] API 오류 처리")
    try:
        UR._check_err({"err_cd": "010", "err_msg": "미등록 인증키"})
        check("미등록 인증키 예외", "no raise", "raise")
    except UR.UpdateError as exc:
        check("미등록 인증키 예외", "FINLIFE_API_KEY" in str(exc), True)

    print("\n[7] 상품명에 줄바꿈이 섞여 와도 app.js가 깨지지 않는가")
    check("공시 이름 한 줄 정리", UR._one_line("KB주택담보대출변동\n(일반자금)"),
          "KB주택담보대출변동 (일반자금)")
    multiline = sample_result()
    for item in multiline["baseList"]:
        if item["fin_co_no"] == "0010927" and "변동" in item["fin_prdt_nm"]:
            item["fin_prdt_nm"] = "KB주택담보대출변동\n(일반자금)"  # 실제 공시 원문 형태
    data7, _changed7, _warn7 = UR.build_rates(current, [multiline], today)
    check("결과 값에 줄바꿈이 남지 않음",
          any("\n" in str(b.get("variableProduct", "")) for b in data7["banks"]), False)

    rough = json.loads(json.dumps(data7))  # 혹시 다른 경로로 줄바꿈이 들어와도
    rough["banks"][0]["variableProduct"] = "줄바꿈\n상품명"
    patched7 = UR.patch_app_js(rough)
    ctx7 = quickjs.Context()
    ctx7.eval("var Intl = { NumberFormat: function(){ this.format = function(n){ return String(n); }; } };"
              "var window = {}; var document = { readyState: 'loading', addEventListener: function(){} };")
    try:
        ctx7.eval(patched7)
        check("줄바꿈 상품명으로 만든 app.js 실행", "ok", "ok")
        fallback7 = json.loads(ctx7.eval("JSON.stringify(window.__DIAG.RATES_FALLBACK)"))
        check("줄바꿈 문자열 이스케이프", fallback7["banks"][0]["variableProduct"], "줄바꿈\n상품명")
    except quickjs.JSException as exc:  # noqa: BLE001 - 실패 내용을 그대로 보여 준다
        check("줄바꿈 상품명으로 만든 app.js 실행", f"JSException: {exc}", "ok")

    print("\n" + ("금리 자동 갱신 테스트 통과 ✅" if not fails else f"실패 {len(fails)}건: {fails}"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
