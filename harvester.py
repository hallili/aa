#!/usr/bin/env python3
"""
Cookie Harvester v3 - Hızlı Kuyruk Üretici
Her ~3sn'de taze cookie üretip kuyruğa yazar.
Scraper kuyruktan alır ve siler → her zaman taze cookie.
"""

import json
import time
import os
import sys
import random
import fcntl
from datetime import datetime

from pyvirtualdisplay import Display
from playwright.sync_api import sync_playwright

VERSION = "v3.0"

COOKIE_QUEUE_FILE = "/tmp/hb_cookie_queue.json"
BASE_COOKIES_FILE = "/tmp/hb_base_cookies.json"
QUEUE_MAX = 30

PROXY = {
    "server": "http://188.191.107.185:8080",
    "username": "0unu9mmQvQC7",
    "password": "5w9jSkxNCok6",
}

STEALTH_JS = """
() => {
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    window.chrome = { runtime: {}, loadTimes: function(){}, csi: function(){} };
    Object.defineProperty(navigator, 'plugins', {
        get: () => {
            const plugins = [
                { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer', description: 'Portable Document Format' },
                { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai', description: '' },
                { name: 'Native Client', filename: 'internal-nacl-plugin', description: '' },
            ];
            plugins.length = 3;
            return plugins;
        }
    });
    Object.defineProperty(navigator, 'languages', { get: () => ['tr-TR', 'tr', 'en-US', 'en'] });
    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications' ?
        Promise.resolve({ state: Notification.permission }) :
        originalQuery(parameters)
    );
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        if (parameter === 37445) return 'Intel Inc.';
        if (parameter === 37446) return 'Intel Iris OpenGL Engine';
        return getParameter.call(this, parameter);
    };
    Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
    Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });
    Object.defineProperty(navigator, 'platform', { get: () => 'Win32' });
    Object.defineProperty(navigator, 'connection', {
        get: () => ({ effectiveType: '4g', rtt: 50, downlink: 10, saveData: false })
    });
    const originalAttachShadow = Element.prototype.attachShadow;
    Element.prototype.attachShadow = function() {
        return originalAttachShadow.apply(this, [{mode: 'open'}]);
    };
}
"""

HARVEST_URLS = [
    "https://www.hepsiburada.com/",
    "https://www.hepsiburada.com/ara?q=lego",
    "https://www.hepsiburada.com/ara?q=oyuncak",
    "https://www.hepsiburada.com/ara?q=telefon",
    "https://www.hepsiburada.com/ara?q=laptop",
    "https://www.hepsiburada.com/ara?q=tablet",
    "https://www.hepsiburada.com/ara?q=kulaklik",
    "https://www.hepsiburada.com/ara?q=ayakkabi",
    "https://www.hepsiburada.com/ara?q=kitap",
    "https://www.hepsiburada.com/ara?q=parfum",
    "https://www.hepsiburada.com/ara?q=monitor",
    "https://www.hepsiburada.com/ara?q=saat",
    "https://www.hepsiburada.com/cep-telefonu-c-371965",
    "https://www.hepsiburada.com/televizyon-c-371969",
    "https://www.hepsiburada.com/bluetooth-kulaklik-c-3000503",
    "https://www.hepsiburada.com/cocuk-oyuncaklari-c-371847",
]

AKAMAI_KEYS = {"_abck", "bm_sz", "ak_bmsc"}


def human_like_behavior(page):
    try:
        page.mouse.move(random.randint(100, 800), random.randint(100, 500))
        time.sleep(random.uniform(0.15, 0.4))
        page.mouse.wheel(0, random.randint(100, 300))
        time.sleep(random.uniform(0.2, 0.5))
        page.mouse.wheel(0, -random.randint(50, 150))
        time.sleep(random.uniform(0.15, 0.3))
    except:
        pass


def harvest_akamai(page, url) -> dict:
    """Sadece Akamai cookie'lerini taze topla."""
    page.context.clear_cookies()
    time.sleep(0.3)

    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    title = page.title()

    if "güvenlik" in title.lower() or "security" in title.lower():
        print("  🔒 Challenge...")
        human_like_behavior(page)
        start = time.time()
        while time.time() - start < 60:
            title = page.title()
            if "güvenlik" not in title.lower() and "security" not in title.lower():
                print(f"  ✅ Challenge çözüldü ({time.time() - start:.1f}sn)")
                break
            if int(time.time() - start) % 3 == 0:
                human_like_behavior(page)
            time.sleep(1)
        else:
            raise Exception("Challenge 60sn'de çözülemedi")
    else:
        time.sleep(1)

    human_like_behavior(page)
    cookies = page.context.cookies()

    akamai = {}
    for c in cookies:
        if c["name"] in AKAMAI_KEYS:
            akamai[c["name"]] = c["value"]

    if "_abck" not in akamai:
        raise Exception("_abck cookie alınamadı")

    return akamai


def load_base_cookies():
    """Base cookie setlerini oku."""
    if os.path.exists(BASE_COOKIES_FILE):
        with open(BASE_COOKIES_FILE, "r") as f:
            data = json.load(f)
        return data.get("bases", [])
    raise Exception("Base cookie yok! Önce import_cookies.py çalıştırın.")


def push_to_queue(cookie_entry):
    """Kuyruğa cookie ekle (file lock ile thread-safe)."""
    lock_file = COOKIE_QUEUE_FILE + ".lock"

    with open(lock_file, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            if os.path.exists(COOKIE_QUEUE_FILE):
                with open(COOKIE_QUEUE_FILE, "r") as f:
                    queue = json.load(f)
            else:
                queue = []

            queue.append(cookie_entry)

            # Max aşıldıysa en eskileri sil
            if len(queue) > QUEUE_MAX:
                queue = queue[-QUEUE_MAX:]

            tmp = COOKIE_QUEUE_FILE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(queue, f)
            os.rename(tmp, COOKIE_QUEUE_FILE)

            return len(queue)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def new_context(browser):
    ctx = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        locale="tr-TR",
        viewport={"width": 1920, "height": 1080},
        color_scheme="light",
        timezone_id="Europe/Istanbul",
        geolocation={"latitude": 41.0082, "longitude": 28.9784},
        permissions=["geolocation"],
    )
    ctx.add_init_script(STEALTH_JS)
    return ctx


def main():
    print(f"=== Cookie Harvester {VERSION} (Kuyruk Üretici) ===")
    print(f"📤 Kuyruk: {COOKIE_QUEUE_FILE} (max {QUEUE_MAX})")

    try:
        bases = load_base_cookies()
        print(f"📂 {len(bases)} base cookie seti")
        for i, b in enumerate(bases):
            has_jwt = "jwt" in b
            has_ui = "userInfo" in b
            print(f"  Base {i+1}: {len(b)} cookie (jwt:{'✅' if has_jwt else '❌'} userInfo:{'✅' if has_ui else '❌'})")
    except Exception as e:
        print(f"❌ {e}")
        sys.exit(1)

    display = Display(visible=0, size=(1920, 1080))
    display.start()
    print("🖥️ Sanal ekran hazır")

    with sync_playwright() as p:
        launch_args = {
            "headless": False,
            "args": [
                "--disable-gpu", "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                "--window-size=1920,1080", "--start-maximized",
            ],
        }
        if PROXY:
            launch_args["proxy"] = PROXY
            print(f"🔧 Proxy: {PROXY['server']}")

        browser = p.chromium.launch(**launch_args)
        context = new_context(browser)
        page = context.new_page()
        print("🌐 Chrome hazır\n")

        url_idx = 0
        fails = 0
        total_produced = 0

        while True:
            url = HARVEST_URLS[url_idx % len(HARVEST_URLS)]
            ts = datetime.now().strftime('%H:%M:%S')

            try:
                akamai = harvest_akamai(page, url)
                abck_short = akamai.get("_abck", "")[:30]

                # Rastgele bir base seç ve merge et
                base = random.choice(bases)
                merged = dict(base)
                merged.update(akamai)

                entry = {
                    "cookies": merged,
                    "ts": datetime.now().isoformat(),
                    "src": url.split("?")[0].split("/")[-1] or "home",
                }

                q_len = push_to_queue(entry)
                total_produced += 1
                print(f"[{ts}] ✅ Kuyruk: {q_len}/{QUEUE_MAX} | _abck: {abck_short}... | toplam: {total_produced}")
                fails = 0

            except Exception as e:
                fails += 1
                print(f"[{ts}] ❌ {e}")
                if fails >= 5:
                    print("  ⚠️ Context yenileniyor...")
                    try:
                        page.close()
                        context.close()
                        context = new_context(browser)
                        page = context.new_page()
                    except:
                        pass
                    fails = 0

            url_idx += 1
            time.sleep(random.uniform(1, 2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 Kapatılıyor...")
        sys.exit(0)
