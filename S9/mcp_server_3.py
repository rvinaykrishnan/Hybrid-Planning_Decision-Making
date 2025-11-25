from mcp.server.fastmcp import FastMCP, Context
import httpx
from bs4 import BeautifulSoup
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
import urllib.parse
import sys
import traceback
import asyncio
from datetime import datetime, timedelta
import time
import re
from pydantic import BaseModel, Field
from models import SearchInput, UrlInput
from models import PythonCodeOutput  # Import the models we need


@dataclass
class SearchResult:
    title: str
    link: str
    snippet: str
    position: int


class RateLimiter:
    def __init__(self, requests_per_minute: int = 30):
        self.requests_per_minute = requests_per_minute
        self.requests = []

    async def acquire(self):
        now = datetime.now()
        # Remove requests older than 1 minute
        self.requests = [
            req for req in self.requests if now - req < timedelta(minutes=1)
        ]

        if len(self.requests) >= self.requests_per_minute:
            # Wait until we can make another request
            wait_time = 60 - (now - self.requests[0]).total_seconds()
            if wait_time > 0:
                await asyncio.sleep(wait_time)

        self.requests.append(now)


class DuckDuckGoSearcher:
    BASE_URL = "https://html.duckduckgo.com/html"
    INSTANT_ANSWER_API = "https://api.duckduckgo.com/"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Cache-Control": "max-age=0",
    }

    def __init__(self):
        self.rate_limiter = RateLimiter()

    def format_results_for_llm(self, results: List[SearchResult]) -> str:
        """Format results in a natural language style that's easier for LLMs to process"""
        if not results:
            return "No results were found for your search query. This could be due to DuckDuckGo's bot detection or the query returned no matches. Please try rephrasing your search or try again in a few minutes."

        output = []
        output.append(f"Found {len(results)} search results:\n")

        for result in results:
            output.append(f"{result.position}. {result.title}")
            output.append(f"   URL: {result.link}")
            output.append(f"   Summary: {result.snippet}")
            output.append("")  # Empty line between results

        return "\n".join(output)

    async def search_instant_answer(self, query: str, ctx: Context) -> Optional[str]:
        """Try DuckDuckGo Instant Answer API as fallback"""
        try:
            params = {
                "q": query,
                "format": "json",
                "no_html": "1",
                "skip_disambig": "1"
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    self.INSTANT_ANSWER_API,
                    params=params,
                    headers={"User-Agent": self.HEADERS["User-Agent"]},
                    timeout=10.0
                )
                response.raise_for_status()
                data = response.json()
                
                # Extract useful information from Instant Answer
                if data.get("AbstractText"):
                    return data["AbstractText"]
                elif data.get("Answer"):
                    return data["Answer"]
                elif data.get("RelatedTopics"):
                    topics = data["RelatedTopics"][:3]
                    return "\n".join([t.get("Text", "") for t in topics if isinstance(t, dict) and t.get("Text")])
        except Exception as e:
            await ctx.info(f"Instant Answer API failed: {str(e)}")
            return None

    async def search(
        self, query: str, ctx: Context, max_results: int = 10
    ) -> List[SearchResult]:
        try:
            # Apply rate limiting
            await self.rate_limiter.acquire()

            # Create form data for POST request
            data = {
                "q": query,
                "b": "",
                "kl": "",
            }

            await ctx.info(f"Searching DuckDuckGo for: {query}")

            async with httpx.AsyncClient(follow_redirects=True) as client:
                result = await client.post(
                    self.BASE_URL, data=data, headers=self.HEADERS, timeout=30.0
                )
                
                # Check if we got a CAPTCHA challenge (202 status or anomaly modal)
                if result.status_code == 202 or "anomaly-modal" in result.text or "bots use DuckDuckGo" in result.text:
                    await ctx.info("DuckDuckGo bot detection triggered - trying Instant Answer API as fallback")
                    instant_answer = await self.search_instant_answer(query, ctx)
                    if instant_answer:
                        # Return as a single result
                        return [SearchResult(
                            title=f"Instant Answer for: {query}",
                            link="https://duckduckgo.com/",
                            snippet=instant_answer,
                            position=1
                        )]
                    await ctx.error("DuckDuckGo bot detection triggered and Instant Answer API unavailable")
                    return []
                
                result.raise_for_status()

            # Parse HTML result
            soup = BeautifulSoup(result.text, "html.parser")
            if not soup:
                await ctx.error("Failed to parse HTML result")
                return []

            # Check for CAPTCHA in parsed HTML
            if soup.find("div", class_="anomaly-modal") or "bots use DuckDuckGo" in result.text:
                await ctx.info("CAPTCHA detected in HTML - trying Instant Answer API")
                instant_answer = await self.search_instant_answer(query, ctx)
                if instant_answer:
                    return [SearchResult(
                        title=f"Instant Answer for: {query}",
                        link="https://duckduckgo.com/",
                        snippet=instant_answer,
                        position=1
                    )]
                return []

            results = []
            for result_elem in soup.select(".result"):
                title_elem = result_elem.select_one(".result__title")
                if not title_elem:
                    continue

                link_elem = title_elem.find("a")
                if not link_elem:
                    continue

                title = link_elem.get_text(strip=True)
                link = link_elem.get("href", "")

                # Skip ad results
                if "y.js" in link:
                    continue

                # Clean up DuckDuckGo redirect URLs
                if link.startswith("//duckduckgo.com/l/?uddg="):
                    link = urllib.parse.unquote(link.split("uddg=")[1].split("&")[0])

                snippet_elem = result_elem.select_one(".result__snippet")
                snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""

                results.append(
                    SearchResult(
                        title=title,
                        link=link,
                        snippet=snippet,
                        position=len(results) + 1,
                    )
                )

                if len(results) >= max_results:
                    break

            # If no results from HTML scraping, try Instant Answer API
            if not results:
                await ctx.info("No results from HTML scraping - trying Instant Answer API")
                instant_answer = await self.search_instant_answer(query, ctx)
                if instant_answer:
                    return [SearchResult(
                        title=f"Instant Answer for: {query}",
                        link="https://duckduckgo.com/",
                        snippet=instant_answer,
                        position=1
                    )]

            await ctx.info(f"Successfully found {len(results)} results")
            return results

        except httpx.TimeoutException:
            await ctx.error("Search request timed out")
            # Try Instant Answer as fallback
            instant_answer = await self.search_instant_answer(query, ctx)
            if instant_answer:
                return [SearchResult(
                    title=f"Instant Answer for: {query}",
                    link="https://duckduckgo.com/",
                    snippet=instant_answer,
                    position=1
                )]
            return []
        except httpx.HTTPError as e:
            await ctx.error(f"HTTP error occurred: {str(e)}")
            # Try Instant Answer as fallback
            instant_answer = await self.search_instant_answer(query, ctx)
            if instant_answer:
                return [SearchResult(
                    title=f"Instant Answer for: {query}",
                    link="https://duckduckgo.com/",
                    snippet=instant_answer,
                    position=1
                )]
            return []
        except Exception as e:
            await ctx.error(f"Unexpected error during search: {str(e)}")
            traceback.print_exc(file=sys.stderr)
            # Try Instant Answer as fallback
            instant_answer = await self.search_instant_answer(query, ctx)
            if instant_answer:
                return [SearchResult(
                    title=f"Instant Answer for: {query}",
                    link="https://duckduckgo.com/",
                    snippet=instant_answer,
                    position=1
                )]
            return []


class WebContentFetcher:
    def __init__(self):
        self.rate_limiter = RateLimiter(requests_per_minute=20)

    async def fetch_and_parse(self, url: str, ctx: Context) -> str:
        """Fetch and parse content from a webpage"""
        try:
            await self.rate_limiter.acquire()

            await ctx.info(f"Fetching content from: {url}")

            async with httpx.AsyncClient() as client:
                result = await client.get(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                    },
                    follow_redirects=True,
                    timeout=30.0,
                )
                result.raise_for_status()

            # Parse the HTML
            soup = BeautifulSoup(result.text, "html.parser")

            # Remove script and style elements
            for element in soup(["script", "style", "nav", "header", "footer"]):
                element.decompose()

            # Get the text content
            text = soup.get_text()

            # Clean up the text
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = " ".join(chunk for chunk in chunks if chunk)

            # Remove extra whitespace
            text = re.sub(r"\s+", " ", text).strip()

            # Truncate if too long
            if len(text) > 8000:
                text = text[:8000] + "... [content truncated]"

            await ctx.info(
                f"Successfully fetched and parsed content ({len(text)} characters)"
            )
            return text

        except httpx.TimeoutException:
            await ctx.error(f"Request timed out for URL: {url}")
            return "Error: The request timed out while trying to fetch the webpage."
        except httpx.HTTPError as e:
            await ctx.error(f"HTTP error occurred while fetching {url}: {str(e)}")
            return f"Error: Could not access the webpage ({str(e)})"
        except Exception as e:
            await ctx.error(f"Error fetching content from {url}: {str(e)}")
            return f"Error: An unexpected error occurred while fetching the webpage ({str(e)})"


# Initialize FastMCP server
mcp = FastMCP("ddg-search")
searcher = DuckDuckGoSearcher()
fetcher = WebContentFetcher()


@mcp.tool()
async def duckduckgo_search_results(input: SearchInput, ctx: Context) -> str:
    """Search DuckDuckGo. Usage: input={"input": {"query": "latest AI developments", "max_results": 5} } result = await mcp.call_tool('duckduckgo_search_results', input)"""
    try:
        results = await searcher.search(input.query, ctx, input.max_results)
        return PythonCodeOutput(result=searcher.format_results_for_llm(results))
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        return f"An error occurred while searching: {str(e)}"


@mcp.tool()
async def download_raw_html_from_url(input: UrlInput, ctx: Context) -> str:
    """Fetch webpage content. Usage: input={"input": {"url": "https://example.com"} } result = await mcp.call_tool('download_raw_html_from_url', input)"""
    return PythonCodeOutput(result=await fetcher.fetch_and_parse(input.url, ctx))


if __name__ == "__main__":
    print("mcp_server_3.py starting")
    if len(sys.argv) > 1 and sys.argv[1] == "dev":
            mcp.run()  # Run without transport for dev server
    else:
        mcp.run(transport="stdio")  # Run with stdio for direct execution
        print("\nShutting down...")