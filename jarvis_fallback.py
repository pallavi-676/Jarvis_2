import webbrowser
from urllib.parse import quote_plus, quote
import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime
import xml.etree.ElementTree as ET

class BingNews:
    def search(self, query, num_results=10):
        print(f"Searching Bing News for: {query}")
        url = f"https://www.bing.com/news/search?q={quote(query)}&format=rss"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36"
        }
        
        try:
            response = requests.get(url, headers=headers, timeout=10)
            root = ET.fromstring(response.content)
            
            results = []
            channel = root.find('channel')
            if channel:
                for item in channel.findall('item'):
                    try:
                        title = item.find('title').text
                        link = item.find('link').text
                        desc = item.find('description').text
                        pub_date = item.find('pubDate').text
                        
                        # Parse date
                        date_obj = datetime.min
                        try:
                            # Fri, 05 Dec 2025 04:10:00 GMT
                            date_obj = datetime.strptime(pub_date, "%a, %d %b %Y %H:%M:%S %Z")
                        except:
                            pass
                            
                        results.append({
                            'title': title,
                            'body': desc,
                            'href': link,
                            'date': date_obj,
                            'date_str': pub_date
                        })
                    except:
                        continue
            
            return results[:num_results]
        except Exception as e:
            print(f"Bing News Error: {e}")
            return []

class YahooSearch:
    def search(self, query, num_results=10):
        print(f"Searching Yahoo for: {query}")
        url = f"https://search.yahoo.com/search?p={quote(query)}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36"
        }
        
        try:
            response = requests.get(url, headers=headers, timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            results = []
            
            # Strategy 1: Standard 'algo' results
            for result in soup.find_all('div', class_='algo'):
                self._parse_result(result, results)
                
            # Strategy 2: 'c-card' results (rich snippets/recipes)
            if not results:
                for result in soup.find_all('div', class_='c-card'):
                    self._parse_result(result, results)
            
            # Strategy 3: Fallback to any h3 > a
            if not results:
                for h3 in soup.find_all('h3'):
                    a = h3.find('a')
                    if a and a.get('href', '').startswith('http'):
                        # Find closest parent div as container
                        container = h3.parent
                        self._parse_result(container, results)

            return results[:num_results]
            
        except Exception as e:
            print(f"Yahoo Search Error: {e}")
            return []

    def _parse_result(self, container, results):
        try:
            # Find Title and Link
            # Yahoo uses various classes for titles: h3, s-title, compTitle
            title_tag = container.find('h3') or container.find(class_='s-title') or container.find(class_='compTitle')
            
            if not title_tag:
                # Try finding 'a' directly if container is the link parent
                a_tag = container.find('a')
            else:
                a_tag = title_tag.find('a')
                
            if not a_tag:
                return

            title = a_tag.get_text().strip()
            href = a_tag.get('href')
            
            if not href or not href.startswith('http'):
                return

            # Handle Yahoo wrapped URLs (r.search.yahoo.com)
            if 'r.search.yahoo.com' in href:
                # Yahoo uses path parameters like /RU=.../
                # Regex to find RU=... up to the next / or end of string
                try:
                    ru_match = re.search(r'/RU=([^/]+)', href)
                    if ru_match:
                        from urllib.parse import unquote
                        href = unquote(ru_match.group(1))
                except:
                    pass # Keep original if extraction fails
            
            # Skip Yahoo Search internal links (pagination, etc)
            # But allow news/sports on yahoo.com
            if 'search.yahoo.com' in href and 'r.search.yahoo.com' not in href:
                return
                
            # Find Description
            desc = ""
            desc_tag = container.find('div', class_='compText') or container.find('p')
            if desc_tag:
                desc = desc_tag.get_text().strip()
            
            # Find Date
            date_obj = datetime.min
            date_str = ""
            
            # Yahoo often puts date in span.fc-2nd or similar
            date_span = container.find('span', class_='fc-2nd')
            if date_span:
                date_text = date_span.get_text().strip()
                # Parse "Month D, YYYY" or "X days ago"
                date_str = date_text
                # Simple parsing attempt
                try:
                    # Try to find a year
                    year_match = re.search(r'20\d{2}', date_text)
                    if year_match:
                        # Very rough approximation
                        pass
                except:
                    pass

            # Check for duplicates
            if any(r['href'] == href for r in results):
                return

            results.append({
                'title': title,
                'body': desc,
                'href': href,
                'date': date_obj,
                'date_str': date_str
            })
        except:
            pass

class FallbackSystem:
    def __init__(self):
        self.yahoo = YahooSearch()
        self.bing_news = BingNews()

    def get_answer(self, question):
        """Get answer to a question using multi-strategy approach."""
        question_lower = question.lower().strip()
        
        # STRATEGY 1: Try Wikipedia first for "who is" / "what is" questions
        if any(q in question_lower for q in ['who is', 'who was', 'what is', 'what was']):
            try:
                import wikipedia
                wikipedia.set_lang("en")
                
                # Clean query
                search_term = question
                for prefix in ['who is ', 'who was ', 'what is ', 'what was ', 'who are ', 'what are ']:
                    if question_lower.startswith(prefix):
                        search_term = question[len(prefix):].strip()
                        break
                
                # Try Wikipedia
                try:
                    page = wikipedia.page(search_term, auto_suggest=True)
                    summary = page.summary[:800]  # Get more context
                    return f"{summary}\n\nSource: {page.url}", "wikipedia"
                except wikipedia.DisambiguationError as e:
                    # Multiple options - get the first one
                    if e.options:
                        page = wikipedia.page(e.options[0])
                        summary = page.summary[:800]
                        return f"{summary}\n\nSource: {page.url}", "wikipedia"
                except:
                    pass  # Fall through to web search
            except:
                pass
        
        # STRATEGY 2: Web search fallback
        results = self.get_search_context(question, num_results=3)
        if results:
            # Build a formatted answer from top results
            answer = ""
            for i, result in enumerate(results[:3], 1):
                body = result.get('body', '').strip()
                title = result.get('title', '').strip()
                href = result.get('href', '').strip()
                
                if body:
                    # If we have a description, use it
                    if i == 1:
                        answer += f"{body}\n\nSource: {href}"
                    break
                elif title:
                    # If no description but we have title, list it
                    if i == 1:
                        answer += f"Here's what I found, ma'am:\n\n"
                    answer += f"{i}. {title}\n   {href}\n\n"
            
            if answer:
                return answer.strip(), "yahoo"
        return None, None

    def get_youtube_play_url(self, query):
        # Construct a search URL
        search_url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
        return search_url, f"Searching YouTube for {query}"

    def get_search_context(self, query, num_results=10):
        """
        Retrieves multiple search results to provide context for AI.
        """
        results = []
        
        # Strategy 1: News Search (if query implies news)
        if "news" in query.lower() or "latest" in query.lower() or "recent" in query.lower():
            results = self.bing_news.search(query, num_results)
        
        # Strategy 2: Yahoo Search (if no news results or not a news query)
        if not results:
            results = self.yahoo.search(query, num_results)
        
        # Strategy 2.5: Query rewriting if no results
        # Handle patterns like "who is hero in X" → try "who is X" or just "X"
        if not results:
            # Pattern: "who is X in Y" → try "who is Y" or "Y"
            if query.lower().startswith("who is ") and " in " in query.lower():
                parts = query.lower().split(" in ", 1)
                if len(parts) == 2:
                    # Try "who is Y"
                    alt_query = f"who is {parts[1]}"
                    results = self.yahoo.search(alt_query, num_results)
                    
                    # If still no results, try just "Y"
                    if not results:
                        results = self.yahoo.search(parts[1], num_results)
        
        # Strategy 3: Wikipedia for "who/what is" if Yahoo fails or for specific entities
        # We append Wikipedia result to the top if relevant
        if "who is" in query.lower() or "what is" in query.lower():
            try:
                import wikipedia
                wikipedia.set_lang("en")
                # Clean query
                search_term = query
                for prefix in ['who is ', 'who was ', 'what is ', 'what was ']:
                    if search_term.lower().startswith(prefix):
                        search_term = search_term.lower().replace(prefix, "").strip()
                        break
                
                # For "X in Y" patterns, try just Y first
                if " in " in search_term:
                    search_term = search_term.split(" in ", 1)[1]
                
                try:
                    page = wikipedia.page(search_term, auto_suggest=True)
                    # Insert at top
                    results.insert(0, {
                        'title': page.title,
                        'body': page.summary[:500],
                        'href': page.url,
                        'date': datetime.now(), # Assume current
                        'date_str': "Wikipedia"
                    })
                except:
                    pass
            except:
                pass
        
        return results

def get_fallback():
    return FallbackSystem()

