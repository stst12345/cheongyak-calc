#!/usr/bin/env python3
"""브라우저 기능 검증 + 최종 스크린샷.
실행: LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py
"""
import functools
import http.server
import pathlib
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT.parent.parent / "attachments" / "2026-12-14"
PORT = 0
fails = []


def check(name, got, want):
    ok = got == want
    print(("  PASS " if ok else "  FAIL ") + f"{name}: {got}" + ("" if ok else f" (기대 {want})"))
    if not ok:
        fails.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    httpd = serve()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(url)
        pg.wait_for_timeout(500)

        print("\n[UI] 초기 상태")
        check("가점 기본값", pg.inner_text("#score-total"), "55")
        check("예치금 기본값", pg.inner_text("#deposit-amount"), "300")
        check("취득세 기본값(8억 1주택)", pg.inner_text("#tax-total"), "20,533,040")
        check("대출 한도 기본값(규제 40%)", pg.inner_text("#loan-amount"), "32,000")

        print("\n[UI] 입력 → 즉시 반영")
        pg.fill("#dependents", "6")
        pg.wait_for_timeout(150)
        check("부양가족 6명 → 총점 70", pg.inner_text("#score-total"), "70")
        pg.fill("#dependents", "3")

        pg.click("#deposit input[value=metro]")
        pg.fill("#area", "101")
        pg.wait_for_timeout(150)
        check("기타 광역시 101㎡ → 400만원", pg.inner_text("#deposit-amount"), "400")
        check("잔액 850만원 → 충족", pg.inner_text("#balance-need"), "충족 (+450만원)")

        pg.fill("#price", "40000")
        pg.wait_for_timeout(150)
        check("4억 1주택 85㎡이하 취득세", pg.inner_text("#tax-total"), "4,400,000")
        pg.click("input[name=homes][value='2']")
        pg.wait_for_timeout(150)
        check("4억 2주택 규제지역 → 8% 중과", pg.inner_text("#tax-total"), "33,600,000")
        check("2주택일 때 일시적 2주택 옵션 노출", pg.is_visible("#temp-2"), True)
        pg.check("#temp-2")
        pg.wait_for_timeout(150)
        check("일시적 2주택 → 일반세율 복귀", pg.inner_text("#tax-total"), "4,400,000")
        pg.click("input[name=homes][value='1']")
        pg.uncheck("#first-home")

        print("\n[UI] 체크리스트 저장")
        pg.click("label.check-item:has(input[data-key=c3])")
        pg.reload()
        pg.wait_for_timeout(400)
        check("새로고침 후 체크 유지", pg.is_checked("#checklist-body input[data-key=c3]"), True)
        check("진행률 1/8", pg.inner_text("#check-count"), "1 / 8")

        print("\n[UI] 초기화")
        pg.click("#score-form button[type=reset]")
        pg.wait_for_timeout(200)
        check("가점 폼 초기화", pg.input_value("#dependents"), "3")

        print("\n[UI] 레이아웃")
        for w, label in [(1440, "데스크톱"), (768, "태블릿"), (390, "모바일")]:
            pg.set_viewport_size({"width": w, "height": 900})
            pg.wait_for_timeout(250)
            over = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            check(f"{label} 가로 넘침 없음", over <= 0, True)

        check("콘솔 오류 없음", errors, [])
        ctx.close()

        # 최종 스크린샷
        print("\n[SHOT]")
        ctx2 = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        pg2 = ctx2.new_page()
        pg2.goto(url)
        pg2.wait_for_timeout(700)
        pg2.screenshot(path=str(SHOTS / "20-cheongyak-calc-desktop.png"), full_page=True)
        print("  saved 20-cheongyak-calc-desktop.png")
        pg2.screenshot(path=str(SHOTS / "22-cheongyak-calc-hero.png"), clip={"x": 0, "y": 0, "width": 1440, "height": 980})
        print("  saved 22-cheongyak-calc-hero.png")
        ctx2.close()

        ctx3 = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                             is_mobile=True, has_touch=True)
        pg3 = ctx3.new_page()
        pg3.goto(url)
        pg3.wait_for_timeout(700)
        pg3.screenshot(path=str(SHOTS / "21-cheongyak-calc-mobile.png"), full_page=True)
        print("  saved 21-cheongyak-calc-mobile.png")
        pg3.screenshot(path=str(SHOTS / "23-cheongyak-calc-mobile-top.png"), clip={"x": 0, "y": 0, "width": 390, "height": 844})
        print("  saved 23-cheongyak-calc-mobile-top.png")
        ctx3.close()
        b.close()

    httpd.shutdown()
    print("\n" + ("UI 테스트 통과 ✅" if not fails else f"실패 {len(fails)}건: {fails}"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
