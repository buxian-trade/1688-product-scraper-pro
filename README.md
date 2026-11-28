# 1688 Product Scraper - Wholesale Data, SKU Images & Price Tiers

[![Apify Store](https://img.shields.io/badge/Apify%20Store-1688%20Product%20Scraper-FF6A00)](https://apify.com/buxian_trade/1688-product-scraper-pro)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)

> **Run it without any setup:** [Open on Apify Store →](https://apify.com/buxian_trade/1688-product-scraper-pro) — free during the launch period.
> This repository is the open-source code behind that Actor. Clone it, run it on Apify from Git, or fork it for your own extraction pipeline.

Scrape any 1688.com offer into structured JSON: full quantity price tiers, stock, sales count, package weight and dimensions, one image per SKU option, supplier repeat-purchase rate, and the whole image gallery. No 1688 account, no cookies, no login. Download as JSON, CSV or Excel.

## Architecture

```
offer ID ──► detail.1688.com page ──► window.context (embedded JSON)
              │ curl_cffi TLS fingerprint + residential proxy (CN)
              │
              └──► extract_context()  bracket-matching parser for the IIFE payload
                    └──► parse_product()  ~20 field groups → one dataset item
                          └──► Apify dataset (JSON / CSV / Excel / API / webhooks)
```

Key design choices, and why:

| Choice | Why |
|---|---|
| Parse `window.context` instead of DOM | The page renders from this embedded payload; DOM scraping breaks on every A/B test. |
| Bracket-matching parser (no regex) | The payload is an IIFE `(window.contextPath,{...})`; naive regex truncates at the first `}` inside a string. |
| `curl_cffi` browser impersonation | The detail page gates on TLS fingerprint, not just User-Agent. |
| Fresh proxy session per request | 1688 counts requests per egress IP; rotation keeps the success rate high. |
| Failed offers pushed with `error` field | Never silently drop a row — the dataset always has one item per offer ID. |

## Run locally

```bash
pip install -r requirements.txt
export APIFY_TOKEN=your_apify_token      # Windows: set APIFY_TOKEN=...
apify run
```

Or push the code straight to your own Apify Actor and run it from the Console.

## Use it as an API

```bash
curl -X POST "https://api.apify.com/v2/acts/buxian_trade~1688-product-scraper-pro/runs?token=YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"offerIds":["997267311734"],"maxItems":10}'
```

```python
from apify_client import ApifyClient

client = ApifyClient("YOUR_TOKEN")
run = client.actor("buxian_trade/1688-product-scraper-pro").call(
    run_input={"offerIds": ["997267311734", "624584120263"], "maxItems": 20}
)
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["offerId"], item["title"], item["weight_g"])
```

---

Scrape any 1688.com offer into structured JSON: full quantity price tiers, stock, sales count, package weight and dimensions, one image per SKU option, supplier repeat-purchase rate, and the whole image gallery. No 1688 account, no cookies, no login. Download as JSON, CSV or Excel.

---

## ✅ What you get / ❌ What it is not

| ✅ You get | ❌ It is not |
|---|---|
| Quantity price tiers (`priceTiers`) — real wholesale ladder, not one misleading "from" price | Not a keyword search tool (offer IDs only in this version) |
| Package `weight_g` + `dimension` (L×W×H, cm³) — the fields other 1688 scrapers miss | Not a seller-account tool — reads public product pages only |
| One `imageUrl` per SKU colour/size option | Not a translations service — titles stay in original Chinese |
| Stock, sales count, MOQ (`beginAmount`) per offer | Not a private/ordering data tool |
| Supplier company name, province/city, repeat-purchase rate, verified status | |
| Full image gallery (12+ images on Alibaba CDN) | |

---

## Why this 1688 scraper?

Most 1688 scrapers stop at title + one price. If you source from 1688 for dropshipping, e-commerce or manufacturing, the expensive part is the data that follows: how much does one unit weigh, how big is the package, what does each colour variant actually look like, how does the wholesale ladder step down. This actor extracts those directly from the offer page's embedded context data:

- **`weight_g` and `dimension`** — estimate shipping and volumetric weight without asking the supplier.
- **`skuProps`** — every colour/size variant mapped to its own photo, so your catalog shows the right image per option.
- **`priceTiers`** — the full quantity-break ladder, so you can compute true unit cost at any order volume.
- **`skuCombos`** — per-combination price, stock and skuId for the whole SKU matrix.
- **Supplier signals** — repeat purchase rate (`repeatRate`), verified status, location.

## Who it is for

- Dropshippers and marketplace sellers importing from 1688 into Shopify, Shopee, TikTok Shop or 店小秘.
- Sourcing agents building supplier shortlists and landed-cost estimates.
- Developers who need a 1688 scraper API they can call from Python, JavaScript, curl, n8n or an AI agent.

---

## Quick start

### Option 1 — Apify Console (no code)

1. Open the **Input** tab.
2. Paste one or more 1688 offer IDs into **1688 offer IDs**. The ID is the number in `detail.1688.com/offer/997267311734.html` → `997267311734`.
3. Click **Start**. Results appear in the **Output** tab; download as JSON, CSV or Excel.

### Option 2 — API

```bash
curl -X POST "https://api.apify.com/v2/acts/buxian_trade~1688-product-scraper-pro/runs?token=YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"offerIds":["997267311734"],"maxItems":10,"concurrency":8}'
```

Then read the dataset:

```bash
curl "https://api.apify.com/v2/datasets/DATASET_ID/items?format=csv&token=YOUR_TOKEN"
```

### Option 3 — Python client

```python
from apify_client import ApifyClient

client = ApifyClient("YOUR_TOKEN")

run = client.actor("buxian_trade/1688-product-scraper-pro").call(
    run_input={"offerIds": ["997267311734", "624584120263"], "maxItems": 20}
)
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["offerId"], item["title"], item["weight_g"])
```

### Option 4 — Give it to your AI assistant

Paste this block into ChatGPT, Claude, Cursor or any agent:

```text
Use Apify Actor buxian_trade/1688-product-scraper-pro to scrape 1688.com wholesale
products by offer ID. Example with ApifyClient:
client.actor("buxian_trade/1688-product-scraper-pro").call(run_input={"offerIds":["997267311734"],"maxItems":10,"concurrency":8}),
then read client.dataset(run["defaultDatasetId"]).iterate_items().
Fields: offerId, url, title, price {min,max,beginAmount,stock,soldCount}, priceTiers,
supplier {companyName,province,city,repeatRate,verified}, skuProps (per-variant images),
skuCombos, weight_g, dimension {length_cm,width_cm,height_cm,volume_cm3}, images, imageCount.
```

---

## Input

| Field | Type | Default | Description |
|---|---|---:|---|
| `offerIds` | array of strings | — | **Required.** 1688 offer IDs. 1 to 1,000 per run. |
| `maxItems` | integer | 50 | Stop after this many products. Useful for a small test first. |
| `concurrency` | integer | 8 | Parallel requests (1–20). Higher is faster, uses more proxy bandwidth. |

---

## Output example

```json
{
  "offerId": "997267311734",
  "url": "https://detail.1688.com/offer/997267311734.html",
  "title": "秋冬摇粒绒外套卫衣女加绒加厚拉链开衫立领抓绒衣休闲保暖上衣",
  "price": {
    "min": 23, "max": 24, "beginAmount": 1,
    "stock": 34833, "soldCount": 4636, "currency": "CNY"
  },
  "priceTiers": [
    { "beginAmount": 1, "price": 24 },
    { "beginAmount": 500, "price": 23 }
  ],
  "weight_g": 550,
  "dimension": { "length_cm": 35, "width_cm": 30, "height_cm": 5, "volume_cm3": 5250 },
  "skuProps": [
    {
      "propName": "颜色",
      "values": [
        { "name": "乳白色", "imageUrl": "https://cbu01.alicdn.com/img/ibank/...-0-cib.jpg" },
        { "name": "香芋紫", "imageUrl": "https://cbu01.alicdn.com/img/ibank/...-0-cib.jpg" }
      ]
    }
  ],
  "skuCombos": [
    { "specKey": "颜色:乳白色", "price": 24, "stock": 1200, "skuId": "562270..." }
  ],
  "supplier": { "companyName": "蠡县秋意暖服装厂", "repeatRate": 58, "verified": true },
  "images": ["https://cbu01.alicdn.com/img/ibank/..."],
  "imageCount": 12
}
```

Some fields depend on what the public offer page exposes. When a field is unavailable the actor returns `null` or an empty array — never an invented value.

---

## Pricing

**Free during the launch period.**

Pay-per-result pricing is planned (failed or blocked offers will not be charged). This README will be updated when paid pricing goes live — the actor itself will always offer a free tier for small runs.

---

## How it works

1. Builds the public detail URL for each offer ID and fetches it through China-routed residential proxies with browser TLS fingerprinting (curl_cffi).
2. Parses the `window.context` embedded dataset on the page — the same structured source the 1688 front-end renders from.
3. Normalizes fields into the stable schema above; unavailable values stay `null`.
4. Each offer is retried up to 3 times with a fresh proxy session; failed offers are pushed with an `error` field.

## Is it legal to scrape 1688.com?

The actor reads publicly available product pages only — no login, no account data, no orders. Scraping public web data is generally allowed in many jurisdictions, but review 1688.com's terms and your local laws before heavy use.

---

## Use cases

- Source suppliers for dropshipping: weight + dimensions + price ladder in one call.
- Build a 1688 catalog import: `offerId`, `title`, `price.min`, `weight_g`, `images` map straight into most listing tools.
- Monitor supplier prices and stock on an Apify schedule.
- Feed offers to an AI agent (see Option 4 above).

---

## FAQ

**Do I need a 1688 account, cookies or a login?**
No. The scraper handles the anti-bot layer with residential proxy rotation and browser TLS fingerprinting. You only supply offer IDs.

**Can I search by keyword instead of offer ID?**
Not in this version — offer IDs only. 1688 keyword search requires a login session, which we deliberately avoid so you never have to share credentials.

**Are titles translated?**
No. Titles, SKU names and supplier names stay in the original Chinese. Field names are in English.

**Will weight and dimensions always be present?**
They come from the supplier's packaging data. For apparel, home goods and 3C accessories they are almost always present. For bulk raw materials or custom-made items they can be `null`.

**How reliable is it?**
Each offer is retried up to 3 times with fresh proxy sessions. Success depends on 1688's anti-bot state and usually sits around 90–97%. Failed offers appear in the dataset with an `error` field.

**Can I import straight into Shopify / Shopee / 店小秘?**
Yes — download the dataset as CSV and map the columns. `offerId`, `title`, `price.min`, `weight_g` and `images` cover the required fields for most listing tools.

**Does it work with n8n / Make / webhooks?**
Yes — start a run through the API or integrations and deliver the dataset anywhere Apify supports (Google Sheets, databases, webhooks, S3…).

**What happens if 1688 changes their site?**
We monitor the page structure and patch within 24–48 hours of a breaking change, at no extra cost.

---

## Limitations

- **Offer IDs only.** No keyword search, no category browsing in this version.
- **China-focused proxies.** Requests route through China residential proxies for accuracy.
- **Anti-bot variance.** On rare occasions 1688 tightens its checks and the success rate temporarily drops.
- **Public data only.** No seller accounts, no orders, no private data.

---

## Changelog

- **0.2** — Residential proxy routing fixed for 1688 detail pages; per-SKU images and quantity tiers in the default output; listing README expanded.
- **0.1** — Initial release.

---

## Support

Open an issue on the **Issues** tab with your offer ID and run ID — business-day response within 24 hours. If this actor saved you an afternoon of supplier emails, a rating on the **Reviews** tab helps a lot.
