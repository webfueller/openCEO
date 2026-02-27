import json
from typing import List, Dict


def search_web(query: str, max_results: int = 5) -> List[Dict]:
    """Search the web using DuckDuckGo (no API key needed)."""
    try:
        try:
            from ddgs import DDGS  # new package name
        except ImportError:
            from duckduckgo_search import DDGS  # fallback to old name
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=max_results))
        if results:
            return [
                {
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                }
                for r in results
            ]
        # ddgs returned empty — try with http fallback
        raise Exception("No results from DDGS")
    except Exception as e:
        # Fallback: use DuckDuckGo HTML scrape via requests
        try:
            import urllib.request, urllib.parse, json as _json
            q = urllib.parse.quote(query)
            req = urllib.request.Request(
                f"https://api.duckduckgo.com/?q={q}&format=json&no_html=1&skip_disambig=1",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = _json.loads(resp.read())
            results = []
            if data.get("AbstractText"):
                results.append({"title": data.get("Heading",""), "url": data.get("AbstractURL",""), "snippet": data["AbstractText"]})
            for r in data.get("RelatedTopics", [])[:max_results]:
                if isinstance(r, dict) and r.get("Text"):
                    results.append({"title": r.get("Text","")[:80], "url": r.get("FirstURL",""), "snippet": r.get("Text","")})
            if results:
                return results[:max_results]
        except Exception:
            pass
        return [{"title": "Search failed", "url": "", "snippet": str(e), "error": True}]
