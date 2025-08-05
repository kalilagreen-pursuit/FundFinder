import streamlit as st
import requests
from bs4 import BeautifulSoup
import spacy
import time
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse
import re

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
                
                articles.append(article_data)
            
            # Add delay to be respectful to the server
            time.sleep(1)
    
    progress_bar.empty()
    return articles

def main():
    """Main Streamlit application"""
    st.set_page_config(
        page_title="Tech Funding News Scraper",
        page_icon="📰",
        layout="wide"
    )
    
    st.title("📰 Tech Funding News Scraper")
    st.markdown("Scrape and analyze tech funding news with spaCy text processing")
    
    # Sidebar for configuration
    st.sidebar.header("Configuration")
    
    # URL input
    default_urls = [
        "https://techcrunch.com/category/startups/",
        "https://venturebeat.com/category/startup/",
        "https://www.forbes.com/startups/",
        "https://www.crunchbase.com/hub/startups",
    ]
    
    selected_url = st.sidebar.selectbox(
        "Choose a tech news site:",
        options=["Custom URL"] + default_urls,
        index=1
    )
    
    if selected_url == "Custom URL":
        url = st.sidebar.text_input("Enter custom URL:", placeholder="https://example.com/tech-news")
    else:
        url = selected_url
    
    max_articles = st.sidebar.slider("Maximum articles to scrape:", 1, 10, 5)
    
    # Main content area
    if st.button("🚀 Start Scraping", type="primary"):
        if not url:
            st.error("Please enter a URL to scrape")
            return
        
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
    
    # Information section
    st.sidebar.markdown("---")
    st.sidebar.markdown("### About")
    st.sidebar.markdown("""
    This app scrapes tech funding news and uses spaCy for:
    - Named entity recognition
    - Key phrase extraction  
    - Funding keyword detection
    - Text analysis
    """)
    
    st.sidebar.markdown("### Tips")
    st.sidebar.markdown("""
    - Try different tech news sites
    - Start with fewer articles for testing
    - Some sites may block scraping
    - Results vary by site structure
    """)

if __name__ == "__main__":
    main()
