import requests
from bs4 import BeautifulSoup
from typing import List, Dict
import time

def scrape_techcrunch_climate(max_articles: int = 5) -> List[Dict[str, str]]:
    """
    Scrape climate-focused articles from TechCrunch's climate tag page
    
    Args:
        max_articles: Maximum number of articles to scrape
        
    Returns:
        List of dictionaries containing article title and URL
    """
    url = "https://techcrunch.com/tag/climate/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        # Try multiple selectors for TechCrunch article links
        selectors = [
            "a.post-block__title__link",
            "h2.post-block__title a",
            ".post-block__title a",
            "h2 a[href*='/2024/']",
            "h2 a[href*='/2025/']"
        ]
        
        articles = []
        for selector in selectors:
            articles = soup.select(selector)
            if articles:
                break
        
        results = []
        for article in articles[:max_articles]:
            try:
                title = article.get_text(strip=True)
                link = article.get('href')
                
                # Ensure we have valid data
                if title and link:
                    # Make sure link is absolute
                    if link.startswith('/'):
                        link = f"https://techcrunch.com{link}"
                    
                    results.append({
                        "title": title,
                        "url": link
                    })
            except Exception as e:
                continue
        
        # Add small delay to be respectful
        time.sleep(0.5)
        return results
        
    except requests.RequestException as e:
        print(f"Error scraping TechCrunch climate articles: {e}")
        return []
    except Exception as e:
        print(f"Unexpected error: {e}")
        return []