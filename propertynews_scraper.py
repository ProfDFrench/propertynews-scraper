import re
import time
import requests
import pandas as pd

from bs4 import BeautifulSoup
from datetime import datetime

# =========================================================
# HEADERS (important to avoid blocks)
# =========================================================

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0 Safari/537.36"
    )
}

# =========================================================
# EXTRACT LISTING UPDATED TIME
# =========================================================

def extract_listing_updated(html):

    match = re.search(
        r'"listingUpdatedTime":"([^"]+)"',
        html
    )

    if not match:
        return None, None

    ts = match.group(1)

    dt = datetime.strptime(
        ts,
        "%Y-%m-%dT%H:%M:%S%z"
    )

    return ts, dt

# =========================================================
# PARSE PROPERTY PAGE
# =========================================================

def safe_text(element):

    if element:
        return element.get_text(" ", strip=True)

    return None

def extract_overview_value(soup, label):

    try:

        label_tag = soup.find(string=label)

        if not label_tag:
            return None

        parent = label_tag.find_parent()

        if not parent:
            return None

        value_tag = parent.find_next("p")

        return safe_text(value_tag)

    except:
        return None
    
def parse_property(html, url):

    soup = BeautifulSoup(html, "html.parser")

    data = {}

    # ID
    m = re.search(r"/(\d{7})$", url)
    data["id"] = m.group(1) if m else None

    # Address
    h1 = soup.find("h1")
    data["address"] = h1.get_text(" ", strip=True) if h1 else None

    # Price
    price = soup.find("strong")
    data["price"] = price.get_text(" ", strip=True) if price else None

    # Listing updated time
    ts, dt = extract_listing_updated(html)

    data["listingUpdatedTime"] = ts
    data["listingUpdatedDT"] = dt


    # PROPERTY TYPE

    p_tags = soup.find_all("p")

    for p in p_tags:
        text = safe_text(p)
        if text and "Bed" in text:
            data["property_type"]  = text
            break

    # OVERVIEW VALUES
 
    data["status"]   = extract_overview_value(soup,"Status")
    data["style"]  = extract_overview_value(soup, "Style")
    data["bedrooms"] = extract_overview_value(soup, "Bedrooms")
    data["bathrooms"] = extract_overview_value(soup, "Bathrooms")
    data["receptions"]  = extract_overview_value(soup,"Receptions")
    data["Energy Rating"]  = extract_overview_value(soup,"Energy Rating")
    data["Heating"]  = extract_overview_value(soup,"Heating")
    data["Broadband Speed"]  = extract_overview_value(soup,"Broadband Speed")
    
    # Additional information 
    
    features = []
    additional_section = soup.find("h2", string="Additional Information")

    if additional_section:

        try:

            container = additional_section.find_parent("div")

            li_items = container.find_all("li")

            features = [
                li.get_text(strip=True)
                for li in li_items
            ]

        except:
         
            pass
        
    data["Additional Information"] = " | ".join(features)
   
      
    # Lat/Lng (from embedded JSON if present)
    lat = re.search(r'"latitude"\s*:\s*([-0-9.]+)', html)
    lng = re.search(r'"longitude"\s*:\s*([-0-9.]+)', html)

    data["lat"] = lat.group(1) if lat else None
    data["lng"] = lng.group(1) if lng else None

    return data, dt

# =========================================================
# SCRAPER LOOP
# =========================================================

all_data = []
page = 1

while True:

    print("\n" + "=" * 60)
    print("PAGE:", page)

    url = f"https://www.propertynews.com/property-for-sale/page-{page}"

    r = requests.get(url, headers=HEADERS, timeout=10)
    soup = BeautifulSoup(r.text, "html.parser")

    # -----------------------------------------
    # GET PROPERTY LINKS
    # -----------------------------------------

    links = set()

    for a in soup.find_all("a", href=True):

        href = a["href"]

        if re.match(r"^/[a-z0-9\-]+/\d{7}$", href):

            links.add(
                "https://www.propertynews.com" + href
            )

    print("FOUND LINKS:", len(links))

    page_has_recent = False  # important flag
    
#  STOP IF NO PROPERTY LINKS
 

    if len(links) == 0:
    
        print("NO MORE PROPERTIES")
        break

    # -----------------------------------------
    # LOOP PROPERTIES
    # -----------------------------------------

    for link in links:

        try:

            r = requests.get(link, headers=HEADERS, timeout=10)

            data, dt = parse_property(r.text, link)

            # -------------------------------------
            # AGE CHECK
            # -------------------------------------

            if dt:

                age_days = (
                    datetime.now(dt.tzinfo) - dt
                ).days

                if age_days <= 7:

                    page_has_recent = True

                else:

                    print("SKIP OLD:", data["id"])
                    continue

            # # store valid property
            all_data.append(data)

            print("SCRAPED:", data["id"])

            time.sleep(0.2)

        except Exception as e:

            print("ERROR:", e)


    # -----------------------------------------
    # STOP CONDITION
    # -----------------------------------------

    if not page_has_recent:

        print("\nSTOPPING: ENTIRE PAGE IS OLDER THAN 7 DAYS")
        break

    page += 1

# =========================================================
# SAVE DATA
# =========================================================

df = pd.DataFrame(all_data)

from datetime import date
today = date.today()
df.to_csv(
    '{}.csv'.format(today),
    index=False
)
 

print("\nDONE:", len(df))
