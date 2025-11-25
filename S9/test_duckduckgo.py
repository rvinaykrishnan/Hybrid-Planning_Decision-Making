#!/usr/bin/env python3
"""
Standalone test script to verify DuckDuckGo search functionality
"""

import asyncio
import httpx
from bs4 import BeautifulSoup
import urllib.parse
from dataclasses import dataclass
from typing import List

@dataclass
class SearchResult:
    title: str
    link: str
    snippet: str
    position: int

class DuckDuckGoTester:
    BASE_URL = "https://html.duckduckgo.com/html"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }

    async def test_search(self, query: str, max_results: int = 10) -> List[SearchResult]:
        """Test DuckDuckGo search"""
        print(f"\n🔍 Testing DuckDuckGo search for: '{query}'")
        print("=" * 70)
        
        try:
            # Create form data for POST request
            data = {
                "q": query,
                "b": "",
                "kl": "",
            }

            print(f"📡 Sending POST request to: {self.BASE_URL}")
            print(f"📋 Query: {query}")
            print(f"📋 Headers: {self.HEADERS}")
            
            async with httpx.AsyncClient() as client:
                result = await client.post(
                    self.BASE_URL, 
                    data=data, 
                    headers=self.HEADERS, 
                    timeout=30.0
                )
                
                print(f"\n✅ HTTP Status: {result.status_code}")
                print(f"📄 Response length: {len(result.text)} characters")
                
                result.raise_for_status()

            # Parse HTML result
            soup = BeautifulSoup(result.text, "html.parser")
            if not soup:
                print("❌ Failed to parse HTML result")
                return []

            # Debug: Check what selectors exist
            print(f"\n🔍 Analyzing HTML structure...")
            all_results = soup.select(".result")
            print(f"   Found {len(all_results)} elements with class '.result'")
            
            # Try alternative selectors
            alt_results = soup.select("div.result")
            print(f"   Found {len(alt_results)} elements with selector 'div.result'")
            
            # Check for common DuckDuckGo result patterns
            web_results = soup.select(".web-result")
            print(f"   Found {len(web_results)} elements with class '.web-result'")
            
            # Check if there's a "no results" message
            no_results = soup.find_all(string=lambda text: text and "no results" in text.lower())
            if no_results:
                print(f"   ⚠️ Found 'no results' text: {no_results[:3]}")
            
            # Check for CAPTCHA or bot detection
            captcha = soup.find_all(string=lambda text: text and "captcha" in text.lower())
            if captcha:
                print(f"   ⚠️ Found CAPTCHA text: {captcha[:3]}")
            
            # Save HTML for debugging
            with open("duckduckgo_response.html", "w", encoding="utf-8") as f:
                f.write(result.text)
            print(f"   💾 Saved HTML response to: duckduckgo_response.html")

            results = []
            
            # Try primary selector
            for result_elem in soup.select(".result"):
                title_elem = result_elem.select_one(".result__title")
                if not title_elem:
                    # Try alternative title selectors
                    title_elem = result_elem.select_one("a.result__a")
                    if not title_elem:
                        title_elem = result_elem.select_one("h2")
                
                if not title_elem:
                    continue

                link_elem = title_elem.find("a")
                if not link_elem:
                    link_elem = title_elem if title_elem.name == "a" else None
                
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
                if not snippet_elem:
                    snippet_elem = result_elem.select_one(".result__body")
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

            print(f"\n✅ Successfully parsed {len(results)} results")
            return results

        except httpx.TimeoutException:
            print("❌ Search request timed out")
            return []
        except httpx.HTTPError as e:
            print(f"❌ HTTP error occurred: {str(e)}")
            return []
        except Exception as e:
            print(f"❌ Unexpected error during search: {str(e)}")
            import traceback
            traceback.print_exc()
            return []

    def format_results(self, results: List[SearchResult]) -> str:
        """Format results for display"""
        if not results:
            return "No results found"
        
        output = []
        output.append(f"\n📊 Found {len(results)} search results:\n")
        
        for result in results:
            output.append(f"{result.position}. {result.title}")
            output.append(f"   🔗 URL: {result.link}")
            output.append(f"   📝 Summary: {result.snippet[:100]}..." if len(result.snippet) > 100 else f"   📝 Summary: {result.snippet}")
            output.append("")
        
        return "\n".join(output)


async def test_instant_answer_api(query: str):
    """Test DuckDuckGo Instant Answer API"""
    print(f"\n🔍 Testing DuckDuckGo Instant Answer API for: '{query}'")
    print("=" * 70)
    
    try:
        import httpx
        params = {
            "q": query,
            "format": "json",
            "no_html": "1",
            "skip_disambig": "1"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.duckduckgo.com/",
                params=params,
                timeout=10.0
            )
            print(f"✅ HTTP Status: {response.status_code}")
            data = response.json()
            
            print(f"\n📊 Instant Answer Data:")
            if data.get("AbstractText"):
                print(f"   Abstract: {data['AbstractText'][:200]}...")
            if data.get("Answer"):
                print(f"   Answer: {data['Answer']}")
            if data.get("RelatedTopics"):
                print(f"   Related Topics: {len(data['RelatedTopics'])} found")
                for i, topic in enumerate(data['RelatedTopics'][:3], 1):
                    if isinstance(topic, dict) and topic.get("Text"):
                        print(f"      {i}. {topic['Text'][:100]}...")
            
            return data
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return None

async def main():
    tester = DuckDuckGoTester()
    
    # Test queries
    test_queries = [
        "2008 financial crisis Indian IT companies stock market impact",
        "Python programming",
        "latest AI developments"
    ]
    
    for query in test_queries:
        # Test HTML scraping
        results = await tester.test_search(query, max_results=5)
        print(tester.format_results(results))
        
        # Test Instant Answer API
        instant_data = await test_instant_answer_api(query)
        
        print("\n" + "=" * 70 + "\n")
        
        # Wait a bit between queries to avoid rate limiting
        await asyncio.sleep(2)

if __name__ == "__main__":
    print("🧪 DuckDuckGo Standalone Test")
    print("=" * 70)
    asyncio.run(main())

