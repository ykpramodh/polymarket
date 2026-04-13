import urllib.request
import urllib.parse
import json
import datetime
import time
from collections import Counter

# Configuration
BASE_URL = "https://gamma-api.polymarket.com"
THREE_MONTHS_DAYS = 90
NOW = datetime.datetime.now()
THREE_MONTHS_AGO = (NOW - datetime.timedelta(days=THREE_MONTHS_DAYS)).strftime("%Y-%m-%dT%H:%M:%S") + "Z"
TODAY = NOW.strftime("%Y-%m-%dT%H:%M:%S") + "Z"

# Keywords and slugs that identify a market as "Sports"
SPORTS_KEYWORDS = {
    "sports", "nfl", "nba", "mlb", "nhl", "soccer", "football", "tennis", 
    "cricket", "ufc", "mma", "boxing", "f1", "formula 1", "nascar", "golf", 
    "basketball", "baseball", "hockey", "rugby", "super bowl", "world cup",
    "olympics", "combat sports", "horse racing"
}

def fetch_json(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            if response.status != 200:
                return None
            return json.loads(response.read().decode('utf-8'))
    except:
        return None

def robust_parse_list(data):
    """Recursively parse JSON strings until a list or non-string is found."""
    while isinstance(data, str):
        try:
            decoded = json.loads(data)
            if decoded == data: break
            data = decoded
        except:
            break
    return data if isinstance(data, list) else []

def fetch_closed_events():
    """Fetch events that closed in the last 3 months."""
    print(f"Fetching closed events since {THREE_MONTHS_AGO} to {TODAY}...")
    events = []
    limit = 20
    offset = 0
    
    while True:
        params = {
            "closed": "true",
            "end_date_min": THREE_MONTHS_AGO,
            "end_date_max": TODAY,
            "limit": limit,
            "offset": offset
        }
        
        data = fetch_json(f"{BASE_URL}/events", params)
        if not data:
            break
        events.extend(data)
        print(f"  Fetched {len(events)} events...")
        if len(events) >= 100: # Sufficient sample
            break
        offset += limit
        if offset >= 400: 
            break
            
    return events

def is_sports_event(event):
    """Determine if an event is sports-related based on tags, series, and title."""
    tags = event.get("tags", []) or []
    for tag in tags:
        label = tag.get("label", "").lower()
        slug = tag.get("slug", "").lower()
        if any(keyword in label or keyword in slug for keyword in SPORTS_KEYWORDS):
            return True
            
    series_slug = event.get("seriesSlug", "").lower()
    if any(keyword in series_slug for keyword in SPORTS_KEYWORDS):
        return True
    
    title = event.get("title", "").lower()
    if any(keyword in title for keyword in SPORTS_KEYWORDS):
        return True
        
    return False

def analyze_events(events):
    """Analyze markets within events."""
    stats = {
        "total_markets": 0,
        "sports_markets": 0,
        "non_sports_markets": 0,
        "non_sports_results": []
    }
    
    for event in events:
        is_sports = is_sports_event(event)
        markets = event.get("markets", []) or []
        
        for m in markets:
            stats["total_markets"] += 1
            if is_sports:
                stats["sports_markets"] += 1
            else:
                stats["non_sports_markets"] += 1
                
                # Robust winner identification
                outcomes = robust_parse_list(m.get("outcomes"))
                outcome_prices = robust_parse_list(m.get("outcomePrices"))
                
                winner = "Unknown"
                if outcomes and outcome_prices and len(outcomes) == len(outcome_prices):
                    try:
                        prices = [float(p) for p in outcome_prices]
                        if prices and max(prices) > 0.8:
                            winner_idx = prices.index(max(prices))
                            winner = outcomes[winner_idx]
                        elif prices and min(prices) < 0.2 and len(prices) == 2:
                            # For binary markets, if one is very low, the other is the winner
                            winner_idx = prices.index(max(prices))
                            winner = outcomes[winner_idx]
                    except: pass
                
                stats["non_sports_results"].append({
                    "question": m.get("question"),
                    "winner": winner,
                    "endDate": m.get("endDate")
                })
                
    return stats

def main():
    events = fetch_closed_events()
    if not events:
        print("No events found.")
        return
        
    stats = analyze_events(events)
    
    print("\n" + "="*50)
    print("POLYMARKET BREAKUP: NON-SPORTS RESULTS")
    print("="*50)
    print(f"Total Markets Sampled:  {stats['total_markets']}")
    print(f"Non-Sports Markets:     {stats['non_sports_markets']}")
    print("-" * 50)
    
    if stats["non_sports_markets"] > 0:
        winners = [r["winner"] for r in stats["non_sports_results"]]
        winner_counts = Counter(winners)
        
        print("Outcome Distribution for Non-Sports:")
        for winner, count in sorted(winner_counts.items(), key=lambda x: x[1], reverse=True):
            percentage = (count / stats["non_sports_markets"]) * 100
            print(f"  {winner}: {count} ({percentage:.1f}%)")
        
        # Binary markets
        yes_no_results = [r for r in stats["non_sports_results"] if r["winner"] in ["Yes", "No"]]
        if yes_no_results:
            yes_count = sum(1 for r in yes_no_results if r["winner"] == "Yes")
            no_count = sum(1 for r in yes_no_results if r["winner"] == "No")
            print(f"\nBinary Market Breakup (Yes vs No):")
            print(f"  Total Binary Markets: {len(yes_no_results)}")
            print(f"  Yes Wins: {yes_count} ({yes_count/len(yes_no_results)*100:.1f}%)")
            print(f"  No Wins:  {no_count} ({no_count/len(yes_no_results)*100:.1f}%)")

        print("\nResolved Non-Sports Markets (Top 20 Samples):")
        resolved = [r for r in stats["non_sports_results"] if r["winner"] != "Unknown"]
        resolved = sorted(resolved, key=lambda x: x.get('endDate') or '', reverse=True)
        for r in resolved[:20]:
            print(f"  [{r['endDate'][:10]}] {r['question']} -> {r['winner']}")
            
        pending = sum(1 for r in stats["non_sports_results"] if r["winner"] == "Unknown")
        if pending > 0:
            print(f"\nNote: {pending} additional markets were analyzed but their winners were not yet clearly finalized (probabilities not at 1.0/0.0 extremes).")
    else:
        print("No non-sports markets found.")

if __name__ == "__main__":
    main()
