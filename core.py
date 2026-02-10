#!/usr/bin/env python3
"""
HB Scraper Core Engine v6.1
Tüm kategoriler tarafından kullanılan ortak motor.
Kullanım: from core import HBScraper
"""
VERSION = "v6.3"

import json
import os
import sqlite3
import time
import sys
import random
import fcntl
from datetime import datetime

from curl_cffi import requests as curl_requests
import requests


# ──────────────────────────────────────────────
#  BROWSER PROFİLLERİ (tüm kategoriler için ortak)
# ──────────────────────────────────────────────
BROWSER_PROFILES = [
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="131", "Not_A Brand";v="24", "Google Chrome";v="131"',
        "platform": '"Windows"',
        "impersonate": "chrome",
    },
    {
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="131", "Not_A Brand";v="24", "Google Chrome";v="131"',
        "platform": '"macOS"',
        "impersonate": "chrome",
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
        "platform": '"Windows"',
        "impersonate": "chrome120",
    },
    {
        "ua": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="131", "Not_A Brand";v="24", "Google Chrome";v="131"',
        "platform": '"Linux"',
        "impersonate": "chrome",
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="116", "Not)A;Brand";v="24", "Google Chrome";v="116"',
        "platform": '"Windows"',
        "impersonate": "chrome116",
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="110", "Not A(Brand";v="24", "Google Chrome";v="110"',
        "platform": '"Windows"',
        "impersonate": "chrome110",
    },
    {
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
        "sec_ch_ua": None,
        "platform": None,
        "impersonate": "safari17_0",
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0",
        "sec_ch_ua": '"Microsoft Edge";v="119", "Chromium";v="119", "Not?A_Brand";v="24"',
        "platform": '"Windows"',
        "impersonate": "edge101",
    },
    {
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
        "platform": '"macOS"',
        "impersonate": "chrome120",
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
        "sec_ch_ua": None,
        "platform": None,
        "impersonate": "chrome",
    },
]

ACCEPT_LANGS = [
    "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "tr-TR,tr;q=0.9",
    "tr-TR,tr;q=0.9,en;q=0.8",
    "tr,en-US;q=0.9,en;q=0.8",
]

COOKIE_QUEUE_FILE = "/tmp/hb_cookie_queue.json"
MAX_COOKIE_AGE_SECS = 120


# ──────────────────────────────────────────────
#  HBScraper CLASS
# ──────────────────────────────────────────────
class HBScraper:
    """Tek bir kategori için scraper instance'ı."""

    def __init__(self, config: dict):
        self.config = config
        self.cat = config["category_name"]

        # State
        self._request_count = 0
        self._warmup_count = 0
        self._current_profile = None
        self._proxy_index = 0
        self._proxy_cooldowns = {}
        self._current_cookie = None
        self._cookie_ts = None
        self._cookie_use_count = 0
        self.conn = None

    # ─── PROXY ───
    def get_proxy(self, exclude=None):
        """Soğumada olmayan proxy seç. Hepsi soğumadaysa en eski olanı ver."""
        proxies = self.config["proxies"]
        if not proxies:
            return None, "Direct"

        now = time.time()
        available = []
        for i, p in enumerate(proxies):
            parts = p.split(":")
            name = f"{parts[0]}:{parts[1]}"
            if exclude and name == exclude:
                continue
            cooldown_until = self._proxy_cooldowns.get(name, 0)
            if now >= cooldown_until:
                available.append((i, p, name))

        if not available:
            soonest = None
            for i, p in enumerate(proxies):
                parts = p.split(":")
                name = f"{parts[0]}:{parts[1]}"
                if exclude and name == exclude:
                    continue
                cooldown_until = self._proxy_cooldowns.get(name, 0)
                if soonest is None or cooldown_until < soonest[3]:
                    soonest = (i, p, name, cooldown_until)
            if soonest:
                wait = max(0, soonest[3] - now)
                if wait > 0:
                    print(f"[⏳] Tüm proxy'ler soğumada, {wait:.0f}sn bekleniyor...")
                    time.sleep(wait)
                p = soonest[1]
                name = soonest[2]
            else:
                idx = self._proxy_index % len(proxies)
                p = proxies[idx]
                parts = p.split(":")
                name = f"{parts[0]}:{parts[1]}"
        else:
            self._proxy_index += 1
            chosen = available[self._proxy_index % len(available)]
            _, p, name = chosen

        parts = p.split(":")
        host, port, user, pwd = parts[0], parts[1], parts[2], parts[3]
        proxy_url = f"http://{user}:{pwd}@{host}:{port}"
        return proxy_url, name

    def mark_proxy_hot(self, proxy_name):
        cooldown = self.config.get("proxy_cooldown", 60)
        self._proxy_cooldowns[proxy_name] = time.time() + cooldown
        print(f"[{self.cat}] 🔥 {proxy_name} → {cooldown}sn soğumaya alındı")

    # ─── DB ───
    def init_db(self):
        self.conn = sqlite3.connect(self.config["db_name"])
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            title TEXT,
            price REAL,
            old_price REAL,
            lowest_price REAL,
            seller TEXT,
            image_url TEXT,
            product_url TEXT,
            miss_count INTEGER DEFAULT 0,
            trust_count INTEGER DEFAULT 0,
            pending_price REAL DEFAULT 0,
            in_stock INTEGER DEFAULT 1
        )""")
        try:
            self.conn.execute("ALTER TABLE products ADD COLUMN pending_price REAL DEFAULT 0")
        except:
            pass
        self.conn.commit()
        print("✅ Veritabanı hazır")

    # ─── COOKIE ───
    def pop_cookie_from_queue(self):
        """Kuyruktan en yeni cookie'yi al, sadece bayat olanları sil."""
        lock_file = COOKIE_QUEUE_FILE + ".lock"
        with open(lock_file, "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                if not os.path.exists(COOKIE_QUEUE_FILE):
                    return None
                with open(COOKIE_QUEUE_FILE, "r") as f:
                    queue = json.load(f)
                if not queue:
                    return None

                # Bayat cookie'leri filtrele (MAX_COOKIE_AGE_SECS'den eski olanları at)
                now = datetime.now()
                fresh = []
                for entry in queue:
                    try:
                        created = datetime.fromisoformat(entry["ts"])
                        age_secs = (now - created).total_seconds()
                        if age_secs <= MAX_COOKIE_AGE_SECS:
                            fresh.append(entry)
                    except (KeyError, ValueError):
                        fresh.append(entry)

                if not fresh:
                    # Hepsi bayat — kuyruğu temizle
                    tmp = COOKIE_QUEUE_FILE + ".tmp"
                    with open(tmp, "w") as f:
                        json.dump([], f)
                    os.rename(tmp, COOKIE_QUEUE_FILE)
                    return None

                # En yeniyi al, gerisini kuyrukta bırak (tamamen boşaltma)
                entry = fresh[-1]
                remaining = fresh[:-1]

                discarded = len(queue) - len(fresh)
                if discarded > 0:
                    print(f"[{self.cat}] 🗑️ {discarded} bayat cookie temizlendi")

                tmp = COOKIE_QUEUE_FILE + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(remaining, f)
                os.rename(tmp, COOKIE_QUEUE_FILE)

                return entry
            except (json.JSONDecodeError, IOError) as e:
                print(f"[{self.cat}] ⚠️ Cookie kuyruk okuma hatası: {e}")
                return None
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)

    def read_cookie(self):
        """Cookie'yi birden fazla sayfada tekrar kullan, belirli aralıkla yenile."""
        self._request_count += 1
        rotate_every = self.config.get("cookie_rotate_pages", 4)

        # Mevcut cookie hala geçerli mi?
        if self._current_cookie and self._cookie_ts:
            age = (datetime.now() - self._cookie_ts).total_seconds()
            if age < 90 and self._cookie_use_count < rotate_every:
                self._cookie_use_count += 1
                return self._current_cookie

        # Yeni cookie al
        entry = self.pop_cookie_from_queue()

        if entry is None:
            # Kuyrukta yeni cookie yok → mevcut cookie'yi kullan
            if self._current_cookie:
                self._cookie_use_count += 1
                return self._current_cookie
            # Hiç cookie yok → bekle
            print(f"[{self.cat}] ⏳ Kuyruk boş, harvester bekleniyor...")
            for _ in range(30):
                time.sleep(1)
                entry = self.pop_cookie_from_queue()
                if entry:
                    break
            if entry is None:
                raise Exception("Cookie kuyruğu 30sn boyunca boş! Harvester çalışıyor mu?")

        self._current_profile = random.choice(BROWSER_PROFILES)
        age = ""
        try:
            created = datetime.fromisoformat(entry["ts"])
            age_secs = (datetime.now() - created).total_seconds()
            age = f" ({age_secs:.0f}sn taze)"
        except:
            pass

        self._current_cookie = "; ".join(f"{k}={v}" for k, v in entry["cookies"].items())
        self._cookie_ts = datetime.now()
        self._cookie_use_count = 1
        plat = self._current_profile["platform"] or ("Safari" if "safari" in self._current_profile["impersonate"] else "Firefox")
        print(f"[{self.cat}] 🍪 Yeni cookie | {plat}{age}")

        return self._current_cookie

    def force_rotate_cookie(self):
        """403 sonrası cookie'yi zorla yenile."""
        self._cookie_use_count = 999

    # ─── HEADERS ───
    def _build_headers(self, prof, cookie_header, page=1):
        lang = random.choice(ACCEPT_LANGS)
        is_safari = "safari" in prof["impersonate"].lower()
        slug = self.config.get("category_slug", "")

        if page <= 1:
            referer = f"https://www.hepsiburada.com/{slug}"
        else:
            referer = f"https://www.hepsiburada.com/{slug}?sayfa={page}"

        headers = {
            "User-Agent": prof["ua"],
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": lang,
            "Accept-Encoding": "gzip, deflate, br",
            "Origin": "https://www.hepsiburada.com",
            "Referer": referer,
            "Cookie": cookie_header,
        }

        if not is_safari:
            headers["Sec-Fetch-Dest"] = "empty"
            headers["Sec-Fetch-Mode"] = "cors"
            headers["Sec-Fetch-Site"] = "same-site"

        if prof["sec_ch_ua"]:
            headers["sec-ch-ua"] = prof["sec_ch_ua"]
            headers["sec-ch-ua-platform"] = prof["platform"]
            headers["sec-ch-ua-mobile"] = "?0"

        return headers

    # ─── WARMUP ───
    def _warmup_request(self, prof, cookie_header, proxy_url, page):
        self._warmup_count += 1
        if self._warmup_count % 5 != 1:
            return

        is_safari = "safari" in prof["impersonate"].lower()
        warmup_query = self.config.get("warmup_query", "arama?q=lego")
        warmup_url = f"https://www.hepsiburada.com/{warmup_query}&sayfa={page}"

        headers = {
            "User-Agent": prof["ua"],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": random.choice(ACCEPT_LANGS),
            "Accept-Encoding": "gzip, deflate, br",
            "Cookie": cookie_header,
            "Connection": "keep-alive",
        }
        if not is_safari:
            headers["Sec-Fetch-Dest"] = "document"
            headers["Sec-Fetch-Mode"] = "navigate"
            headers["Sec-Fetch-Site"] = "none"
            headers["Sec-Fetch-User"] = "?1"
            headers["Upgrade-Insecure-Requests"] = "1"
        if prof["sec_ch_ua"]:
            headers["sec-ch-ua"] = prof["sec_ch_ua"]
            headers["sec-ch-ua-platform"] = prof["platform"]
            headers["sec-ch-ua-mobile"] = "?0"

        proxies = {"https": proxy_url, "http": proxy_url} if proxy_url else None
        try:
            curl_requests.get(
                warmup_url, headers=headers, proxies=proxies,
                impersonate=prof["impersonate"], timeout=15,
            )
            print(f"[{self.cat}] 🌐 Warmup OK (sayfa {page})")
            time.sleep(random.uniform(0.5, 1.5))
        except:
            pass

    # ─── API URL ───
    def build_api_url(self, page):
        f = self.config["api_filter"]
        pt = self.config["page_type"]
        ps = self.config["page_size"]
        return f"https://blackgate.hepsiburada.com/moriaapi/api/product?filter={f}&page={page}&pageType={pt}&size={ps}"

    # ─── FETCH ───
    def fetch_api(self, url, page=1):
        cookie_header = self.read_cookie()
        proxy_url, proxy_name = self.get_proxy()

        if self._current_profile is None:
            self._current_profile = random.choice(BROWSER_PROFILES)
        prof = self._current_profile

        self._warmup_request(prof, cookie_header, proxy_url, page)

        warmup_query = self.config.get("warmup_query", "arama?q=lego")
        if page <= 1:
            referer = f"https://www.hepsiburada.com/{warmup_query}"
        else:
            referer = f"https://www.hepsiburada.com/{warmup_query}&sayfa={page}"

        is_safari = "safari" in prof["impersonate"].lower()
        headers = {
            "User-Agent": prof["ua"],
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": random.choice(ACCEPT_LANGS),
            "Accept-Encoding": "gzip, deflate, br",
            "Origin": "https://www.hepsiburada.com",
            "Referer": referer,
            "Cookie": cookie_header,
        }
        if not is_safari:
            headers["Sec-Fetch-Dest"] = "empty"
            headers["Sec-Fetch-Mode"] = "cors"
            headers["Sec-Fetch-Site"] = "same-site"
        if prof["sec_ch_ua"]:
            headers["sec-ch-ua"] = prof["sec_ch_ua"]
            headers["sec-ch-ua-platform"] = prof["platform"]
            headers["sec-ch-ua-mobile"] = "?0"

        proxies = {"https": proxy_url, "http": proxy_url} if proxy_url else None

        # --- Ana istek (network hataları için retry) ---
        last_error = None
        for attempt in range(3):
            try:
                resp = curl_requests.get(
                    url, headers=headers, proxies=proxies,
                    impersonate=prof["impersonate"], timeout=30,
                )
                last_error = None
                break
            except (ConnectionError, OSError, TimeoutError) as e:
                last_error = e
                wait = 2 * (attempt + 1)
                print(f"[{self.cat}] 🌐 Ağ hatası (deneme {attempt+1}/3): {e} → {wait}sn bekleniyor")
                time.sleep(wait)
                # Yeni proxy dene
                proxy_url, proxy_name = self.get_proxy(exclude=proxy_name)
                proxies = {"https": proxy_url, "http": proxy_url} if proxy_url else None
            except Exception as e:
                last_error = e
                break

        if last_error is not None:
            raise Exception(f"Ağ hatası ({proxy_name}): {last_error}")

        # --- 403 retry ---
        if resp.status_code == 403:
            self.mark_proxy_hot(proxy_name)
            self.force_rotate_cookie()
            for retry in range(5):
                retry_proxy_url, retry_proxy_name = self.get_proxy()
                retry_proxies = {"https": retry_proxy_url, "http": retry_proxy_url} if retry_proxy_url else None
                retry_prof = random.choice(BROWSER_PROFILES)
                self._current_profile = retry_prof

                # Yeni cookie varsa al, yoksa mevcut cookie ile devam et
                retry_cookie = cookie_header
                entry = self.pop_cookie_from_queue()
                if entry:
                    retry_cookie = "; ".join(f"{k}={v}" for k, v in entry["cookies"].items())
                    self._current_cookie = retry_cookie

                self._warmup_request(retry_prof, retry_cookie, retry_proxy_url, page)
                retry_headers = self._build_headers(retry_prof, retry_cookie, page)

                plat = retry_prof["platform"] or ("Safari" if "safari" in retry_prof["impersonate"] else "Firefox")
                print(f"[{self.cat}] 🔄 Retry {retry+1}/5 → {retry_proxy_name} {plat} tls:{retry_prof['impersonate']}")

                time.sleep(random.uniform(2, 4))

                try:
                    resp = curl_requests.get(
                        url, headers=retry_headers, proxies=retry_proxies,
                        impersonate=retry_prof["impersonate"], timeout=30,
                    )
                except (ConnectionError, OSError, TimeoutError) as e:
                    print(f"[{self.cat}] 🌐 Retry ağ hatası: {e}")
                    self.mark_proxy_hot(retry_proxy_name)
                    continue

                if resp.status_code != 403:
                    break
                self.mark_proxy_hot(retry_proxy_name)

            if resp.status_code == 403:
                raise Exception(f"HTTP 403 - 5 deneme sonrası reddedildi")

        if resp.status_code != 200:
            raise Exception(f"HTTP {resp.status_code} ({proxy_name})")

        body_lower = resp.text.lower()
        for kw in ["captcha", "bot olduğunuzu", "erişiminiz", "forbidden", "güvensiz"]:
            if kw in body_lower:
                raise Exception(f"Engel: {kw} ({proxy_name})")

        # --- JSON parse güvenliği ---
        try:
            return resp.json()
        except (json.JSONDecodeError, ValueError) as e:
            # API JSON yerine HTML veya boş döndü
            snippet = resp.text[:200] if resp.text else "(boş yanıt)"
            raise Exception(f"JSON parse hatası ({proxy_name}): {e} | Yanıt: {snippet}")

    # ─── PARSE ───
    def parse_products(self, data):
        products_raw = None
        total_count = 0

        if "products" in data:
            prods = data["products"]
            if isinstance(prods, list):
                products_raw = prods
            elif isinstance(prods, dict):
                for k, v in prods.items():
                    if isinstance(v, list) and len(v) > 0:
                        products_raw = v
                        break
                if products_raw is None:
                    products_raw = list(prods.values()) if prods else []
            elif prods is None:
                products_raw = []

        if products_raw is None and "result" in data:
            result = data["result"]
            if isinstance(result, dict):
                if "products" in result:
                    products_raw = result["products"]
                total_count = result.get("totalCount", result.get("productCount", 0))

        if products_raw is None and "data" in data:
            d = data["data"]
            if isinstance(d, dict) and "products" in d:
                products_raw = d["products"]

        if "totalCount" in data:
            total_count = data["totalCount"]
        elif "totalProductCount" in data:
            total_count = data["totalProductCount"]
        elif "totalProducts" in data:
            total_count = data["totalProducts"]

        if total_count == 0:
            last_page = data.get("lastPage", 0)
            page_size = data.get("pageSize", self.config.get("page_size", 36))
            if last_page > 0 and page_size > 0:
                total_count = last_page * page_size

        pagination = data.get("unifiedPagination") or data.get("pagination")
        if isinstance(pagination, dict) and total_count == 0:
            total_count = pagination.get("totalCount", pagination.get("totalProducts", 0))

        if products_raw is None:
            try:
                with open("parse_error_dump.json", "w") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                print(f"[DEBUG] parse_error_dump.json kaydedildi")
                if "products" in data:
                    print(f"[DEBUG] products tipi: {type(data['products']).__name__}, değer: {str(data['products'])[:200]}")
            except:
                pass
            raise Exception(f"Ürün listesi bulunamadı. Key'ler: {list(data.keys())[:10]}")

        if isinstance(products_raw, list) and len(products_raw) == 0:
            return [], total_count

        products = []
        for item in products_raw:
            p = self.extract_product(item)
            if p and p["id"]:
                try:
                    p["price"] = float(p["price"]) if p["price"] else 0.0
                except (ValueError, TypeError):
                    p["price"] = 0.0
                if p["price"] > 0:
                    products.append(p)

        try:
            total_count = int(total_count)
        except (ValueError, TypeError):
            total_count = 0

        return products, total_count

    # ─── EXTRACT ───
    def extract_product(self, m):
        p = {
            "id": _get_str(m, "productId", "sku", "id"),
            "title": _get_str(m, "name", "title", "productName"),
            "price": 0.0,
            "old_price": 0.0,
            "seller": _get_str(m, "merchantName", "seller", "storeName"),
            "image_url": "",
            "product_url": "",
            "in_stock": True,
        }

        variants = m.get("variantList", [])
        if isinstance(variants, list) and variants:
            variant = variants[0]
            for v in variants:
                if isinstance(v, dict) and v.get("isDefault"):
                    variant = v
                    break

            if isinstance(variant, dict):
                if not p["title"]:
                    p["title"] = _get_str(variant, "name", "title")
                if not p["product_url"]:
                    raw_url = _get_str(variant, "url", "slug")
                    if raw_url and not raw_url.startswith("/"):
                        raw_url = "/" + raw_url
                    p["product_url"] = raw_url
                if not p["id"]:
                    p["id"] = _get_str(variant, "sku", "id")

                listing = variant.get("listing")
                if isinstance(listing, dict):
                    pi = listing.get("priceInfo", {})
                    if isinstance(pi, dict):
                        p["price"] = _get_float(pi, "price", "buyingPrice", "salePrice")
                        p["old_price"] = _get_float(pi, "originalPrice", "listPrice", "marketPrice")
                    seller = _get_str(listing, "merchantName", "seller")
                    if seller:
                        p["seller"] = seller
                elif isinstance(listing, list):
                    for l in listing:
                        if not isinstance(l, dict):
                            continue
                        pi = l.get("priceInfo", {})
                        if isinstance(pi, dict):
                            price = _get_float(pi, "price", "buyingPrice")
                            if price > 0:
                                p["price"] = price
                                p["old_price"] = _get_float(pi, "originalPrice", "listPrice")
                                seller = _get_str(l, "merchantName")
                                if seller:
                                    p["seller"] = seller
                                break

                if p["price"] == 0:
                    vl = variant.get("variantListing")
                    if isinstance(vl, list):
                        for l in vl:
                            if not isinstance(l, dict):
                                continue
                            pi = l.get("priceInfo", {})
                            price = _get_float(pi, "price", "buyingPrice")
                            if price > 0:
                                p["price"] = price
                                p["old_price"] = _get_float(pi, "originalPrice", "listPrice")
                                seller = _get_str(l, "merchantName")
                                if seller:
                                    p["seller"] = seller
                                break

        if not p["product_url"]:
            raw_url = _get_str(m, "url", "slug", "productUrl", "link")
            if raw_url and not raw_url.startswith("/"):
                raw_url = "/" + raw_url
            p["product_url"] = raw_url

        p["image_url"] = _get_str(m, "imageUrl", "image", "thumbnailUrl")
        if not p["image_url"]:
            img_urls = m.get("imageUrls")
            if isinstance(img_urls, dict):
                p["image_url"] = _get_str(img_urls, "large", "medium", "small", "original")
        if not p["image_url"]:
            images = m.get("images")
            if isinstance(images, list) and images and isinstance(images[0], str):
                p["image_url"] = images[0]

        if p["price"] == 0:
            price_info = m.get("priceInfo")
            if isinstance(price_info, dict):
                p["price"] = _get_float(price_info, "price", "buyingPrice", "salePrice")
                p["old_price"] = _get_float(price_info, "originalPrice", "listPrice")

        if p["price"] == 0:
            p["price"] = _get_float(m, "price", "salePrice", "currentPrice")
        if p["old_price"] == 0:
            p["old_price"] = _get_float(m, "originalPrice", "listPrice", "oldPrice")

        if not p["id"] and p["product_url"]:
            for sep in ["-pm-", "-p-"]:
                if sep in p["product_url"]:
                    id_part = p["product_url"].split(sep)[1]
                    if "?" in id_part:
                        id_part = id_part.split("?")[0]
                    p["id"] = id_part
                    break

        if not p["seller"]:
            p["seller"] = "Hepsiburada"

        for key in ("price", "old_price"):
            try:
                p[key] = float(p[key]) if p[key] else 0.0
            except (ValueError, TypeError):
                p[key] = 0.0

        return p

    # ─── TELEGRAM ───
    def send_telegram(self, msg, image_url, product_link):
        try:
            full_url = product_link
            if not product_link.startswith("http"):
                full_url = "https://www.hepsiburada.com" + product_link

            api_url = f"https://api.telegram.org/bot{self.config['telegram_token']}/sendMessage"
            keyboard = {"inline_keyboard": [[{"text": "📌 FIRSATA GİT", "url": full_url}]]}
            payload = {
                "chat_id": self.config["telegram_chat_id"],
                "text": msg,
                "reply_markup": json.dumps(keyboard),
            }
            requests.post(api_url, data=payload, timeout=10)
        except Exception as e:
            print(f"[{self.cat}] ⚠️ Telegram hatası: {e}")

    # ─── CHECK PRODUCT ───
    def check_product(self, p, is_first_run):
        conn = self.conn
        try:
            p["price"] = float(p["price"]) if p["price"] else 0.0
        except (ValueError, TypeError):
            p["price"] = 0.0

        cur = conn.execute(
            "SELECT price, lowest_price, seller, miss_count, trust_count, pending_price, in_stock FROM products WHERE id = ?",
            (p["id"],),
        )
        row = cur.fetchone()

        if row is None:
            conn.execute(
                "INSERT INTO products (id, title, price, old_price, lowest_price, seller, image_url, product_url, in_stock, trust_count) VALUES (?, ?, ?, 0, ?, ?, ?, ?, 1, 0)",
                (p["id"], p["title"], p["price"], p["price"], p["seller"], p["image_url"], p["product_url"]),
            )
            conn.commit()
            if not is_first_run:
                msg = f"🆕 Yeni Ürün\n{p['title']}\n\n💰 Fiyat: {format_currency(p['price'])}\n🏪 Satıcı: {p['seller']}\n🆔 Kod: {p['id']}"
                self.send_telegram(msg, p["image_url"], p["product_url"])
            return

        db_price, db_lowest, db_seller, db_miss, db_trust, db_pending, db_in_stock = row

        try:
            db_price = float(db_price) if db_price else 0.0
        except (ValueError, TypeError):
            db_price = 0.0
        try:
            db_lowest = float(db_lowest) if db_lowest else 0.0
        except (ValueError, TypeError):
            db_lowest = 0.0
        try:
            db_pending = float(db_pending) if db_pending else 0.0
        except (ValueError, TypeError):
            db_pending = 0.0
        try:
            db_trust = int(db_trust) if db_trust else 0
        except (ValueError, TypeError):
            db_trust = 0

        if db_lowest <= 0.1:
            db_lowest = db_price if db_price > 0 else p["price"]
            conn.execute("UPDATE products SET lowest_price = ? WHERE id = ?", (db_lowest, p["id"]))

        conn.execute("UPDATE products SET miss_count = 0 WHERE id = ?", (p["id"],))

        if db_seller != p["seller"]:
            conn.execute("UPDATE products SET seller = ? WHERE id = ?", (p["seller"], p["id"]))

        # Stoka dönüş
        if not db_in_stock:
            new_lowest = min(db_lowest, p["price"])
            conn.execute(
                "UPDATE products SET in_stock = 1, price = ?, lowest_price = ?, miss_count = 0, trust_count = 0, pending_price = 0 WHERE id = ?",
                (p["price"], new_lowest, p["id"]),
            )
            conn.commit()
            if p["price"] < db_lowest:
                disc = db_lowest - p["price"]
                rate = (disc / db_lowest) * 100
                msg = f"🔥 Stokta & İndirimli!\n{p['title']}\n\n💰 Şimdi: {format_currency(p['price'])}\n🏅 Önceki En Düşük: {format_currency(db_lowest)}\n📉 Fark: -%{rate:.2f} (-{format_currency(disc)})\n🏪 Satıcı: {p['seller']}\n🆔 Kod: {p['id']}"
            else:
                msg = f"✅ Stokta Yeniden\n{p['title']}\n\n💰 Fiyat: {format_currency(p['price'])}\n🏅 Önceki En Düşük: {format_currency(db_lowest)}\n🏪 Satıcı: {p['seller']}\n🆔 Kod: {p['id']}"
            self.send_telegram(msg, p["image_url"], p["product_url"])
            return

        conn.execute("UPDATE products SET image_url = ? WHERE id = ?", (p["image_url"], p["id"]))

        if p["price"] < db_price:
            disc = db_price - p["price"]
            rate = (disc / db_price) * 100
            new_lowest = min(db_lowest, p["price"])

            conn.execute(
                "UPDATE products SET price = ?, old_price = ?, lowest_price = ?, trust_count = 0, pending_price = 0 WHERE id = ?",
                (p["price"], db_price, new_lowest, p["id"]),
            )
            conn.commit()

            if rate >= self.config["threshold"]:
                icon = "🏆 Yeni En Düşük" if p["price"] < db_lowest else "🔻 Fiyat Düştü"
                msg = f"{icon}  -%{rate:.2f} (-{format_currency(disc)})\n{p['title']}\n\n💰 Şimdi: {format_currency(p['price'])}\n↘️ Önceki: {format_currency(db_price)}\n🏅 Önceki En Düşük: {format_currency(db_lowest)}\n🏪 Satıcı: {p['seller']}\n🆔 Kod: {p['id']}"
                self.send_telegram(msg, p["image_url"], p["product_url"])

        elif p["price"] > db_price:
            if db_trust < 9:
                conn.execute("UPDATE products SET trust_count = trust_count + 1, pending_price = ? WHERE id = ?", (p["price"], p["id"]))
            else:
                conn.execute(
                    "UPDATE products SET price = ?, old_price = ?, trust_count = 0, pending_price = 0 WHERE id = ?",
                    (p["price"], db_price, p["id"]),
                )
                print(f"[{self.cat}] 📈 Fiyat yükseldi: {p['id']} ({db_price:.2f} → {p['price']:.2f})")
        else:
            if db_trust > 0 or db_pending > 0:
                conn.execute("UPDATE products SET trust_count = 0, pending_price = 0 WHERE id = ?", (p["id"],))

        conn.commit()

    # ─── STOK KONTROL ───
    def check_stock_status(self, found_ids):
        miss_threshold = self.config.get("miss_threshold", 20)
        cur = self.conn.execute("SELECT id, miss_count FROM products WHERE in_stock = 1")
        for row in cur.fetchall():
            pid, miss = row
            if pid not in found_ids:
                miss += 1
                if miss >= miss_threshold:
                    self.conn.execute("UPDATE products SET in_stock = 0, miss_count = ? WHERE id = ?", (miss, pid))
                    print(f"[{self.cat}] ⛔ Stoktan Düştü: {pid}")
                else:
                    self.conn.execute("UPDATE products SET miss_count = ? WHERE id = ?", (miss, pid))
        self.conn.commit()

    # ─── TEK TUR ───
    def start_scraper(self):
        self._request_count = 0
        conn = self.conn
        print(f"[{self.cat}] 🔄 Tarama Başlıyor")

        if not os.path.exists(COOKIE_QUEUE_FILE):
            print(f"[{self.cat}] ❌ Cookie dosyası yok! Harvester çalışıyor mu?")
            return False

        cur = conn.execute("SELECT COUNT(*) FROM products")
        db_count = cur.fetchone()[0]
        is_first_run = db_count == 0

        if is_first_run:
            print(f"[{self.cat}] 🚀 İlk Çalıştırma: Sessiz Mod")

        page = 1
        empty_count = 0
        session_total = 0
        found_ids = set()
        total_in_site = 0
        consecutive_403 = 0
        consecutive_net_errors = 0
        MAX_CONSECUTIVE_403 = 3
        MAX_CONSECUTIVE_NET_ERRORS = 5

        page_delay = self.config.get("page_delay", (4, 7))

        while True:
            try:
                url = self.build_api_url(page)
                data = self.fetch_api(url, page)
                consecutive_403 = 0
                consecutive_net_errors = 0
            except Exception as e:
                err_str = str(e)
                if "403" in err_str:
                    consecutive_403 += 1
                    if consecutive_403 >= MAX_CONSECUTIVE_403:
                        print(f"[{self.cat}] 🛑 {MAX_CONSECUTIVE_403} art arda 403 → tur sonu. {session_total} ürün toplandı.")
                        break
                    cooldown = 30 + (consecutive_403 * 15)
                    print(f"[{self.cat}] ⚠️ Sayfa {page}: 403 → {cooldown}sn soğuma ({consecutive_403}/{MAX_CONSECUTIVE_403})")
                    time.sleep(cooldown)
                    self._request_count = 0
                    continue
                elif "Ağ hatası" in err_str or "JSON parse" in err_str:
                    # Geçici hata — sayfayı atlamadan tekrar dene
                    consecutive_net_errors += 1
                    if consecutive_net_errors >= MAX_CONSECUTIVE_NET_ERRORS:
                        print(f"[{self.cat}] 🛑 {MAX_CONSECUTIVE_NET_ERRORS} art arda ağ hatası → tur sonu.")
                        break
                    wait = min(10, 2 * consecutive_net_errors)
                    print(f"[{self.cat}] ⚠️ Sayfa {page}: {e} → {wait}sn sonra tekrar denenecek ({consecutive_net_errors}/{MAX_CONSECUTIVE_NET_ERRORS})")
                    time.sleep(wait)
                    continue
                else:
                    print(f"[{self.cat}] ❌ Sayfa {page}: {e}. Atlanıyor...")
                    page += 1
                    continue

            if page == 1:
                print(f"[{self.cat}] ✅ API OK (warmup aktif)")
                if is_first_run:
                    fname = f"api_dump_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.json"
                    with open(fname, "w") as f:
                        json.dump(data, f, indent=2, ensure_ascii=False)
                    print(f"📋 API dump: {fname}")

            try:
                products, total_count = self.parse_products(data)
            except Exception as e:
                print(f"[{self.cat}] ❌ Parse hatası: {e}")
                page += 1
                continue

            if page == 1:
                total_in_site = total_count
                if total_in_site > 0:
                    ps = self.config.get("page_size", 36)
                    est_pages = (total_in_site + ps - 1) // ps
                    print(f"[{self.cat}] 📦 {total_in_site} ürün | ~{est_pages} sayfa")

            page_count = len(products)
            for p in products:
                session_total += 1
                found_ids.add(p["id"])
                try:
                    self.check_product(p, is_first_run)
                except Exception as e:
                    print(f"[{self.cat}] ⚠️ Ürün hatası {p.get('id','?')}: {e}")

            if page_count > 0:
                print(f"[{self.cat}] └── Sayfa {page} ({page_count} ürün)")
                empty_count = 0
            else:
                empty_count += 1
                if empty_count >= 2:
                    break

            ps = self.config.get("page_size", 36)
            max_pages = max((total_in_site + ps - 1) // ps + 2, 20) if total_in_site > 0 else 50
            if page >= max_pages:
                print(f"[{self.cat}] 🛑 Sayfa limiti ({max_pages}) aşıldı, durduruluyor.")
                break

            if total_in_site > 0 and session_total >= total_in_site:
                break

            page += 1

            delay = random.uniform(*page_delay)
            print(f"[{self.cat}] ⏳ {delay:.1f}sn bekleniyor...")
            time.sleep(delay)

        tour_complete = (total_in_site > 0 and session_total >= total_in_site) or (consecutive_403 == 0 and consecutive_net_errors == 0)
        print(f"[{self.cat}] ✅ Tarama Bitti. {session_total} ürün {'(tam tur)' if tour_complete else '(kısmi tur)'}")

        if session_total > 0 and tour_complete:
            self.check_stock_status(found_ids)
        elif session_total > 0:
            print(f"[{self.cat}] ⚠️ Kısmi tur — stok kontrolü atlandı")

        return session_total > 0

    # ─── ANA DÖNGÜ ───
    def run(self):
        print(f"=== {self.cat} (Core {VERSION}) ===")
        print(f"🍪 Cookie kuyruk: {COOKIE_QUEUE_FILE}")
        print("⏳ Cookie kuyruğu bekleniyor...")

        while not os.path.exists(COOKIE_QUEUE_FILE):
            time.sleep(0.5)

        # Başlangıçta bayat cookie'leri temizle
        try:
            with open(COOKIE_QUEUE_FILE, "r") as f:
                queue = json.load(f)
            now = datetime.now()
            fresh = [e for e in queue if (now - datetime.fromisoformat(e.get("ts", "2000-01-01"))).total_seconds() <= MAX_COOKIE_AGE_SECS]
            stale_count = len(queue) - len(fresh)
            if stale_count > 0:
                with open(COOKIE_QUEUE_FILE, "w") as f:
                    json.dump(fresh, f)
                print(f"🗑️ {stale_count} bayat cookie temizlendi (>{MAX_COOKIE_AGE_SECS}sn)")
            if fresh:
                print(f"✅ Kuyruk hazır! ({len(fresh)} taze cookie)")
            else:
                print("⏳ Taze cookie bekleniyor (harvester üretiyor)...")
                time.sleep(10)
                print("✅ Devam ediliyor")
        except:
            print("✅ Kuyruk dosyası bulundu")

        self.init_db()

        scan_interval = self.config.get("scan_interval", 30)
        consecutive_errors = 0

        while True:
            try:
                ok = self.start_scraper()
                if ok:
                    consecutive_errors = 0
                else:
                    consecutive_errors += 1
            except Exception as e:
                consecutive_errors += 1
                print(f"⚠️ Hata ({consecutive_errors}): {e}")

            if consecutive_errors >= 5:
                print("⏸️ 10 sn bekleniyor...")
                time.sleep(10)
                consecutive_errors = 0

            print(f"--- {scan_interval} sn sonra tekrar ---")
            time.sleep(scan_interval)


# ──────────────────────────────────────────────
#  YARDIMCI FONKSİYONLAR (modül seviyesi)
# ──────────────────────────────────────────────
def _get_str(m: dict, *keys) -> str:
    for k in keys:
        v = m.get(k)
        if isinstance(v, str) and v:
            return v
    return ""


def _get_float(m: dict, *keys) -> float:
    for k in keys:
        v = m.get(k)
        if isinstance(v, (int, float)) and v:
            return float(v)
        if isinstance(v, str) and v:
            try:
                return float(v.replace(",", "."))
            except ValueError:
                continue
    return 0.0


def format_currency(price) -> str:
    try:
        price = float(price)
    except (ValueError, TypeError):
        price = 0.0
    s = f"{price:.2f}"
    int_part, dec_part = s.split(".")
    result = ""
    for i, ch in enumerate(int_part):
        if i > 0 and (len(int_part) - i) % 3 == 0:
            result += "."
        result += ch
    if dec_part == "00":
        return f"{result} TL"
    return f"{result},{dec_part} TL"
