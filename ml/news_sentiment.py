import requests
from bs4 import BeautifulSoup
import re

# Risk Keywords Matrix
RISK_KEYWORDS = {
    "fraud": -1.0,
    "probe": -0.8,
    "investigation": -0.7,
    "debt": -0.5,
    "pledge": -0.4,
    "downgrade": -0.6,
    "lawsuit": -0.7,
    "default": -1.0,
    "losses": -0.3,
    "scam": -1.0,
    "raid": -0.9,
    "hindenburg": -1.0,
}

POSITIVE_KEYWORDS = {
    "order": 0.5,
    "deal": 0.5,
    "profit": 0.4,
    "surge": 0.3,
    "partnership": 0.4,
    "upgrade": 0.6,
    "growth": 0.3,
}

def get_news_sentiment(symbol: str) -> float:
    """
    Scrapes Google News for the symbol and calculates a sentiment score.
    Returns a score between -1.0 (Very Risky) and 1.0 (Very Positive).
    """
    # Clean symbol for search
    clean_sym = symbol.split(".")[0]
    url = f"https://www.google.com/search?q={clean_sym}+stock+news&tbm=nws"
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=5)
        if response.status_code != 200:
            return 0.0 # Neutral if we can't fetch
            
        soup = BeautifulSoup(response.text, "html.parser")
        headlines = [h.text.lower() for h in soup.find_all("div", attrs={"role": "heading"})]
        
        if not headlines:
            return 0.0
            
        total_score = 0.0
        keyword_hits = 0
        
        for text in headlines:
            # Check for risk keywords
            for kw, weight in RISK_KEYWORDS.items():
                if kw in text:
                    total_score += weight
                    keyword_hits += 1
            
            # Check for positive keywords
            for kw, weight in POSITIVE_KEYWORDS.items():
                if kw in text:
                    total_score += weight
                    keyword_hits += 1
                    
        if keyword_hits == 0:
            return 0.0
            
        return max(-1.0, min(1.0, total_score / keyword_hits))
        
    except Exception as e:
        print(f"Error fetching news for {symbol}: {e}")
        return 0.0

if __name__ == "__main__":
    # Test cases
    print(f"Adani Sentiment: {get_news_sentiment('ADANIPOWER')}")
    print(f"Reliance Sentiment: {get_news_sentiment('RELIANCE')}")
