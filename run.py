#!/usr/bin/env python3
"""
HB Scraper Runner
Kullanım:
    python3 run.py lego
    python3 run.py lego playmobil     # (birden fazla → ayrı thread'ler)
"""

import sys
import os
import importlib
import threading

# categories/ klasörünü import path'e ekle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import HBScraper


def load_category(name: str) -> dict:
    """categories/<name>.py dosyasından CONFIG yükle."""
    try:
        mod = importlib.import_module(f"categories.{name}")
        return mod.CONFIG
    except ModuleNotFoundError:
        print(f"❌ Kategori bulunamadı: categories/{name}.py")
        # Mevcut kategorileri listele
        cat_dir = os.path.join(os.path.dirname(__file__), "categories")
        available = [f[:-3] for f in os.listdir(cat_dir) if f.endswith(".py") and f != "__init__.py"]
        if available:
            print(f"📋 Mevcut kategoriler: {', '.join(available)}")
        sys.exit(1)


def run_category(name: str):
    """Tek bir kategori çalıştır."""
    config = load_category(name)
    scraper = HBScraper(config)
    scraper.run()


def main():
    if len(sys.argv) < 2:
        # Parametre yoksa mevcut kategorileri göster
        cat_dir = os.path.join(os.path.dirname(__file__), "categories")
        available = [f[:-3] for f in os.listdir(cat_dir) if f.endswith(".py") and f != "__init__.py"]
        print("HB Scraper Runner")
        print(f"Kullanım: python3 {sys.argv[0]} <kategori> [kategori2] ...")
        if available:
            print(f"📋 Mevcut kategoriler: {', '.join(available)}")
        sys.exit(0)

    categories = sys.argv[1:]

    if len(categories) == 1:
        # Tek kategori → doğrudan çalıştır
        try:
            run_category(categories[0])
        except KeyboardInterrupt:
            print("\n🛑 Kapatılıyor...")
            sys.exit(0)
    else:
        # Birden fazla → her biri ayrı thread'de
        threads = []
        print(f"🚀 {len(categories)} kategori başlatılıyor: {', '.join(categories)}")
        for name in categories:
            config = load_category(name)
            scraper = HBScraper(config)
            t = threading.Thread(target=scraper.run, name=f"scraper-{name}", daemon=True)
            t.start()
            threads.append(t)
            print(f"   ✅ {config['category_name']} thread başlatıldı")

        try:
            # Ana thread bekle
            while True:
                for t in threads:
                    t.join(timeout=1)
        except KeyboardInterrupt:
            print("\n🛑 Tüm scraper'lar kapatılıyor...")
            sys.exit(0)


if __name__ == "__main__":
    main()
