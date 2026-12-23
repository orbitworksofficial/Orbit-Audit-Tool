import asyncio
import os
import urllib.parse
import httpx
from dataforseo_client import dataforseo_post, get_dataforseo_auth


def _extract_lighthouse_metrics(mobile_lighthouse: dict, desktop_lighthouse: dict, data_source: str = "live") -> dict:
    """Parse mobile and desktop Lighthouse results into Module 2's output schema."""
    categories = mobile_lighthouse.get("categories", {})
    audits = mobile_lighthouse.get("audits", {})

    # Scores (0-1) converted to 0-100, safely handling null/None values
    perf_val = categories.get("performance", {}).get("score")
    perf_score = int(perf_val * 100) if perf_val is not None else 0

    acc_val = categories.get("accessibility", {}).get("score")
    acc_score = int(acc_val * 100) if acc_val is not None else 0

    bp_val = categories.get("best-practices", {}).get("score")
    bp_score = int(bp_val * 100) if bp_val is not None else 0

    seo_val = categories.get("seo", {}).get("score")
    seo_score = int(seo_val * 100) if seo_val is not None else 0

    # Core Web Vitals (from lab data / audits)
    lcp = audits.get("largest-contentful-paint", {}).get("displayValue", "N/A")
    cls = audits.get("cumulative-layout-shift", {}).get("displayValue", "N/A")
    # Note: Using max-potential-fid (a lab metric) as a stand-in for real-user FID since real-user field data is not always available.
    fid = audits.get("max-potential-fid", {}).get("displayValue", "N/A")

    # Find top issues (audits with low score and high weight)
    issues = []
    for audit in audits.values():
        if audit.get("score") is not None and audit.get("score") < 0.9 and audit.get("details", {}).get("type") == "opportunity":
            issues.append((audit.get("title", ""), audit.get("score", 1.0)))

    # Sort by score ascending (lowest score = biggest issue)
    issues.sort(key=lambda x: x[1])
    top_3_issues = [issue[0] for issue in issues[:3]]

    if not top_3_issues:
        top_3_issues = ["No major performance issues detected."]

    # Average score logic based on available categories
    website_score = int((perf_score + acc_score + bp_score + seo_score) / 4)

    # Incorporate 68 mobile benchmark
    if perf_score < 68:
        website_score = max(0, website_score - 10)  # Penalize overall score
        top_3_issues.insert(0, f"Mobile performance is {perf_score}, below the B2B average of 68.")
        top_3_issues = top_3_issues[:3]

    desktop_perf_val = desktop_lighthouse.get("categories", {}).get("performance", {}).get("score")
    desktop_perf = int(desktop_perf_val * 100) if desktop_perf_val is not None else 0

    return {
        "website_score": website_score,
        "performance": perf_score,
        "accessibility": acc_score,
        "best_practices": bp_score,
        "seo": seo_score,
        "lcp": lcp,
        "fid": fid,
        "cls": cls,
        "mobile_score": perf_score,
        "desktop_score": desktop_perf,
        "top_3_issues": top_3_issues,
        "data_source": data_source,
    }


async def _fetch_pagespeed_insights(url: str, api_key: str) -> dict:
    """Fetch mobile and desktop Lighthouse results from Google PageSpeed Insights API."""
    encoded_url = urllib.parse.quote(url, safe='')
    api_url_mobile = (
        f"https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
        f"?url={encoded_url}&key={api_key}&strategy=mobile"
        f"&category=performance&category=accessibility&category=best-practices&category=seo"
    )
    api_url_desktop = (
        f"https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
        f"?url={encoded_url}&key={api_key}&strategy=desktop&category=performance"
    )

    async with httpx.AsyncClient(timeout=120.0) as client:
        mobile_response, desktop_response = await asyncio.gather(
            client.get(api_url_mobile),
            client.get(api_url_desktop),
        )
        mobile_response.raise_for_status()
        desktop_response.raise_for_status()

        mobile_lighthouse = mobile_response.json().get("lighthouseResult", {})
        desktop_lighthouse = desktop_response.json().get("lighthouseResult", {})
        return _extract_lighthouse_metrics(mobile_lighthouse, desktop_lighthouse, data_source="live")


async def _fetch_dataforseo_lighthouse(url: str) -> dict:
    """Fallback: fetch mobile and desktop Lighthouse results from DataForSEO OnPage Lighthouse API."""
    mobile_payload = [{
        "url": url,
        "for_mobile": True,
        "categories": ["performance", "accessibility", "best_practices", "seo"],
    }]
    desktop_payload = [{
        "url": url,
        "for_mobile": False,
        "categories": ["performance"],
    }]

    mobile_res, desktop_res = await asyncio.gather(
        dataforseo_post("on_page/lighthouse/live/json", mobile_payload, timeout=120.0),
        dataforseo_post("on_page/lighthouse/live/json", desktop_payload, timeout=120.0),
    )

    mobile_task = (mobile_res.get("tasks") or [{}])[0]
    desktop_task = (desktop_res.get("tasks") or [{}])[0]
    mobile_result = (mobile_task.get("result") or [None])[0]
    desktop_result = (desktop_task.get("result") or [None])[0]

    if not mobile_result or not desktop_result:
        raise RuntimeError(
            f"DataForSEO Lighthouse returned empty result: "
            f"mobile={mobile_task.get('status_message')}, desktop={desktop_task.get('status_message')}"
        )

    return _extract_lighthouse_metrics(mobile_result, desktop_result, data_source="live")


async def analyze_website_health(url: str) -> dict:
    """
    Module 2: Website Health (10% weight)
    Calls Google PageSpeed Insights API with the website URL, falling back to DataForSEO Lighthouse if unavailable.
    Benchmark: Industry average website performance score for B2B services is 68 on mobile.
    """
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    api_key = os.getenv("GOOGLE_PAGESPEED_API_KEY")
    if api_key:
        try:
            return await _fetch_pagespeed_insights(url, api_key)
        except Exception as e:
            print(f"PageSpeed API Error: {repr(e)}")

    if get_dataforseo_auth():
        try:
            return await _fetch_dataforseo_lighthouse(url)
        except Exception as e:
            print(f"DataForSEO Lighthouse Error: {repr(e)}")

    if not api_key and not get_dataforseo_auth():
        await asyncio.sleep(2.0)
    return _mock_response()

def _mock_response() -> dict:
    return {
        "website_score": 0,
        "performance": 0,
        "accessibility": 0,
        "best_practices": 0,
        "seo": 0,
        "lcp": "N/A",
        "fid": "N/A",
        "cls": "N/A",
        "mobile_score": 0,
        "desktop_score": 0,
        "top_3_issues": [
            "Data fetch failed: Google PageSpeed API blocked the request or timed out."
        ],
        "data_source": "fallback"
    }
