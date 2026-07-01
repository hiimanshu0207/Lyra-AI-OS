"""
Lyra Plugin — Web Search
Search DuckDuckGo and fetch web page content.
"""
from __future__ import annotations

from typing import Any

import httpx
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS

from services.plugins.sdk import LyraPlugin


class WebSearchPlugin(LyraPlugin):

    async def execute_command(self, command: str, args: dict[str, Any]) -> Any:
        if command == "search":
            return await self._search(
                args["query"],
                int(args.get("max_results", self.get_setting("max_results", 5))),
            )
        elif command == "fetch_page":
            return await self._fetch_page(args["url"])
        elif command == "news_search":
            return await self._news_search(
                args["query"],
                int(args.get("max_results", 5)),
            )
        raise ValueError(f"Unknown command: {command}")

    async def _search(self, query: str, max_results: int = 5) -> list[dict[str, Any]]:
        """Search DuckDuckGo and return results."""
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(
                query,
                max_results=max_results,
                safesearch="moderate" if self.get_setting("safe_search", True) else "off",
            ):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                })

        if self._context:
            await self._context.emit("search.completed", {"query": query, "count": len(results)})
        return results

    async def _fetch_page(self, url: str) -> dict[str, Any]:
        """Fetch a webpage and extract readable text."""
        timeout = self.get_setting("fetch_timeout_seconds", 10)
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
            )
        }
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        # Remove script and style elements
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()

        text = soup.get_text(separator="\n", strip=True)
        # Collapse blank lines
        lines = [ln for ln in text.splitlines() if ln.strip()]
        clean_text = "\n".join(lines[:200])  # Limit to first 200 lines

        return {
            "url": url,
            "title": soup.title.string if soup.title else "",
            "text": clean_text,
            "char_count": len(clean_text),
        }

    async def _news_search(self, query: str, max_results: int = 5) -> list[dict[str, Any]]:
        """Search for recent news articles."""
        results = []
        with DDGS() as ddgs:
            for r in ddgs.news(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": r.get("body", ""),
                    "source": r.get("source", ""),
                    "published": r.get("date", ""),
                })
        return results
