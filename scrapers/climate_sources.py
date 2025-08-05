"""
Specialized scrapers for climate tech funding news sources
"""
import requests
from bs4 import BeautifulSoup
from typing import List, Dict
import time

def scrape_greenbiz_funding(max_articles: int = 5) -> List[Dict[str, str]]:
    """Scrape climate funding news from GreenBiz"""
    url = "https://www.greenbiz.com/collections/funding"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        
        articles = []
        selectors = [
            "h3 a", "h2 a", ".article-title a", ".headline a"
        ]
        
        for selector in selectors:
            links = soup.select(selector)
            if links:
                for link in links[:max_articles]:
                    title = link.get_text(strip=True)
                    href = link.get('href')
                    if title and href and 'funding' in title.lower():
                        if href.startswith('/'):
                            href = f"https://www.greenbiz.com{href}"
                        articles.append({"title": title, "url": href})
                break
        
        time.sleep(0.5)
        return articles[:max_articles]
        
    except Exception as e:
        print(f"Error scraping GreenBiz: {e}")
        return []

def scrape_cleantech_group(max_articles: int = 5) -> List[Dict[str, str]]:
    """Scrape from Cleantech Group insights"""
    url = "https://www.cleantech.com/insights/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        
        articles = []
        selectors = [
            ".post-title a", "h2 a", ".entry-title a"
        ]
        
        for selector in selectors:
            links = soup.select(selector)
            if links:
                for link in links[:max_articles]:
                    title = link.get_text(strip=True)
                    href = link.get('href')
                    if title and href:
                        if href.startswith('/'):
                            href = f"https://www.cleantech.com{href}"
                        articles.append({"title": title, "url": href})
                break
        
        time.sleep(0.5)
        return articles[:max_articles]
        
    except Exception as e:
        print(f"Error scraping Cleantech Group: {e}")
        return []

def scrape_climate_tech_vc(max_articles: int = 5) -> List[Dict[str, str]]:
    """Scrape from Climate Tech VC blog"""
    url = "https://www.climatetechvc.com/blog"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        
        articles = []
        selectors = [
            ".blog-item-title a", "h2 a", ".entry-title a"
        ]
        
        for selector in selectors:
            links = soup.select(selector)
            if links:
                for link in links[:max_articles]:
                    title = link.get_text(strip=True)
                    href = link.get('href')
                    if title and href:
                        if not href.startswith('http'):
                            href = f"https://www.climatetechvc.com{href}"
                        articles.append({"title": title, "url": href})
                break
        
        time.sleep(0.5)
        return articles[:max_articles]
        
    except Exception as e:
        print(f"Error scraping Climate Tech VC: {e}")
        return []

def get_all_climate_sources(max_per_source: int = 3) -> List[Dict[str, str]]:
    """Get articles from all climate tech sources"""
    all_articles = []
    
    sources = [
        ("TechCrunch Climate", scrape_techcrunch_climate),
        ("GreenBiz Funding", scrape_greenbiz_funding),
        ("Cleantech Group", scrape_cleantech_group),
        ("Climate Tech VC", scrape_climate_tech_vc)
    ]
    
    for source_name, scraper_func in sources:
        try:
            if scraper_func.__name__ == 'scrape_techcrunch_climate':
                from .techcrunch_climate import scrape_techcrunch_climate
                articles = scrape_techcrunch_climate(max_per_source)
            else:
                articles = scraper_func(max_per_source)
            
            for article in articles:
                article['source'] = source_name
            all_articles.extend(articles)
            
        except Exception as e:
            print(f"Error with {source_name}: {e}")
            continue
    
    return all_articles