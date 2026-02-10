"""
Kategori: HB - Lego
"""

CONFIG = {
    # --- Genel ---
    "category_name": "HB - Lego",
    "db_name": "hblego.db",

    # --- Telegram ---
    "telegram_token": "7506594677:AAFbxple64wVztuqd0nMhx3sUvGCR_oYGDo",
    "telegram_chat_id": "6410558081",

    # --- İndirim Eşiği ---
    "threshold": 0.01,          # %0.01'den büyük fiyat düşüşlerini bildir

    # --- API ---
    "api_filter": "VariantList.VariantListing.MerchantName:Hepsiburada%3BcategoryId:2147483639_23031884_297986",
    "page_type": "Merchant",
    "page_size": 36,

    # --- URL Pattern'leri ---
    "category_slug": "lego-c-2147483639_23031884_297986",
    "warmup_query": "arama?q=lego",

    # --- Proxy Listesi ---
    "proxies": [
        "188.191.107.185:8080:0unu9mmQvQC7:5w9jSkxNCok6",
        "78.40.208.61:8080:0Py05fPFKq5v:5cGEe49SDPxl",
        "188.191.107.141:8080:keAipTOQfgrI:GsZpAuMD2nA3",
    ],

    # --- Zamanlama ---
    "scan_interval": 10,        # Turlar arası bekleme (sn)
    "page_delay": (1, 1.5),     # Sayfalar arası bekleme (min, max sn)
    "cookie_rotate_pages": 4,   # Kaç sayfada bir cookie yenile
    "cookie_rotate_delay": (6, 10),  # Cookie değişim bekleme (min, max sn)

    # --- Stok Takip ---
    "miss_threshold": 20,       # Kaç tur görünmezse stoktan düşür
}
