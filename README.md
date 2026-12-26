# OLX Portugal Scraper — Real Estate, Cars, Jobs & Classifieds API

Extract clean, structured listings from **OLX.pt** (Portugal's #1 online marketplace) in seconds—with **zero browser overhead** and **built-in Apify Residential Proxy support** (Portugal IPs pre-configured for reliable cloud scraping).

Powered directly by OLX Portugal's public JSON API, this Actor delivers fast, reliable, analytics-ready data across all 16 top-level categories (**Imóveis / Real Estate**, **Carros, Motos e Barcos**, **Telemóveis & Tecnologia**, **Emprego**, **Serviços**, **Equipamentos**, and 1,500+ subcategories) and all 29 Portuguese districts & islands.

---

## Why Use This Scraper?

- **Blazing Fast, with Built-in Apify Residential Proxy Support:** Pure async HTTP JSON extraction—no Playwright and no headless Chrome. OLX.pt blocks cloud datacenter IPs, so on Apify Cloud the Actor uses Apify Proxy with Residential Portugal IPs by default and automatically rotates to a fresh IP if OLX.pt returns HTTP 403 or 429. For local runs you can set `proxyConfiguration` to `{"useApifyProxy": false}` to send direct requests.
- **Full Structured Data:** Numeric EUR prices, negotiability & price drops, category-specific attributes (bedrooms, area, mileage, fuel, storage, condition), seller profiles (private vs. professional/business), GPS coordinates, and direct high-resolution photo URLs.
- **Flexible Filtering:** Filter by keyword, category, custom subcategory ID, Portuguese district/island, min/max EUR price, private vs. business sellers, sort order, or paste direct OLX.pt search URLs.
- **Automation-Ready:** Export directly to JSON, CSV, Excel, Google Sheets, n8n, Make, Zapier, or webhooks.

---

## Popular Use Cases

- **Portuguese Real Estate Monitoring:** Track apartment sales, rentals, rooms, and commercial properties in Lisbon, Porto, Algarve, and nationwide.
- **Used Car & Fleet Market Intelligence:** Monitor vehicle pricing, mileage, and dealer vs. private inventory across Portugal.
- **E-Commerce & Reseller Arbitrage:** Spot underpriced iPhones, MacBooks, GPUs, tools, and electronics the moment they are listed.
- **B2B Lead Generation:** Extract active Portuguese business sellers, agencies, and local service providers by district.

---

## Input Example

```json
{
  "query": "apartamento T2",
  "category": "imoveis",
  "region": "lisboa",
  "minPrice": 150000,
  "maxPrice": 350000,
  "ownerType": "all",
  "sortBy": "newest",
  "maxItems": 100
}
```

---

## Output Example

```json
{
  "id": 676386512,
  "url": "https://www.olx.pt/d/anuncio/iphone-15-plus-128gb-preto-IDJM31S.html",
  "title": "iPhone 15 Plus 128GB Preto",
  "description": "Vendo iPhone 15 Plus de 128 GB na cor Preto...",
  "price": 320.0,
  "currency": "EUR",
  "price_label": "320 €",
  "negotiable": true,
  "previous_price": null,
  "category_id": 5407,
  "category_type": "electronics",
  "condition": "Usado",
  "region": "Porto",
  "region_id": 13,
  "city": "Cidade Da Maia",
  "city_id": 13637651,
  "latitude": 41.23149,
  "longitude": -8.62534,
  "seller_id": 20799833,
  "seller_name": "Gustavo",
  "seller_company": null,
  "is_business": false,
  "is_promoted": true,
  "has_delivery": false,
  "has_phone": false,
  "attributes": {
    "Estado": "Usado",
    "Modelo": "iPhone 15 Plus",
    "Operador": "Desbloqueado",
    "Capacidade": "128GB"
  },
  "thumbnail_url": "https://ireland.apollo.olxcdn.com:443/v1/files/oukqa3p4po0e-PT/image;s=750x1000",
  "image_urls": [
    "https://ireland.apollo.olxcdn.com:443/v1/files/oukqa3p4po0e-PT/image;s=750x1000"
  ],
  "image_count": 4,
  "created_at": "2026-12-26T19:43:03+00:00",
  "last_refresh_at": "2026-12-26T19:53:10+00:00",
  "status": "active",
  "scraped_at": "2026-12-26T22:45:00+00:00"
}
```

---

## Performance & Limits

- OLX Portugal's search API returns up to **1,000 results per individual query/filter combination**.
- To extract larger volumes, split searches by district (`region`), price range (`minPrice` / `maxPrice`), or pass multiple `startUrls`.
- Typical speed: **100 listings in ~2–3 seconds** on 256 MB RAM.
