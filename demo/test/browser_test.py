"""Headless Chromium checks of ur3-demo.html: no script errors, vector checks, simulation, loopback,
screenshots at desktop and phone widths. Run: python3 test/browser_test.py"""
import json
import os
import sys
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "file://" + os.path.join(HERE, "ur3-demo.html")
SHOTS = os.path.join(HERE, "test", "shots")
os.makedirs(SHOTS, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch()
    errors = []
    pg = b.new_page(viewport={"width": 1280, "height": 860})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(URL)
    pg.wait_for_timeout(1500)
    pg.screenshot(path=os.path.join(SHOTS, "send-desktop.png"))
    print("send facts:", pg.inner_text("#s-facts").replace("\n", " | "))
    print("send bar:", pg.inner_text("#s-bar").replace("\n", " "))
    pg.click("#s-go")
    pg.wait_for_timeout(2200)
    print("running bar:", pg.inner_text("#s-bar").replace("\n", " "))
    pg.click("#s-go")

    pg.click("#t-test")
    pg.click("#x-go")
    pg.wait_for_function("document.getElementById('x-out').textContent.includes('passed')", timeout=60000)
    print("vectors:\n" + pg.inner_text("#x-out"))

    pg.click("#m-go")
    pg.wait_for_function("document.getElementById('m-status').textContent.includes('trials,')", timeout=300000)
    print("simulation:", pg.inner_text("#m-bars").replace("\n", " "), "|", pg.inner_text("#m-ref"))

    pg.click("#k-go")
    pg.wait_for_function("document.getElementById('k-status').textContent.includes('Reader:')", timeout=300000)
    print("loopback:", pg.inner_text("#k-status"))
    pg.screenshot(path=os.path.join(SHOTS, "test-desktop.png"), full_page=True)

    ph = b.new_page(viewport={"width": 400, "height": 860}, device_scale_factor=2)
    ph.on("pageerror", lambda e: errors.append(str(e)))
    ph.goto(URL)
    ph.wait_for_timeout(1200)
    ph.screenshot(path=os.path.join(SHOTS, "send-phone.png"), full_page=True)
    ph.click("#t-receive")
    ph.wait_for_timeout(500)
    ph.screenshot(path=os.path.join(SHOTS, "receive-phone.png"), full_page=True)
    sw = ph.evaluate("document.documentElement.scrollWidth")
    print("phone scrollWidth:", sw)
    b.close()
    print("errors:", errors or "none")
    sys.exit(1 if errors else 0)
