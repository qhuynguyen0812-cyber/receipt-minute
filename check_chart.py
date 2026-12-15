"""Optional browser check: python check_chart.py (Playwright with Chromium)."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main

from playwright.sync_api import sync_playwright

import rollup


class ChartTest(TestCase):
    def test_offline_chart(self):
        page_path = rollup.ROOT / "demo" / "rollup.html"
        with TemporaryDirectory() as tmp, sync_playwright() as engine:
            browser = engine.chromium.launch()
            page = browser.new_page(viewport={"width": 360, "height": 800})
            page.set_default_timeout(5000)
            page.goto(page_path.as_uri())
            for key, step, amounts in [
                (357, 1, ["$0.00", "$0.00", "0¢"]),
                (357, 3, ["$0.00", "$0.01", "+1¢"]),
                (357, 16, ["$0.00", "$0.04", "+4¢"]),
                (911, 206, ["$16.22", "$16.46", "+24¢"]),
                (716, 168, ["$11.11", "$10.98", "−13¢"]),
            ]:
                with self.subTest(owner=key, credit=step):
                    page.select_option("#owner", str(key))
                    page.locator("#slider").fill(str(step))
                    figure = page.evaluate("currentFigure()")
                    self.assertEqual([figure[k] for k in ("left", "right", "delta")], amounts)
                    self.assertEqual(len(figure["values"]), step)
                    self.assertIn("CoinGecko", figure["caption"])
                    self.assertTrue(figure["caption"].endswith(f"rollup.html#{key}-{step}"))
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    with page.expect_download() as pending:
                        page.click("#download-chart")
                    image = pending.value
                    self.assertEqual(image.suggested_filename, f"receipt-minute-{key}-{step}.png")
                    target = Path(tmp) / image.suggested_filename
                    image.save_as(target)
                    header = target.read_bytes()[:24]
                    self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                    self.assertEqual(int.from_bytes(header[16:20], "big"), 1440)
                    self.assertEqual(int.from_bytes(header[20:24], "big"), 900)
            browser.close()


if __name__ == "__main__":
    main()
