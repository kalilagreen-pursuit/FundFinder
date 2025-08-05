# Overview

This is a comprehensive Streamlit-based web scraping and analytics platform for tech funding news. The application scrapes article links from tech news sites, extracts structured funding data using spaCy NLP, stores information in SQLite database, and provides an interactive dashboard for data visualization and analysis.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Frontend Architecture
- **Framework**: Streamlit for web interface
- **Design Pattern**: Single-page application with interactive widgets
- **User Interface**: Simple form-based input with real-time results display
- **Caching**: Implements Streamlit's caching mechanism for spaCy model loading

## Backend Architecture
- **Core Framework**: Python-based monolithic architecture
- **Web Scraping**: BeautifulSoup for HTML parsing combined with requests library
- **NLP Processing**: spaCy English model (en_core_web_sm) for text analysis
- **Database Layer**: SQLite3 for persistent data storage with automatic schema creation
- **Pipeline Orchestration**: Complete data processing pipeline with error handling and logging
- **Error Handling**: Comprehensive exception handling for network requests and parsing
- **Rate Limiting**: Built-in delays and timeout mechanisms for respectful scraping

## Data Processing Pipeline
- **Input**: URL of tech news category pages
- **Extraction**: Multiple CSS selectors for flexible article link detection
- **Content Analysis**: spaCy-powered natural language processing
- **Output**: Structured list of article links and metadata

## Design Patterns
- **Resource Caching**: spaCy model loaded once and cached for performance
- **Graceful Degradation**: Fallback mechanisms for different website structures
- **Configurable Limits**: Maximum link extraction limits to prevent overloading

# External Dependencies

## Core Libraries
- **Streamlit**: Web application framework for the user interface
- **Requests**: HTTP library for web scraping and API calls
- **BeautifulSoup4**: HTML/XML parsing library for content extraction
- **spaCy**: Industrial-strength NLP library with English language model
- **Pandas**: Data manipulation and analysis library for DataFrame operations
- **Plotly**: Interactive visualization library for charts and graphs
- **SQLite3**: Lightweight database for persistent data storage

## Language Models
- **en_core_web_sm**: spaCy's small English language model for text processing

## Web Scraping Infrastructure
- **User-Agent Headers**: Mimics browser requests to avoid blocking
- **URL Parsing**: urllib.parse for handling relative and absolute URLs
- **Regular Expressions**: Pattern matching for content extraction

## Potential Integrations
- The architecture supports extension to multiple news sources
- Modular design allows for additional NLP analysis features
- Structure supports database integration for storing extracted articles