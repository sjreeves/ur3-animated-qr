"""Receiver test with a fake camera: Chromium plays a .y4m of an animated UR stream as the camera.
Usage: python3 test/camera_test.py <video.y4m>"""
import os, sys
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                                "--use-file-for-fake-video-capture=" + sys.argv[1]])
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file://" + os.path.join(HERE, "ur3-demo.html") + "#receive")
    pg.select_option("#r-res", "640x480")
    pg.click("#r-go")
    pg.wait_for_function("document.getElementById('r-result').textContent.includes('Message received') || document.getElementById('r-result').textContent.includes('Failed')", timeout=120000)
    print(pg.inner_text("#r-result"))
    print(pg.inner_text("#r-facts").replace("\n", " | "))
    print(pg.inner_text("#r-runs").split("\n")[1])
    print("run:", pg.evaluate("JSON.parse(localStorage.getItem('ur3demo.runs'))[0]"))
    print("failure note:", pg.text_content("#r-fail-note"))
    pg.eval_on_selector("#r-fail-box", "e => e.open = true")
    pg.locator("#r-fail").screenshot(path=os.path.join(HERE, "test", "shots", "fail-" + os.path.basename(sys.argv[1]) + ".png"))
    pg.screenshot(path=os.path.join(HERE, "test", "shots", "receive-" + os.path.basename(sys.argv[1]) + ".png"))
    b.close()
    print("errors:", errs or "none")
