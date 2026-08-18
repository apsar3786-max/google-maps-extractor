"""
Google Maps Bulk Data Extractor — Web App (Streamlit)
=======================================================
A simple browser-based UI for pulling business/place data in bulk using the
OFFICIAL Google Places API (New). Fully ToS-compliant — no scraping involved.

SETUP
-----
1. Install dependencies:
       pip install streamlit requests pandas --break-system-packages

2. Run:
       streamlit run google_maps_app.py

   This opens a browser tab (usually http://localhost:8501) with the app.

3. In the app:
   - Paste your Google Places API key
   - Enter one search per line (e.g. "restaurants in Salem, Tamil Nadu")
   - Click "Run Search"
   - Preview results in the table, then click "Download CSV"

GET AN API KEY
---------------
console.cloud.google.com -> create/select project -> enable "Places API (New)"
-> APIs & Services > Credentials -> Create API key
(Recommended: restrict the key to the Places API)

COST NOTE
---------
Google bills per request (~$32 / 1000 Text Search requests as of writing;
check current pricing at https://mapsplatform.google.com/pricing/).
Each page of up to 20 results is a separate request.
"""

import time
import io

import requests
import pandas as pd
import streamlit as st

TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"

FIELD_MASK = ",".join([
    "places.displayName",
    "places.formattedAddress",
    "places.internationalPhoneNumber",
    "places.websiteUri",
    "places.rating",
    "places.userRatingCount",
    "places.priceLevel",
    "places.location",
    "places.businessStatus",
    "places.types",
    "nextPageToken",
])


def search_places(query, api_key, max_results, progress_cb=None):
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": FIELD_MASK,
    }
    results = []
    page_token = None

    while True:
        body = {"textQuery": query, "pageSize": 20}
        if page_token:
            body["pageToken"] = page_token
            time.sleep(2)  # Google requires a short delay before a token is valid

        resp = requests.post(TEXT_SEARCH_URL, headers=headers, json=body, timeout=30)

        if resp.status_code != 200:
            st.error(f"API error {resp.status_code} for '{query}': {resp.text[:300]}")
            return results

        data = resp.json()
        places = data.get("places", [])
        results.extend(places)

        if progress_cb:
            progress_cb(len(results))

        page_token = data.get("nextPageToken")
        if not page_token or len(results) >= max_results:
            break

    return results[:max_results]


def flatten_place(place, source_query):
    location = place.get("location", {})
    return {
        "search_query": source_query,
        "name": place.get("displayName", {}).get("text", ""),
        "address": place.get("formattedAddress", ""),
        "phone": place.get("internationalPhoneNumber", ""),
        "website": place.get("websiteUri", ""),
        "rating": place.get("rating", ""),
        "review_count": place.get("userRatingCount", ""),
        "price_level": place.get("priceLevel", ""),
        "business_status": place.get("businessStatus", ""),
        "types": ", ".join(place.get("types", [])),
        "latitude": location.get("latitude", ""),
        "longitude": location.get("longitude", ""),
    }


# ======================= UI =======================
st.set_page_config(page_title="Google Maps Bulk Extractor", page_icon="🗺️", layout="wide")
st.title("🗺️ Google Maps Bulk Data Extractor")
st.caption("Uses the official Google Places API — no scraping, fully ToS-compliant.")

with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("Google Places API Key", type="password")
    max_results = st.slider("Max results per query", min_value=20, max_value=60, value=60, step=20)
    st.markdown("[Get an API key](https://console.cloud.google.com/) · "
                "[Pricing](https://mapsplatform.google.com/pricing/)")

queries_text = st.text_area(
    "Search queries (one per line)",
    placeholder="restaurants in Salem, Tamil Nadu\ngyms in Salem, Tamil Nadu",
    height=150,
)

run = st.button("🔍 Run Search", type="primary")

if run:
    if not api_key:
        st.warning("Please enter your API key in the sidebar.")
    elif not queries_text.strip():
        st.warning("Please enter at least one search query.")
    else:
        queries = [q.strip() for q in queries_text.splitlines() if q.strip()]
        all_rows = []
        seen = set()

        overall_progress = st.progress(0.0)
        status = st.empty()

        for i, query in enumerate(queries):
            status.text(f"Searching: {query}")
            places = search_places(query, api_key, max_results)
            new_count = 0
            for place in places:
                row = flatten_place(place, query)
                key = (row["name"], row["address"])
                if key in seen:
                    continue
                seen.add(key)
                all_rows.append(row)
                new_count += 1
            status.text(f"Searched: {query} -> {new_count} new results")
            overall_progress.progress((i + 1) / len(queries))

        status.empty()
        overall_progress.empty()

        if not all_rows:
            st.error("No results found. Check your API key, quota, and query wording.")
        else:
            df = pd.DataFrame(all_rows)
            st.success(f"Found {len(df)} unique places.")
            st.dataframe(df, use_container_width=True)

            csv_buffer = io.StringIO()
            df.to_csv(csv_buffer, index=False)
            st.download_button(
                "⬇️ Download CSV",
                data=csv_buffer.getvalue(),
                file_name="places_output.csv",
                mime="text/csv",
            )
