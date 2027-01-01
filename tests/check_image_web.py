"""Optional offline ImageLock browser smoke test. Requires Playwright, Chromium and Pillow."""
from io import BytesIO
from pathlib import Path
import os

from PIL import Image
from playwright.sync_api import sync_playwright


def png(color, size=(10, 8)):
    stream = BytesIO()
    Image.new("RGBA", size, color).save(stream, "PNG")
    return {"name": "local.png", "mimeType": "image/png", "buffer": stream.getvalue()}


def run():
    target = Path(__file__).resolve().parents[1] / "docs" / "imagelock.html"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"))
        page = browser.new_page(offline=True, viewport={"width": 1280, "height": 900})
        page.set_default_timeout(4000)
        events = []
        page.on("pageerror", lambda exc: events.append(str(exc)))
        page.on("request", lambda r: events.append(r.url) if r.url.startswith("http") else None)
        page.goto(target.as_uri())
        assert page.locator("#leaks").inner_text() == "0", events
        page.click("#ru")
        assert "Скачать" in page.locator("#download").text_content()
        for width in (320, 390, 861, 1280):
            page.set_viewport_size({"width": width, "height": 820})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        page.click("#en")
        up = page.set_input_files
        button = page.locator("#download")
        up("#edited", png("red"))
        assert button.is_disabled()
        up("#original", png("blue", (12, 8)))
        page.wait_for_function("document.querySelector('#alert').textContent.includes('Dimensions')")
        assert button.is_disabled()
        up("#original", png("blue"))
        page.wait_for_function("!document.querySelector('#download').disabled")
        for field, value in zip("xywh", (1, 2, 4, 3)):
            page.fill("#" + field, str(value))
        assert [page.inner_text("#" + s) for s in ("inside", "outside", "leaks")] == ["12", "68", "0"]
        page.click('[data-view="edited"]')
        with page.expect_download() as downloaded:
            button.click()
        result = Image.open(downloaded.value.path()).convert("RGBA")
        assert result.size == (10, 8)
        for y in range(8):
            for x in range(10):
                inside = 1 <= x < 5 and 2 <= y < 5
                assert result.getpixel((x, y)) == ((255, 0, 0, 255) if inside else (0, 0, 255, 255))
        page.fill("#w", "10")
        assert button.is_disabled()
        box = page.locator("#canvas").bounding_box()
        def point(x, y):
            return box["x"] + (x + .5) * box["width"] / 10, box["y"] + (y + .5) * box["height"] / 8

        page.mouse.move(*point(7, 6))
        page.mouse.down()
        page.mouse.move(*point(2, 3))
        page.mouse.up()
        assert [page.input_value("#" + key) for key in "xywh"] == ["2", "3", "6", "4"]
        assert page.inner_text("#inside") == "24"
        up("#edited", png((0, 0, 0, 0)))
        page.wait_for_function("!document.querySelector('#download').disabled")
        assert page.evaluate("Array.from(document.querySelector('canvas').getContext('2d').getImageData(3,3,1,1).data)") == [0]*4
        up("#edited", {**png("red"), "buffer": b"not a PNG"})
        page.wait_for_function("document.querySelector('#alert').textContent.includes('valid')")
        assert button.is_disabled()
        up("#edited", png("red", (8193, 1)))
        page.wait_for_function("document.querySelector('#alert').textContent.includes('exceeds')")
        assert button.is_disabled()
        page.click("#demo")
        assert button.is_enabled()
        assert not events, events
        browser.close()
        print("ImageLock offline browser checks passed")


if __name__ == "__main__":
    run()
