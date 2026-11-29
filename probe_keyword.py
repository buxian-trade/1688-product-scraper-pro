# -*- coding: utf-8 -*-
"""1688 关键词搜索候选端点诊断（在 Apify 住宅代理环境下跑）。

目的：确认在 CN 住宅代理 + curl_cffi 指纹条件下，哪个搜索端点能返回真实 offer ID。
把每个候选端点的状态写进 dataset，供后续实现参考。
"""
import asyncio
import json
import re
import sys
import urllib.parse
import uuid

from apify import Actor
from curl_cffi import requests as cffi

IMPS = ["chrome", "chrome124", "chrome120", "safari17_0"]

UA_PC = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
UA_M = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def build_urls(kw: str):
    """候选端点。keywords 用 GBK 编码（1688 中文关键词的既有结论）。"""
    k_gbk = urllib.parse.quote(kw.encode("gbk"))
    k_utf = urllib.parse.quote(kw)
    return [
        ("pc_search_gbk", f"https://s.1688.com/selloffer/offer_search.htm?keywords={k_gbk}", UA_PC),
        ("pc_search_utf", f"https://s.1688.com/selloffer/offer_search.htm?keywords={k_utf}", UA_PC),
        ("pc_supply", f"https://s.1688.com/selloffer/offer_search.htm?keywords={k_gbk}&n=y", UA_PC),
        ("m_offerlist", f"https://m.1688.com/page/offerlist_0.htm?keywords={k_utf}", UA_M),
        ("m_search", f"https://m.1688.com/offer_search/-6B.html?keywords={k_utf}", UA_M),
        ("m_detail_home", f"https://m.1688.com/page/index.html?keywords={k_utf}", UA_M),
    ]


def analyse(url: str, status, html: str):
    ids = list(dict.fromkeys(re.findall(r'(?:detail\.1688\.com/offer/|offerId["\s:=]+)(\d{12,})', html)))
    low = html.lower()
    return {
        "url": url,
        "status": status,
        "bytes": len(html),
        "offer_ids_found": len(ids),
        "sample_ids": ids[:5],
        "punish": ("/punish" in low or "x5secdata" in low),
        "login_wall": "login.1688.com" in low,
        "has_context": "window.context" in html,
    }


async def probe(proxy_cfg, name, url, ua):
    try:
        sid = uuid.uuid4().hex
        proxy_url = await proxy_cfg.new_url(session_id=sid)
        proxies = {"http": proxy_url, "https": proxy_url}
        r = await asyncio.to_thread(
            cffi.get, url, impersonate="chrome124", proxies=proxies,
            headers={"User-Agent": ua, "Referer": "https://www.1688.com/",
                     "Accept-Language": "zh-CN,zh;q=0.9"},
            timeout=35, allow_redirects=True)
        html = r.text or ""
        out = analyse(url, r.status_code, html)
        out["probe"] = name
        out["final_url"] = str(r.url)[:180]
        return out
    except Exception as e:
        return {"probe": name, "url": url, "error": str(e)[:200]}


async def main():
    async with Actor:
        inp = await Actor.get_input() or {}
        kw = (inp.get("keyword") or "女装").strip()

        proxy_cfg = await Actor.create_proxy_configuration(groups=["RESIDENTIAL"], country_code="CN")
        if not proxy_cfg:
            Actor.log.error("no residential proxy")
            return

        Actor.log.info(f"diagnosing keyword='{kw}' across {len(build_urls(kw))} endpoints")
        results = await asyncio.gather(*[probe(proxy_cfg, n, u, ua) for n, u, ua in build_urls(kw)])

        for r in results:
            if "error" not in r:
                await Actor.push_data(r)

        await Actor.set_value("SUMMARY", {
            "keyword": kw,
            "results": [{k: r.get(k) for k in ("probe", "status", "bytes", "offer_ids_found", "punish", "login_wall", "error")} for r in results],
        })


if __name__ == "__main__":
    asyncio.run(main())
