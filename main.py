# -*- coding: utf-8 -*-
"""1688 Product Scraper - Weight, SKU Images & Tiered Pricing.

核心：curl_cffi(TLS伪装) + Apify数据中心代理(每请求换IP) + 并发 + 重试
"""
import asyncio
import json
import random
import re
import uuid

from apify import Actor
from curl_cffi import requests as cffi

IMPS = ["chrome", "chrome124", "chrome120", "safari17_0"]


# ---------------- 解析 ----------------
def extract_context(html: str):
    """window.context 是 IIFE: (window.contextPath,{...})，用括号配对提取。"""
    anchor = "(window.contextPath,"
    i = html.find(anchor)
    if i < 0:
        return None
    start = html.find("{", i + len(anchor))
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for j in range(start, len(html)):
        ch = html[j]
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[start:j + 1])
                except Exception:
                    return None
    return None


def _f(mod):
    return (mod or {}).get("fields") or {}


def parse_product(data: dict, offer_id: str, html: str = ""):
    """把 window.context 解析成结构化商品。"""
    d = (data.get("result") or {}).get("data") or {}

    # 标题
    title = _f(d.get("productTitle")).get("title") or ""

    # 供应商（多路径 + 正则兜底）
    shop = _f(d.get("shopInfo")) or _f(d.get("sellerInfo")) or {}
    company = shop.get("companyName") or shop.get("shopName") or ""
    repeat = shop.get("repeatRate")
    if not company and html:
        m = re.search(r'"companyName"\s*:\s*"([^"]{2,60})"', html)
        if m:
            company = m.group(1)
    if repeat is None and html:
        m = re.search(r'"repeatRate"\s*:\s*"?([\d.]+)"?', html)
        if m:
            repeat = _to_num(m.group(1))
    supplier = {
        "companyName": company,
        "shopId": str(shop.get("shopId") or ""),
        "repeatRate": repeat,
        "province": shop.get("province") or "",
        "city": shop.get("city") or "",
        "bizType": shop.get("bizType") or "",
        "verified": bool(shop.get("tpYear") or shop.get("isTp")),
        "tpYears": _to_num(shop.get("tpYear")),
    }

    # 价格 / 起订 / 库存
    mp = _f(d.get("mainPrice"))
    twp = ((mp.get("finalPriceModel") or {}).get("tradeWithoutPromotion") or {})
    price = {
        "min": _to_num(twp.get("offerMinPrice")),
        "max": _to_num(twp.get("offerMaxPrice")),
        "beginAmount": _to_num(twp.get("offerBeginAmount")),
        "stock": _to_num(twp.get("canBookedAmountOriginal")),
        "currency": "CNY",
    }

    # dataJson（含 sku / 阶梯价 / 销量）
    root = _f(d.get("Root"))
    dj = root.get("dataJson")
    if isinstance(dj, str):
        try:
            dj = json.loads(dj)
        except Exception:
            dj = {}
    dj = dj or {}

    op = ((dj.get("orderParamModel") or {}).get("orderParam") or {})
    if op.get("saledCount") is not None:
        price["soldCount"] = _to_num(op.get("saledCount"))
    if price.get("stock") is None:
        price["stock"] = _to_num(op.get("canBookedAmount"))
    if price.get("beginAmount") is None:
        price["beginAmount"] = _to_num(op.get("beginNum"))

    # 阶梯价
    skp = op.get("skuParam") or {}
    tiers = []
    for t in (skp.get("skuRangePrices") or []):
        tiers.append({
            "beginAmount": _to_num(t.get("beginAmount")),
            "price": _to_num(t.get("price")),
        })

    # SKU 规格 + 每个规格值的图
    sku_model = dj.get("skuModel") or {}
    props = []
    for p in (sku_model.get("skuProps") or []):
        vals = []
        for v in (p.get("value") or []):
            vals.append({
                "name": v.get("name") or v.get("value") or "",
                "imageUrl": v.get("imageUrl") or "",
            })
        props.append({
            "propId": str(p.get("propId") or ""),
            "propName": p.get("prop") or "",
            "values": vals,
        })

    # SKU 组合（价格/库存）
    sku_combos = []
    for k, v in (sku_model.get("skuInfoMap") or {}).items():
        if not isinstance(v, dict):
            continue
        sku_combos.append({
            "specKey": k,
            "price": _to_num(v.get("price") or v.get("discountPrice")),
            "stock": _to_num(v.get("canBookedAmount") or v.get("amountOnSale")),
            "skuId": str(v.get("skuId") or ""),
        })

    # 重量 / 尺寸
    pack = _f(d.get("productPackInfo"))
    ship = _f(d.get("shippingServices"))
    weight_g = None
    pws = (pack.get("pieceWeightScale") or {})
    info = (pws.get("pieceWeightScaleInfo") or [])
    if info and isinstance(info[0], dict):
        weight_g = _to_num(info[0].get("weight"))
    if weight_g is None:
        uw = ship.get("unitWeight")
        if uw:
            weight_g = _to_num(float(uw) * 1000)  # kg → g
    dimension = None
    if info and isinstance(info[0], dict):
        dimension = {
            "length_cm": _to_num(info[0].get("length")),
            "width_cm": _to_num(info[0].get("width")),
            "height_cm": _to_num(info[0].get("height")),
            "volume_cm3": _to_num(info[0].get("volume")),
        }

    # 图片
    gal = _f(d.get("gallery"))
    images = [u for u in (gal.get("offerImgList") or []) if u]

    return {
        "offerId": offer_id,
        "url": f"https://detail.1688.com/offer/{offer_id}.html",
        "title": title,
        "price": price,
        "priceTiers": tiers,
        "supplier": supplier,
        "skuProps": props,
        "skuCombos": sku_combos,
        "weight_g": weight_g,
        "dimension": dimension,
        "images": images,
        "imageCount": len(images),
    }


def _to_num(v):
    if v is None:
        return None
    try:
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return None
        return float(v) if "." in str(v) else int(v)
    except Exception:
        return None


# ---------------- 抓取 ----------------
async def scrape_one(ctx, offer_id, proxy_cfg, sem, stats):
    async with sem:
        url = f"https://detail.1688.com/offer/{offer_id}.html"
        for attempt in range(3):
            try:
                # 每请求独立 session → 换新 IP
                sid = uuid.uuid4().hex  # 不能带连字符
                proxy_url = await proxy_cfg.new_url(session_id=sid)
                proxies = {"http": proxy_url, "https": proxy_url}
                imp = random.choice(IMPS)

                r = await asyncio.to_thread(
                    cffi.get, url, impersonate=imp, proxies=proxies,
                    timeout=30, allow_redirects=True)

                html = r.text
                if "login.taobao.com" in r.url or len(html) < 5000:
                    stats["blocked"] += 1
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue

                data = extract_context(html)
                if not data:
                    stats["blocked"] += 1
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue

                item = parse_product(data, offer_id, html)
                if not item["title"]:
                    raise ValueError("no title")
                stats["ok"] += 1
                await ctx.push_data(item)
                return item
            except Exception as e:
                if attempt == 2:
                    stats["failed"] += 1
                    await ctx.push_data({"offerId": offer_id, "error": str(e)[:200]})
                else:
                    await asyncio.sleep(1.2 * (attempt + 1))
        return None


async def search_offers(proxy_cfg, keyword, limit):
    """关键词搜索：返回 offer ID 列表。多端点依次尝试，任一成功即返回。"""
    import urllib.parse

    k_gbk = urllib.parse.quote(keyword.encode("gbk"))
    k_utf = urllib.parse.quote(keyword)
    endpoints = [
        f"https://s.1688.com/selloffer/offer_search.htm?keywords={k_gbk}",
        f"https://s.1688.com/selloffer/offer_search.htm?keywords={k_utf}",
        f"https://s.1688.com/page/offerlist_0.htm?keywords={k_utf}",
        f"https://m.1688.com/page/offerlist_0.htm?keywords={k_utf}",
        f"https://m.1688.com/offer_search/-6B.html?keywords={k_utf}",
        f"https://www.1688.com/selloffer/offer_search.htm?keywords={k_utf}",
        f"https://so.1688.com/selloffer/offer_search.htm?keywords={k_utf}",
    ]

    for url in endpoints:
        try:
            sid = uuid.uuid4().hex
            proxy_url = await proxy_cfg.new_url(session_id=sid)
            proxies = {"http": proxy_url, "https": proxy_url}
            r = await asyncio.to_thread(
                cffi.get, url, impersonate=random.choice(IMPS), proxies=proxies,
                headers={"Referer": "https://www.1688.com/",
                         "Accept-Language": "zh-CN,zh;q=0.9"},
                timeout=35, allow_redirects=True)
            html = r.text or ""
            if "/punish" in html or "x5secdata" in html:
                Actor.log.warning(f"blocked by punish: {url[:70]}")
                continue
            ids = list(dict.fromkeys(
                re.findall(r'(?:detail\.1688\.com/offer/|offerId["\s:=]+)(\d{12,})', html)))
            Actor.log.info(f"search '{keyword}' via {url[:60]} -> {len(ids)} ids, {len(html)} bytes")
            if not ids and len(html) > 5000:
                # 诊断：页面有内容但没提取到 ID，记录结构特征
                await Actor.push_data({"probe": "no_ids", "url": url, "bytes": len(html),
                                       "has_offer_word": "offer" in html,
                                       "has_detail": "detail.1688.com" in html,
                                       "json_keys": re.findall(r'"(offerId|dataId|id)"\s*:', html)[:5],
                                       "snippet": html[:1500]})
            if ids:
                return ids[:limit]
        except Exception as e:
            Actor.log.warning(f"search endpoint failed {url[:60]}: {str(e)[:100]}")
    return []


async def main():
    async with Actor:
        inp = await Actor.get_input() or {}
        offer_ids = [str(x).strip() for x in (inp.get("offerIds") or []) if str(x).strip()]
        keyword = (inp.get("keyword") or "").strip()
        max_items = int(inp.get("maxItems") or 50)
        concurrency = min(int(inp.get("concurrency") or 8), 20)

        # 1688 只放行住宅代理（数据中心代理会被跳登录页/验证）
        proxy_cfg = await Actor.create_proxy_configuration(
            groups=["RESIDENTIAL"],
            country_code="CN",
        )
        if not proxy_cfg:
            Actor.log.error("no residential proxy available")
            return

        # 关键词模式：先搜索拿到 offer ID
        if keyword and not offer_ids:
            Actor.log.info(f"keyword mode: '{keyword}'")
            offer_ids = await search_offers(proxy_cfg, keyword, max_items)
            if not offer_ids:
                Actor.log.error(f"keyword search returned no offers for '{keyword}'")
                return
        offer_ids = offer_ids[:max_items]

        if not offer_ids:
            Actor.log.warning("no offerIds or keyword provided")
            return

        sem = asyncio.Semaphore(concurrency)
        stats = {"ok": 0, "failed": 0, "blocked": 0}
        Actor.log.info(f"start: {len(offer_ids)} offers, concurrency={concurrency}")

        await asyncio.gather(*[scrape_one(Actor, oid, proxy_cfg, sem, stats) for oid in offer_ids])

        Actor.log.info(f"done: ok={stats['ok']} failed={stats['failed']} blocked={stats['blocked']}")


if __name__ == "__main__":
    asyncio.run(main())
