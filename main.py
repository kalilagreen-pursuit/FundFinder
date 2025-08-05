import streamlit as st
import requests
from bs4 import BeautifulSoup
import spacy
import time
from typing import List, Dict, Optional, Any
from urllib.parse import urljoin, urlparse
import re
import sqlite3
from datetime import datetime
import pandas as pd
import plotly.express as px
import json
import os
from scrapers.techcrunch_climate import scrape_techcrunch_climate
from scrapers.climate_sources import get_all_climate_sources, scrape_greenbiz_funding, scrape_cleantech_group

# Load climate VC list
def load_climate_vcs():
    """Load known climate VC partners from JSON file"""
    try:
        with open("climate_vcs.json", "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return []

CLIMATE_VCS = load_climate_vcs()

def is_climate_vc(investors_str: str) -> bool:
    """Check if any climate VC appears in the investors string"""
    if not investors_str or not CLIMATE_VCS:
        return False
    investors_lower = investors_str.lower()
    return any(vc.lower() in investors_lower for vc in CLIMATE_VCS)

def is_climate_tech(summary: str, investors: str = None) -> bool:
    """Check if a company/funding event is related to climate tech based on summary text and investors."""
    # First check if backed by known climate VCs
    if investors and is_climate_vc(investors):
        return True
    
    # Then check summary for climate keywords
    keywords = [
        "climate", "carbon", "sustainability", "renewable",
        "emissions", "greenhouse", "solar", "wind", "cleantech",
        "energy storage", "net zero", "geothermal", "bioenergy",
        "electric vehicle", "ev", "battery", "hydrogen", "decarbonization",
        "green energy", "clean technology", "environmental", "eco-friendly"
    ]
    if not summary:
        return False
    summary_lower = summary.lower()
    return any(kw in summary_lower for kw in keywords)

# Load spaCy model
@st.cache_resource
def load_spacy_model():
    """Load and cache the spaCy English model"""
    try:
        nlp = spacy.load("en_core_web_sm")
        return nlp
    except OSError:
        st.error("spaCy English model not found. Please install it with: python -m spacy download en_core_web_sm")
        st.stop()

def get_article_links(url: str, max_links: int = 10) -> List[str]:
    """
    Extract article links from a tech news category page
    
    Args:
        url: The URL of the category page to scrape
        max_links: Maximum number of links to return
    
    Returns:
        List of article URLs
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Generic selectors for common article link patterns
        link_selectors = [
            'a[href*="/article/"]',
            'a[href*="/news/"]',
            'a[href*="/story/"]',
            'a[href*="/post/"]',
            'article a',
            '.article-link',
            '.news-link',
            'h1 a, h2 a, h3 a',
            'a[href*="funding"]',
            'a[href*="investment"]',
            'a[href*="startup"]'
        ]
        
        article_links = set()
        base_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        
        for selector in link_selectors:
            links = soup.select(selector)
            for link in links:
                href = link.get('href')
                if href and isinstance(href, str):
                    # Convert relative URLs to absolute
                    if href.startswith('/'):
                        full_url = base_url + href
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = urljoin(url, href)
                    
                    # Filter for relevant funding/tech news
                    text = link.get_text().lower()
                    if any(keyword in text or keyword in href.lower() for keyword in 
                          ['funding', 'investment', 'startup', 'tech', 'raise', 'round', 'venture']):
                        article_links.add(full_url)
                    
                    if len(article_links) >= max_links:
                        break
            
            if len(article_links) >= max_links:
                break
        
        return list(article_links)[:max_links]
        
    except requests.exceptions.RequestException as e:
        st.error(f"Error fetching article links from {url}: {str(e)}")
        return []
    except Exception as e:
        st.error(f"Unexpected error while parsing article links: {str(e)}")
        return []

def get_article_content(url: str) -> Optional[Dict[str, str]]:
    """
    Extract title and body content from an individual article
    
    Args:
        url: The URL of the article to scrape
    
    Returns:
        Dictionary with keys 'title', 'body', 'url' or None if failed
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extract title
        title = None
        title_selectors = ['h1', 'title', '.article-title', '.post-title', '[class*="title"]']
        for selector in title_selectors:
            title_elem = soup.select_one(selector)
            if title_elem:
                title = title_elem.get_text().strip()
                break
        
        if not title:
            title = "No title found"
        
        # Extract body content
        body = ""
        
        # Remove unwanted elements
        for unwanted in soup(['script', 'style', 'nav', 'header', 'footer', 'aside']):
            unwanted.decompose()
        
        # Try multiple selectors for article body
        body_selectors = [
            'article',
            '.article-content',
            '.post-content',
            '.entry-content',
            '[class*="content"]',
            'main',
            '.story-body',
            'p'
        ]
        
        for selector in body_selectors:
            elements = soup.select(selector)
            if elements:
                if selector == 'p':
                    # For paragraph tags, get all text
                    paragraphs = [p.get_text().strip() for p in elements if p.get_text().strip()]
                    body = '\n\n'.join(paragraphs[:10])  # Limit to first 10 paragraphs
                else:
                    # For container elements, get the first one with substantial content
                    for elem in elements:
                        text = elem.get_text().strip()
                        if len(text) > 100:  # Ensure substantial content
                            body = text
                            break
                
                if body:
                    break
        
        # Clean up the body text
        body = re.sub(r'\s+', ' ', body).strip()
        
        if not body:
            body = "No content found"
        
        return {
            'title': title,
            'body': body[:2000],  # Limit body length
            'url': url
        }
        
    except requests.exceptions.RequestException as e:
        st.error(f"Error fetching article content from {url}: {str(e)}")
        return None
    except Exception as e:
        st.error(f"Unexpected error while parsing article content: {str(e)}")
        return None

def process_text_with_spacy(text: str, nlp) -> Dict[str, any]:
    """
    Process text using spaCy to extract entities, sentiment, and key information
    
    Args:
        text: Text to process
        nlp: spaCy language model
    
    Returns:
        Dictionary with processed information
    """
    doc = nlp(text)
    
    # Extract named entities
    entities = {}
    for ent in doc.ents:
        if ent.label_ not in entities:
            entities[ent.label_] = []
        entities[ent.label_].append(ent.text)
    
    # Extract key phrases (noun phrases)
    noun_phrases = [chunk.text for chunk in doc.noun_chunks if len(chunk.text.split()) > 1]
    
    # Find funding-related keywords
    funding_keywords = []
    funding_terms = ['funding', 'investment', 'raised', 'round', 'venture', 'capital', 
                    'million', 'billion', 'startup', 'series', 'seed', 'ipo']
    
    for token in doc:
        if token.text.lower() in funding_terms:
            funding_keywords.append(token.text)
    
    return {
        'entities': entities,
        'noun_phrases': noun_phrases[:10],  # Top 10 noun phrases
        'funding_keywords': list(set(funding_keywords)),
        'sentence_count': len(list(doc.sents))
    }

def process_article_text(article: Dict[str, str]) -> Dict[str, str]:
    """
    Process article text using spaCy and regex to extract structured funding data
    
    Args:
        article: Dictionary with keys 'title', 'body', 'url'
    
    Returns:
        Dictionary with structured funding information
    """
    nlp = load_spacy_model()
    
    # Combine title and body for analysis
    full_text = f"{article.get('title', '')} {article.get('body', '')}"
    doc = nlp(full_text)
    
    # Initialize result dictionary
    result = {
        'startup_name': '',
        'investors': '',
        'funding_amount': '',
        'funding_stage': '',
        'geography': '',
        'summary': '',
        'source_url': article.get('url', ''),
        'date_published': ''
    }
    
    # Extract entities
    organizations = []
    locations = []
    money_entities = []
    
    for ent in doc.ents:
        if ent.label_ == 'ORG':
            organizations.append(ent.text)
        elif ent.label_ in ['GPE', 'LOC']:  # Geographic and location entities
            locations.append(ent.text)
        elif ent.label_ == 'MONEY':
            money_entities.append(ent.text)
    
    # Use regex to find funding amounts
    funding_patterns = [
        r'\$(\d+(?:\.\d+)?)\s*(?:million|M|mil)\b',
        r'\$(\d+(?:\.\d+)?)\s*(?:billion|B|bil)\b',
        r'\$(\d+(?:,\d{3})*(?:\.\d+)?)\b',
        r'(\d+(?:\.\d+)?)\s*(?:million|M|mil)\s*(?:dollars?)?',
        r'(\d+(?:\.\d+)?)\s*(?:billion|B|bil)\s*(?:dollars?)?'
    ]
    
    funding_amounts = []
    for pattern in funding_patterns:
        matches = re.findall(pattern, full_text, re.IGNORECASE)
        funding_amounts.extend(matches)
    
    # Extract funding stages
    stage_patterns = [
        r'\b(seed|series\s*[a-z]|pre-seed|pre-series|series\s*\d+|round\s*[a-z])\b',
        r'\b(ipo|initial\s*public\s*offering)\b',
        r'\b(angel|venture|growth|mezzanine)\s*(?:round|funding|investment)?\b'
    ]
    
    funding_stages = []
    for pattern in stage_patterns:
        matches = re.findall(pattern, full_text, re.IGNORECASE)
        funding_stages.extend([match if isinstance(match, str) else match[0] for match in matches])
    
    # Identify startup name (usually first organization mentioned or in title)
    title_orgs = []
    title_doc = nlp(article.get('title', ''))
    for ent in title_doc.ents:
        if ent.label_ == 'ORG':
            title_orgs.append(ent.text)
    
    startup_name = title_orgs[0] if title_orgs else (organizations[0] if organizations else '')
    
    # Filter investors (organizations that are not the startup)
    investors = [org for org in organizations if org != startup_name]
    
    # Extract dates
    date_patterns = [
        r'\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b',
        r'\b(\w+\s+\d{1,2},?\s+\d{4})\b',
        r'\b(\d{4}-\d{2}-\d{2})\b'
    ]
    
    dates = []
    for pattern in date_patterns:
        matches = re.findall(pattern, full_text)
        dates.extend(matches)
    
    # Create summary (first 200 characters of body)
    summary = article.get('body', '')[:200] + '...' if len(article.get('body', '')) > 200 else article.get('body', '')
    
    # Populate result dictionary
    result['startup_name'] = startup_name
    result['investors'] = ', '.join(investors[:3])  # Top 3 investors
    result['funding_amount'] = funding_amounts[0] if funding_amounts else (money_entities[0] if money_entities else '')
    result['funding_stage'] = funding_stages[0] if funding_stages else ''
    result['geography'] = ', '.join(locations[:2])  # Top 2 locations
    result['summary'] = summary
    result['date_published'] = dates[0] if dates else ''
    
    return result

def setup_database():
    """
    Create SQLite database and funding_events table if they don't exist
    """
    try:
        conn = sqlite3.connect('climate_funding.db')
        cursor = conn.cursor()
        
        # Create funding_events table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS funding_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                startup_name TEXT NOT NULL,
                investors TEXT,
                funding_amount REAL,
                funding_stage TEXT,
                geography TEXT,
                summary TEXT,
                source_url TEXT UNIQUE,
                date_published TEXT,
                date_scraped TEXT
            )
        ''')
        
        conn.commit()
        conn.close()
        return True
        
    except sqlite3.Error as e:
        st.error(f"Database setup error: {str(e)}")
        return False

def insert_funding_event(event: Dict[str, Any]) -> bool:
    """
    Insert a funding event into the database, handling duplicates gracefully
    
    Args:
        event: Dictionary containing funding event data
        
    Returns:
        bool: True if inserted successfully, False if duplicate or error
    """
    try:
        conn = sqlite3.connect('climate_funding.db')
        cursor = conn.cursor()
        
        # Convert funding_amount to float if it's a string with numbers
        funding_amount = None
        if event.get('funding_amount'):
            amount_str = str(event['funding_amount'])
            # Extract numeric value from strings like "$15M", "2.5 billion"
            amount_match = re.search(r'(\d+(?:\.\d+)?)', amount_str.replace(',', ''))
            if amount_match:
                funding_amount = float(amount_match.group(1))
                # Convert millions/billions to actual numbers
                if 'million' in amount_str.lower() or 'm' in amount_str.lower():
                    funding_amount *= 1000000
                elif 'billion' in amount_str.lower() or 'b' in amount_str.lower():
                    funding_amount *= 1000000000
        
        # Prepare data for insertion
        data = (
            event.get('startup_name', ''),
            event.get('investors', ''),
            funding_amount,
            event.get('funding_stage', ''),
            event.get('geography', ''),
            event.get('summary', ''),
            event.get('source_url', ''),
            event.get('date_published', ''),
            datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        )
        
        # Insert with duplicate handling
        cursor.execute('''
            INSERT OR IGNORE INTO funding_events 
            (startup_name, investors, funding_amount, funding_stage, geography, 
             summary, source_url, date_published, date_scraped)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', data)
        
        # Check if row was actually inserted
        rows_affected = cursor.rowcount
        conn.commit()
        conn.close()
        
        return rows_affected > 0
        
    except sqlite3.Error as e:
        st.error(f"Database insertion error: {str(e)}")
        return False

def get_stored_funding_events() -> List[Dict[str, Any]]:
    """
    Retrieve all funding events from the database
    
    Returns:
        List of funding event dictionaries
    """
    try:
        conn = sqlite3.connect('climate_funding.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, startup_name, investors, funding_amount, funding_stage,
                   geography, summary, source_url, date_published, date_scraped
            FROM funding_events
            ORDER BY date_scraped DESC
        ''')
        
        rows = cursor.fetchall()
        conn.close()
        
        # Convert to list of dictionaries
        events = []
        for row in rows:
            events.append({
                'id': row[0],
                'startup_name': row[1],
                'investors': row[2],
                'funding_amount': row[3],
                'funding_stage': row[4],
                'geography': row[5],
                'summary': row[6],
                'source_url': row[7],
                'date_published': row[8],
                'date_scraped': row[9]
            })
        
        return events
        
    except sqlite3.Error as e:
        st.error(f"Database retrieval error: {str(e)}")
        return []

def get_funding_events(climate_only: bool = False) -> pd.DataFrame:
    """
    Fetch all funding events from the database and return as pandas DataFrame
    
    Args:
        climate_only: If True, filter only climate tech related companies
    
    Returns:
        DataFrame with funding events (filtered by climate tech if requested)
    """
    try:
        conn = sqlite3.connect('climate_funding.db')
        
        # Query all funding events
        query = '''
            SELECT id, startup_name, investors, funding_amount, funding_stage,
                   geography, summary, source_url, date_published, date_scraped
            FROM funding_events
            ORDER BY date_scraped DESC
        '''
        
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        # Convert date columns to datetime
        if not df.empty:
            df['date_scraped'] = pd.to_datetime(df['date_scraped'], errors='coerce')
            df['date_published'] = pd.to_datetime(df['date_published'], errors='coerce')
            
            # Add climate tech classification using both summary and investors
            df['is_climate_tech'] = df.apply(lambda row: is_climate_tech(row['summary'], row['investors']), axis=1)
            
            # Filter for climate tech if requested
            if climate_only:
                df = df[df['is_climate_tech']]
            
            # Clean up funding amounts for better display
            df['funding_display'] = df['funding_amount'].apply(
                lambda x: f"${x/1000000:.1f}M" if pd.notna(x) and x >= 1000000 else 
                         f"${x/1000:.0f}K" if pd.notna(x) and x >= 1000 else 
                         f"${x:.0f}" if pd.notna(x) else "N/A"
            )
        
        return df
        
    except sqlite3.Error as e:
        st.error(f"Database error: {str(e)}")
        return pd.DataFrame()
    except Exception as e:
        st.error(f"Error creating DataFrame: {str(e)}")
        return pd.DataFrame()

def scrape_funding_news(url: str, max_articles: int = 5) -> List[Dict[str, any]]:
    """
    Main function to scrape funding news from a tech news site
    
    Args:
        url: URL of the news site or category page
        max_articles: Maximum number of articles to scrape
    
    Returns:
        List of dictionaries containing article data with analysis
    """
    nlp = load_spacy_model()
    
    # Get article links
    with st.spinner("Fetching article links..."):
        article_links = get_article_links(url, max_articles)
    
    if not article_links:
        st.warning("No article links found. The site structure might not be supported.")
        return []
    
    st.success(f"Found {len(article_links)} article links")
    
    # Scrape individual articles
    articles = []
    progress_bar = st.progress(0)
    
    for i, link in enumerate(article_links):
        progress_bar.progress((i + 1) / len(article_links))
        
        with st.spinner(f"Scraping article {i+1}/{len(article_links)}..."):
            article_data = get_article_content(link)
            
            if article_data:
                # Process text with spaCy for basic analysis
                text_analysis = process_text_with_spacy(
                    f"{article_data['title']} {article_data['body']}", nlp
                )
                article_data['analysis'] = text_analysis
                
                # Process article for structured funding data
                structured_data = process_article_text(article_data)
                article_data['structured'] = structured_data
                
                # Save to database
                if insert_funding_event(structured_data):
                    st.success(f"✅ Saved {structured_data.get('startup_name', 'Unknown')} to database")
                else:
                    st.info(f"ℹ️ {structured_data.get('startup_name', 'Unknown')} already exists in database")
                
                articles.append(article_data)
            
            # Add delay to be respectful to the server
            time.sleep(1)
    
    progress_bar.empty()
    return articles

def process_climate_articles(articles: List[Dict]) -> int:
    """Process a list of climate articles and save to database"""
    processed_count = 0
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    for i, article in enumerate(articles):
        try:
            status_text.text(f"Processing article {i+1}/{len(articles)}: {article.get('title', 'Unknown')[:50]}...")
            progress_bar.progress((i + 1) / len(articles))
            
            content = scrape_article_content(article['url'])
            if content:
                analysis = analyze_with_spacy(content)
                structured = extract_structured_data(analysis, article['url'])
                
                # Save to database
                saved = save_funding_event(structured)
                if saved:
                    processed_count += 1
                    st.success(f"✅ Saved: {structured.get('startup_name', 'Unknown Company')}")
                else:
                    st.info(f"ℹ️ Duplicate or failed to save: {structured.get('startup_name', 'Unknown Company')}")
        except Exception as e:
            st.warning(f"⚠️ Error processing {article.get('title', 'article')}: {str(e)[:100]}")
            continue
    
    progress_bar.empty()
    status_text.empty()
    return processed_count

def main():
    """Main Streamlit application"""
    st.set_page_config(
        page_title="Tech Funding News Scraper",
        page_icon="📰",
        layout="wide"
    )
    
    st.title("📰 Tech Funding News Scraper")
    st.markdown("Scrape and analyze tech funding news with spaCy text processing and SQLite database storage")
    
    # Initialize database
    setup_database()
    
    # Create main tabs for different views
    tab1, tab2 = st.tabs(["🚀 Scrape New Articles", "📊 View Database"])
    
    with tab1:
        # URL input
        st.subheader("Scrape New Funding Articles")
        
        # Climate-focused news sources
        st.info("📢 **FundFinder now focuses exclusively on climate tech funding sources for better accuracy**")
        
        climate_sources = {
            "TechCrunch Climate": "https://techcrunch.com/tag/climate/",
            "GreenBiz Funding": "https://www.greenbiz.com/collections/funding", 
            "Climate Insider": "https://climateinsider.com/",
            "Cleantech Group": "https://www.cleantech.com/insights/",
            "Custom Climate URL": "custom"
        }
        
        col1, col2 = st.columns([3, 1])
        
        with col1:
            selected_source = st.selectbox(
                "Choose a climate tech funding source:",
                options=list(climate_sources.keys()),
                index=0
            )
            
            if selected_source == "Custom Climate URL":
                url = st.text_input("Enter climate tech news URL:", placeholder="https://example.com/climate-funding")
            else:
                url = climate_sources[selected_source]
                st.markdown(f"**Source:** {url}")
        
        with col2:
            max_articles = st.slider("Max articles:", 1, 10, 5, key="climate_max_articles")
        
        # Enhanced climate scraping section
        st.markdown("---")
        st.subheader("🌍 Multi-Source Climate Tech Scraping")
        
        col1, col2, col3 = st.columns([2, 1, 1])
        with col1:
            st.markdown("Scrape from **all specialized climate tech sources** simultaneously")
        with col2:
            multi_source_button = st.button("🔥 Scrape All Sources", type="primary")
        with col3:
            single_source_button = st.button("📰 Scrape Selected", type="secondary")
        
        # Handle multi-source climate scraping
        if multi_source_button:
            with st.spinner("Scraping from all climate tech sources..."):
                all_articles = get_all_climate_sources(max_per_source=3)
                if all_articles:
                    st.success(f"Found {len(all_articles)} climate tech articles from {len(set(a.get('source', 'Unknown') for a in all_articles))} sources!")
                    
                    # Group articles by source
                    sources = {}
                    for article in all_articles:
                        source = article.get('source', 'Unknown')
                        if source not in sources:
                            sources[source] = []
                        sources[source].append(article)
                    
                    # Display preview grouped by source
                    with st.expander("📰 Preview Climate Articles by Source", expanded=True):
                        for source, articles in sources.items():
                            st.markdown(f"**{source}** ({len(articles)} articles)")
                            for i, article in enumerate(articles, 1):
                                st.markdown(f"  {i}. [{article['title'][:80]}...]({article['url']})")
                            st.markdown("")
                    
                    # Process all climate articles
                    if st.button("⚡ Process All Climate Articles", key="process_all_climate"):
                        with st.spinner("Processing climate articles with NLP..."):
                            process_climate_articles(all_articles)
                else:
                    st.warning("No climate articles found from any source. Please try again later.")
        
        # Handle single source scraping
        elif single_source_button:
            if not url or url == "custom":
                st.error("Please select a valid climate tech funding source")
            else:
                with st.spinner(f"Scraping from {selected_source}..."):
                    if selected_source == "TechCrunch Climate":
                        articles = scrape_techcrunch_climate(max_articles)
                    elif selected_source == "GreenBiz Funding":
                        articles = scrape_greenbiz_funding(max_articles)
                    elif selected_source == "Cleantech Group":
                        articles = scrape_cleantech_group(max_articles)
                    else:
                        # Use general scraper for custom URLs
                        articles = scrape_funding_news(url, max_articles)
                    
                    if articles:
                        st.success(f"Found {len(articles)} articles from {selected_source}!")
                        
                        # Display preview
                        with st.expander("📰 Preview Articles", expanded=True):
                            for i, article in enumerate(articles, 1):
                                title = article.get('title', article.get('structured', {}).get('startup_name', 'Unknown'))
                                url_link = article.get('url', article.get('structured', {}).get('source_url', '#'))
                                st.markdown(f"**{i}.** [{title[:80]}...]({url_link})")
                        
                        # Process articles
                        if st.button("⚡ Process Articles", key="process_single"):
                            with st.spinner("Processing articles with NLP..."):
                                if isinstance(articles[0], dict) and 'structured' in articles[0]:
                                    # Already processed articles
                                    processed_count = 0
                                    for article in articles:
                                        saved = save_funding_event(article['structured'])
                                        if saved:
                                            processed_count += 1
                                else:
                                    # Raw articles need processing
                                    processed_count = process_climate_articles(articles)
                                
                                if processed_count > 0:
                                    st.success(f"Successfully processed {processed_count} articles!")
                                    st.balloons()
                                else:
                                    st.warning("No new articles were saved (may be duplicates)")
                    else:
                        st.warning(f"No articles found from {selected_source}. Please try again later.")
        
        st.markdown("---")
        
        col1, col2 = st.columns([3, 1])
        
        with col1:
            # Legacy section - keeping for backward compatibility
            st.info("⚠️ General tech news sources moved to climate-focused sources above for better accuracy")
            selected_url = st.selectbox(
                "Legacy sources (discouraged):",
                options=["Use Climate Sources Above", "https://techcrunch.com/category/startups/"],
                index=0,
                disabled=True
            )
            
            if selected_url == "Custom URL":
                url = st.text_input("Enter custom URL:", placeholder="https://example.com/tech-news")
            else:
                url = selected_url
        
        with col2:
            max_articles = st.slider("Max articles:", 1, 10, 5, key="legacy_max_articles")
        
        # Legacy pipeline options (deprecated)
        with st.expander("🔧 Legacy Pipeline (Use Climate Sources Above Instead)", expanded=False):
            col1, col2 = st.columns([1, 1])
            with col1:
                scrape_button = st.button("🚀 Start Scraping (Legacy)", type="secondary", disabled=True)
            with col2:
                pipeline_button = st.button("⚡ Run Pipeline (Legacy)", help="Deprecated - use climate sources above", disabled=True)
        
        # Main content area
        if scrape_button:
            if not url:
                st.error("Please enter a URL to scrape")
            else:
                try:
                    articles = scrape_funding_news(url, max_articles)
                    
                    if articles:
                        st.success(f"Successfully scraped {len(articles)} articles!")
                        
                        # Display articles
                        for i, article in enumerate(articles, 1):
                            structured = article.get('structured', {})
                            startup_name = structured.get('startup_name', 'Unknown')
                            funding_amount = structured.get('funding_amount', 'N/A')
                            
                            with st.expander(f"🚀 {startup_name} - {funding_amount}"):
                                # Create tabs for different views
                                tab1, tab2, tab3 = st.tabs(["📊 Funding Details", "📄 Article Content", "🔍 NLP Analysis"])
                                
                                with tab1:
                                    st.subheader("Structured Funding Information")
                                    
                                    col1, col2 = st.columns(2)
                                    with col1:
                                        st.metric("Startup Name", structured.get('startup_name', 'Not identified'))
                                        st.metric("Funding Amount", structured.get('funding_amount', 'Not specified'))
                                        st.metric("Funding Stage", structured.get('funding_stage', 'Not specified'))
                                        
                                    with col2:
                                        st.metric("Geography", structured.get('geography', 'Not specified'))
                                        st.metric("Date Published", structured.get('date_published', 'Not found'))
                                        
                                    if structured.get('investors'):
                                        st.write("**Investors:**")
                                        st.write(structured['investors'])
                                    
                                    if structured.get('summary'):
                                        st.write("**Summary:**")
                                        st.write(structured['summary'])
                                        
                                    st.write(f"**Source:** {structured.get('source_url', article['url'])}")
                                
                                with tab2:
                                    st.subheader("Original Article")
                                    st.write(f"**Title:** {article['title']}")
                                    st.write(f"**URL:** {article['url']}")
                                    st.write("**Content:**")
                                    st.write(article['body'])
                                
                                with tab3:
                                    st.subheader("NLP Analysis")
                                    analysis = article['analysis']
                                    
                                    col1, col2 = st.columns(2)
                                    with col1:
                                        if analysis['funding_keywords']:
                                            st.write("**Funding Keywords:**")
                                            st.write(", ".join(analysis['funding_keywords']))
                                        
                                        if analysis['entities'].get('ORG'):
                                            st.write("**Organizations:**")
                                            st.write(", ".join(analysis['entities']['ORG'][:5]))
                                        
                                        if analysis['entities'].get('MONEY'):
                                            st.write("**Money Mentions:**")
                                            st.write(", ".join(analysis['entities']['MONEY'][:3]))
                                    
                                    with col2:
                                        if analysis['noun_phrases']:
                                            st.write("**Key Phrases:**")
                                            st.write(", ".join(analysis['noun_phrases'][:5]))
                                        
                                        st.write(f"**Sentences:** {analysis['sentence_count']}")
                                        
                                        if analysis['entities'].get('PERSON'):
                                            st.write("**People:**")
                                            st.write(", ".join(analysis['entities']['PERSON'][:3]))
                    else:
                        st.warning("No articles were successfully scraped. Please try a different URL or check your internet connection.")
                        
                except Exception as e:
                    st.error(f"An error occurred: {str(e)}")
        
        elif pipeline_button:
            if not url:
                st.error("Please enter a URL to scrape")
            else:
                # Run the pipeline with progress feedback
                with st.spinner("Running complete pipeline..."):
                    success = run_pipeline(url, max_articles)
                    if success:
                        st.success("Pipeline completed successfully! Check the Database tab to see results.")
                        st.balloons()
                    else:
                        st.error("Pipeline failed. Please check the logs for details.")
    
    with tab2:
        # Custom CSS for card styling
        st.markdown("""
        <style>
        .funding-card {
            background: white;
            border: 1px solid #e0e0e0;
            border-left: 6px solid #ffd447;
            padding: 1.5rem;
            margin-bottom: 1rem;
            border-radius: 12px;
            transition: all 0.3s ease;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }
        .funding-card:hover {
            box-shadow: 0 8px 25px rgba(0,0,0,0.12);
            transform: translateY(-2px);
        }
        .card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 1rem;
        }
        .company-name {
            font-size: 1.4rem;
            font-weight: 600;
            color: #0a2c40;
            margin: 0;
        }
        .funding-amount {
            background: #ffd447;
            color: #0a2c40;
            padding: 0.3rem 0.8rem;
            border-radius: 20px;
            font-weight: 600;
            font-size: 0.9rem;
        }
        .card-details {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 0.8rem;
            margin-bottom: 1rem;
        }
        .detail-item {
            color: #666;
            font-size: 0.9rem;
        }
        .detail-label {
            font-weight: 600;
            color: #0a2c40;
        }
        .metrics-container {
            background: linear-gradient(135deg, #ffd447 0%, #ffdb66 100%);
            padding: 2rem;
            border-radius: 12px;
            margin-bottom: 2rem;
            color: #0a2c40;
        }
        .metric-card {
            background: rgba(255,255,255,0.9);
            padding: 1rem;
            border-radius: 8px;
            text-align: center;
        }
        .search-container {
            background: white;
            padding: 1.5rem;
            border-radius: 12px;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }
        </style>
        """, unsafe_allow_html=True)
        
        st.markdown("# 🌍 FundFinder")
        st.markdown("### Discover Climate Tech Funding Opportunities")
        
        # Climate tech market insights
        with st.expander("💡 Climate Tech Market Insights 2025", expanded=False):
            col1, col2 = st.columns(2)
            with col1:
                st.markdown("""
                **🌱 Market Overview:**
                - Climate tech market: $37.5B → $220.3B by 2035 (24.6% CAGR)
                - Q1 2025: Energy leads with $11.1B funding
                - Series B funding down 29% due to "Valley of Death"
                - AI-climate ventures raised $1B+ in first 3 quarters 2024
                """)
            with col2:
                st.markdown("""
                **🎯 Key Sectors:**
                - **Energy**: $11.1B (dominant sector)
                - **Transport**: $5.3B (EV, sustainable mobility)
                - **Circular Economy**: $4.5B (waste, recycling)
                - **Industry**: $3.4B (manufacturing, materials)
                - **Climate Adaptation**: 7.5% of total funding
                """)
        
        st.markdown("---")
        
        # Climate tech filter toggle
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown("")
        with col2:
            climate_only = st.toggle("🌱 Climate Tech Only", value=True, help="Filter to show only climate technology funding")
        
        # Get funding events as DataFrame
        df = get_funding_events(climate_only=climate_only)
        
        if not df.empty:
            # Search and filters in a nice container
            st.markdown('<div class="search-container">', unsafe_allow_html=True)
            
            col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
            
            with col1:
                search_term = st.text_input("🔍 Search Climate Tech Startups...", placeholder="Enter company or investor name", label_visibility="collapsed")
            
            with col2:
                available_stages = df[df['funding_stage'].notna() & (df['funding_stage'] != '')]['funding_stage'].unique()
                selected_stages = st.selectbox("Stage", ["All Stages"] + list(available_stages))
                if selected_stages == "All Stages":
                    selected_stages = available_stages
                else:
                    selected_stages = [selected_stages]
            
            with col3:
                available_geographies = df[df['geography'].notna() & (df['geography'] != '')]['geography'].unique()
                selected_geographies = st.selectbox("Region", ["Global"] + list(available_geographies))
                if selected_geographies == "Global":
                    selected_geographies = available_geographies
                else:
                    selected_geographies = [selected_geographies]
            
            with col4:
                available_investors = set()
                for investors in df['investors'].dropna():
                    available_investors.update([inv.strip() for inv in investors.split(',') if inv.strip()])
                available_investors = sorted(list(available_investors))
                selected_investor = st.selectbox("Investor", ["All Investors"] + available_investors)
            
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Apply filters
            filtered_df = df.copy()
            
            if search_term:
                mask = (
                    filtered_df['startup_name'].str.contains(search_term, case=False, na=False) |
                    filtered_df['investors'].str.contains(search_term, case=False, na=False)
                )
                filtered_df = filtered_df[mask]
            
            if len(selected_stages) > 0 and len(selected_stages) < len(available_stages):
                filtered_df = filtered_df[filtered_df['funding_stage'].isin(selected_stages)]
            
            if len(selected_geographies) > 0 and len(selected_geographies) < len(available_geographies):
                filtered_df = filtered_df[filtered_df['geography'].isin(selected_geographies)]
            
            if selected_investor != "All Investors":
                filtered_df = filtered_df[filtered_df['investors'].str.contains(selected_investor, case=False, na=False)]
            
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Key metrics dashboard with gradient background
            st.markdown('<div class="metrics-container">', unsafe_allow_html=True)
            col1, col2, col3, col4, col5 = st.columns(5)
            
            with col1:
                total_funding = filtered_df[filtered_df['funding_amount'].notna()]['funding_amount'].sum()
                st.markdown(f"""
                <div class="metric-card">
                    <h3 style="margin:0; font-size:1.6rem; font-weight:700;">${total_funding/1000000:.1f}M</h3>
                    <p style="margin:0; font-size:0.8rem; opacity:0.8;">Total Funding</p>
                </div>
                """, unsafe_allow_html=True)
            
            with col2:
                avg_funding = filtered_df[filtered_df['funding_amount'].notna()]['funding_amount'].mean()
                st.markdown(f"""
                <div class="metric-card">
                    <h3 style="margin:0; font-size:1.6rem; font-weight:700;">${avg_funding/1000000:.1f}M</h3>
                    <p style="margin:0; font-size:0.8rem; opacity:0.8;">Average Funding</p>
                </div>
                """ if pd.notna(avg_funding) else """
                <div class="metric-card">
                    <h3 style="margin:0; font-size:1.6rem; font-weight:700;">N/A</h3>
                    <p style="margin:0; font-size:0.8rem; opacity:0.8;">Average Funding</p>
                </div>
                """, unsafe_allow_html=True)
            
            with col3:
                st.markdown(f"""
                <div class="metric-card">
                    <h3 style="margin:0; font-size:1.6rem; font-weight:700;">{len(filtered_df)}</h3>
                    <p style="margin:0; font-size:0.8rem; opacity:0.8;">Total Companies</p>
                </div>
                """, unsafe_allow_html=True)
            
            with col4:
                climate_count = len(filtered_df[filtered_df.get('is_climate_tech', False)])
                st.markdown(f"""
                <div class="metric-card">
                    <h3 style="margin:0; font-size:1.6rem; font-weight:700;">🌱 {climate_count}</h3>
                    <p style="margin:0; font-size:0.8rem; opacity:0.8;">Climate Tech</p>
                </div>
                """, unsafe_allow_html=True)
            
            with col5:
                unique_investors = len(set([inv.strip() for investors in filtered_df['investors'].dropna() 
                                          for inv in investors.split(',') if inv.strip()]))
                st.markdown(f"""
                <div class="metric-card">
                    <h3 style="margin:0; font-size:1.6rem; font-weight:700;">{unique_investors}</h3>
                    <p style="margin:0; font-size:0.8rem; opacity:0.8;">Unique Investors</p>
                </div>
                """, unsafe_allow_html=True)
            
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Funding Events Cards
            st.markdown(f"### 💼 Recent Funding Events ({len(filtered_df)} found)")
            
            # Enhanced legend and climate insights
            st.markdown("""
            <div style="background-color: rgba(255, 212, 71, 0.1); padding: 1rem; border-radius: 8px; margin-bottom: 1rem; font-size: 0.9rem;">
                <strong>Legend:</strong> 🌱 Climate Tech Company • 💚 Climate VC Backed • 📖 Source Article<br>
                <strong>Climate Focus:</strong> Specialized sources for higher accuracy in climate tech identification
            </div>
            """, unsafe_allow_html=True)
            
            # Climate tech categories breakdown
            if not filtered_df.empty:
                climate_companies = filtered_df[filtered_df.get('is_climate_tech', False)]
                if not climate_companies.empty:
                    with st.expander(f"🔍 Climate Tech Analysis ({len(climate_companies)} companies)", expanded=False):
                        col1, col2 = st.columns(2)
                        with col1:
                            st.markdown("**Climate Tech Companies Found:**")
                            for _, company in climate_companies.iterrows():
                                vc_indicator = "💚" if is_climate_vc(company.get('investors', '')) else ""
                                st.markdown(f"• {vc_indicator} **{company['startup_name']}** - {company['funding_display']}")
                        
                        with col2:
                            st.markdown("**Climate VC Activity:**")
                            climate_vc_backed = len(climate_companies[climate_companies.apply(lambda x: is_climate_vc(x.get('investors', '')), axis=1)])
                            climate_funding = climate_companies[climate_companies['funding_amount'].notna()]['funding_amount'].sum()
                            st.metric("Climate VC Backed", f"{climate_vc_backed}/{len(climate_companies)}")
                            st.metric("Total Climate Funding", f"${climate_funding/1000000:.1f}M")
                    
                    st.markdown("---")
            
            # Show cards for each funding event
            for _, row in filtered_df.iterrows():
                funding_amount = f"${row['funding_amount']:.1f}M" if pd.notna(row['funding_amount']) else "Undisclosed"
                investors = row['investors'] if row['investors'] else "Not disclosed"
                stage = row['funding_stage'] if row['funding_stage'] else "Not specified"
                geography = row['geography'] if row['geography'] else "Global"
                date_info = row['date_published'] if row['date_published'] else row['date_scraped'][:10]
                climate_badge = "🌱" if row.get('is_climate_tech', False) else ""
                is_climate_vc_backed = is_climate_vc(row['investors']) if row['investors'] else False
                vc_badge = "💚" if is_climate_vc_backed else ""
                
                st.markdown(f"""
                <div class="funding-card">
                    <div class="card-header">
                        <h2 class="company-name">{climate_badge} {row['startup_name']}</h2>
                        <span class="funding-amount">{funding_amount}</span>
                    </div>
                    <div class="card-details">
                        <div class="detail-item">
                            <span class="detail-label">VC:</span> {vc_badge} {investors}
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">Stage:</span> {stage}
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">Region:</span> {geography}
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">Date:</span> {date_info}
                        </div>
                    </div>
                    {f'<div style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #eee; color: #666; font-size: 0.9rem;">{row["summary"][:150]}...</div>' if row['summary'] else ''}
                    <div style="margin-top: 1rem;">
                        <a href="{row['source_url']}" target="_blank" style="color: #0a2c40; text-decoration: none; font-weight: 600;">📖 Read Full Article</a>
                    </div>
                </div>
                """, unsafe_allow_html=True)
            
            # Optional charts section in expander
            with st.expander("📊 View Analytics Charts", expanded=False):
                col1, col2 = st.columns(2)
                
                with col1:
                    # Funding by stage bar chart
                    if not filtered_df[filtered_df['funding_stage'].notna()].empty:
                        stage_funding = filtered_df.groupby('funding_stage')['funding_amount'].sum().reset_index()
                        stage_funding = stage_funding[stage_funding['funding_amount'] > 0]
                        
                        if not stage_funding.empty:
                            fig_stage = px.bar(
                                stage_funding, 
                                x='funding_stage', 
                                y='funding_amount',
                                title='Total Funding by Stage',
                                labels={'funding_amount': 'Funding Amount ($)', 'funding_stage': 'Funding Stage'},
                                color_discrete_sequence=['#ffd447']
                            )
                            fig_stage.update_layout(yaxis_tickformat='$.0s')
                            st.plotly_chart(fig_stage, use_container_width=True)
                        else:
                            st.info("No funding amounts available for chart")
                    else:
                        st.info("No funding stage data available")
                
                with col2:
                    # Top companies by funding
                    if not filtered_df[filtered_df['funding_amount'].notna()].empty:
                        top_companies = filtered_df.nlargest(10, 'funding_amount')[['startup_name', 'funding_amount']]
                        
                        if not top_companies.empty:
                            fig_companies = px.bar(
                                top_companies, 
                                x='funding_amount', 
                                y='startup_name',
                                orientation='h',
                                title='Top 10 Companies by Funding',
                                labels={'funding_amount': 'Funding Amount ($)', 'startup_name': 'Company'},
                                color_discrete_sequence=['#ffd447']
                            )
                            fig_companies.update_layout(xaxis_tickformat='$.0s')
                            st.plotly_chart(fig_companies, use_container_width=True)
                        else:
                            st.info("No funding data available for chart")
                    else:
                        st.info("No funding amounts available")
        else:
            st.info("No funding events stored yet. Start scraping articles to populate the database!")
    
    # Information section
    st.sidebar.markdown("---")
    st.sidebar.markdown("### About")
    st.sidebar.markdown("""
    This app scrapes tech funding news and uses:
    - spaCy for NLP analysis
    - SQLite for data persistence
    - BeautifulSoup for web scraping
    - Streamlit for the interface
    """)
    
    st.sidebar.markdown("### Database Features")
    st.sidebar.markdown("""
    - Automatic duplicate detection
    - Funding amount extraction
    - Investor identification
    - Geographic location tracking
    - Persistent storage across sessions
    """)

def run_pipeline(url: str = "https://techcrunch.com/category/startups/", max_articles: int = 5):
    """
    Main execution pipeline that orchestrates the entire data processing workflow
    
    Args:
        url: URL to scrape for funding news
        max_articles: Maximum number of articles to process
    """
    print("Starting funding news pipeline...")
    
    # Step 1: Set up the database
    print("Setting up database...")
    if not setup_database():
        print("Failed to setup database. Exiting.")
        return False
    
    # Step 2: Scrape articles from the news site
    print(f"Scraping articles from {url}...")
    articles = scrape_funding_news(url, max_articles)
    
    if not articles:
        print("No articles found. Pipeline completed with no new data.")
        return False
    
    print(f"Found {len(articles)} articles to process")
    
    # Step 3: Process each article and save to database
    successful_saves = 0
    failed_saves = 0
    
    for i, article in enumerate(articles, 1):
        print(f"Processing article {i}/{len(articles)}: {article.get('title', 'Unknown')[:50]}...")
        
        try:
            # Extract structured funding data
            structured_data = process_article_text(article)
            
            # Save to database
            if insert_funding_event(structured_data):
                successful_saves += 1
                print(f"✅ Successfully saved: {structured_data.get('startup_name', 'Unknown')}")
            else:
                failed_saves += 1
                print(f"ℹ️ Duplicate or failed to save: {structured_data.get('startup_name', 'Unknown')}")
                
        except Exception as e:
            failed_saves += 1
            print(f"❌ Error processing article: {str(e)}")
    
    # Step 4: Print summary
    print("\n" + "="*50)
    print("PIPELINE COMPLETED SUCCESSFULLY!")
    print("="*50)
    print(f"Total articles processed: {len(articles)}")
    print(f"Successfully saved: {successful_saves}")
    print(f"Failed/Duplicate saves: {failed_saves}")
    print(f"Database now contains funding events from processed articles")
    print("="*50)
    
    return True

if __name__ == "__main__":
    import sys
    
    # Check if running as a script with command line arguments
    if len(sys.argv) > 1 and sys.argv[1] == "pipeline":
        # Run the data pipeline directly
        url = sys.argv[2] if len(sys.argv) > 2 else "https://techcrunch.com/category/startups/"
        max_articles = int(sys.argv[3]) if len(sys.argv) > 3 else 5
        
        print("Running funding news pipeline in command line mode...")
        run_pipeline(url, max_articles)
    else:
        # Run the Streamlit web application
        main()
