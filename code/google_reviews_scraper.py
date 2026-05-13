import time
import os
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# ─────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────
INPUT_PATH  = r"C:\Users\Toby Nguyen\Downloads\aggregated\merge\fused_dataset.csv"
OUTPUT_PATH = r"C:\Users\Toby Nguyen\Downloads\aggregated\google_reviews.csv"

MAX_REVIEWS_PER_RESTAURANT = 200
SCROLL_PAUSE               = 2
MAX_RETRIES                = 2
RETRY_WAIT                 = 10


# ─────────────────────────────────────────────────────────────
# SETUP BROWSER
# ─────────────────────────────────────────────────────────────
def init_driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-notifications")
    options.add_argument("--page-load-strategy=eager")
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    driver.set_page_load_timeout(60)
    return driver


# ─────────────────────────────────────────────────────────────
# SEARCH GOOGLE MAPS FOR A RESTAURANT
# ─────────────────────────────────────────────────────────────
def search_restaurant(driver, name, borough, zip_code):
    query = f"{name} restaurant {borough} New York {zip_code}"
    url   = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
    driver.get(url)
    time.sleep(3)

    try:
        first = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "a.hfpxzc"))
        )
        first.click()
        time.sleep(3)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────
# CLICK THE REVIEWS TAB
# ─────────────────────────────────────────────────────────────
def open_reviews_tab(driver):
    try:
        tabs = driver.find_elements(By.CSS_SELECTOR, "button[role='tab']")
        for tab in tabs:
            if "review" in tab.text.lower():
                tab.click()
                time.sleep(2)
                return True
    except Exception:
        pass
    return False


# ─────────────────────────────────────────────────────────────
# SCROLL THE REVIEWS PANEL
# ─────────────────────────────────────────────────────────────
def scroll_reviews(driver, times=15):
    try:
        scrollable = driver.find_element(
            By.CSS_SELECTOR, "div.m6QErb.DxyBCb.kA9KIf.dS8AEf"
        )
        for _ in range(times):
            driver.execute_script(
                "arguments[0].scrollTop = arguments[0].scrollHeight", scrollable
            )
            time.sleep(SCROLL_PAUSE)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────
# EXPAND "MORE" BUTTONS IN REVIEWS
# ─────────────────────────────────────────────────────────────
def expand_reviews(driver):
    try:
        more_buttons = driver.find_elements(By.CSS_SELECTOR, "button.w8nwRe.kyuRq")
        for btn in more_buttons:
            try:
                driver.execute_script("arguments[0].click();", btn)
                time.sleep(0.3)
            except Exception:
                pass
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────
# EXTRACT REVIEW DATA
# ─────────────────────────────────────────────────────────────
def extract_reviews(driver, restaurant_name, camis, zip_code, max_reviews):
    reviews_data = []
    try:
        review_blocks = driver.find_elements(By.CSS_SELECTOR, "div.jftiEf.fontBodyMedium")
        for block in review_blocks[:max_reviews]:
            try:
                try:
                    reviewer = block.find_element(By.CSS_SELECTOR, "div.d4r55").text
                except Exception:
                    reviewer = ""
                try:
                    rating_el = block.find_element(By.CSS_SELECTOR, "span.kvMYJc")
                    rating = rating_el.get_attribute("aria-label")
                    rating = ''.join(filter(str.isdigit, rating.split(" ")[0]))
                except Exception:
                    rating = ""
                try:
                    text = block.find_element(By.CSS_SELECTOR, "span.wiI7pd").text
                except Exception:
                    text = ""
                try:
                    date = block.find_element(By.CSS_SELECTOR, "span.rsqaWe").text
                except Exception:
                    date = ""

                if text:
                    reviews_data.append({
                        "camis":           camis,
                        "restaurant_name": restaurant_name,
                        "zip_code":        zip_code,
                        "reviewer":        reviewer,
                        "rating":          rating,
                        "review_text":     text,
                        "date":            date
                    })
            except Exception:
                continue
    except Exception as e:
        print(f"    Error extracting reviews: {e}")
    return reviews_data


# ─────────────────────────────────────────────────────────────
# SAVE REVIEWS IMMEDIATELY AFTER EACH RESTAURANT
# ─────────────────────────────────────────────────────────────
def save_reviews(reviews, output_path):
    """Appends a batch of reviews to the CSV immediately."""
    if not reviews:
        return
    df = pd.DataFrame(reviews)
    write_header = not os.path.exists(output_path)
    df.to_csv(output_path, mode="a", header=write_header, index=False)


# ─────────────────────────────────────────────────────────────
# SCRAPE ONE RESTAURANT (with retry on timeout)
# ─────────────────────────────────────────────────────────────
def scrape_restaurant(driver, name, camis, borough, zipcode):
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            search_restaurant(driver, name, borough, zipcode)
            found = open_reviews_tab(driver)
            if not found:
                print(f"    No reviews tab found — skipping")
                return []
            scroll_reviews(driver, times=15)
            expand_reviews(driver)
            reviews = extract_reviews(driver, name, camis, zipcode, MAX_REVIEWS_PER_RESTAURANT)
            return reviews

        except Exception as e:
            err = str(e)
            is_timeout = "timed out" in err.lower() or "timeout" in err.lower()
            if is_timeout and attempt <= MAX_RETRIES:
                print(f"    Timeout — retrying ({attempt}/{MAX_RETRIES}) in {RETRY_WAIT}s...")
                time.sleep(RETRY_WAIT)
            else:
                if is_timeout:
                    print(f"    Timed out after {attempt} attempts — skipping")
                else:
                    print(f"    ERROR: {e} — skipping")
                return []
    return []


# ─────────────────────────────────────────────────────────────
# LOAD ALREADY-SCRAPED CAMIS (safe resume)
# ─────────────────────────────────────────────────────────────
def load_already_scraped(output_path):
    if os.path.exists(output_path):
        try:
            existing = pd.read_csv(output_path, usecols=["camis"])
            scraped = set(existing["camis"].astype(str).unique())
            print(f">>> Resuming — {len(scraped)} restaurants already scraped, skipping them")
            return scraped
        except Exception:
            pass
    return set()


# ─────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 60)
    print("  Google Maps Review Scraper")
    print(f"  Input : {INPUT_PATH}")
    print(f"  Output: {OUTPUT_PATH}")
    print(f"  Max reviews per restaurant : {MAX_REVIEWS_PER_RESTAURANT}")
    print(f"  Saves after EVERY restaurant (no data loss on crash)")
    print("=" * 60)

    print("\n>>> Loading fused_dataset.csv ...")
    df = pd.read_csv(INPUT_PATH, low_memory=False)
    print(f"    Total rows in dataset : {len(df):,}")

    restaurants = (
        df[["CAMIS", "DBA", "BORO", "zip_code"]]
        .drop_duplicates(subset="CAMIS")
        .dropna(subset=["CAMIS", "DBA"])
        .reset_index(drop=True)
    )
    print(f"    Unique restaurants    : {len(restaurants):,}")

    already_scraped = load_already_scraped(OUTPUT_PATH)
    restaurants = restaurants[
        ~restaurants["CAMIS"].astype(str).isin(already_scraped)
    ].reset_index(drop=True)
    print(f"    Remaining to scrape   : {len(restaurants):,}\n")

    if len(restaurants) == 0:
        print("All restaurants already scraped! Nothing to do.")
        exit()

    driver = init_driver()
    successful = 0
    skipped = 0

    for i, row in restaurants.iterrows():
        camis   = str(row["CAMIS"])
        name    = str(row["DBA"])
        borough = str(row["BORO"])
        zipcode = str(row["zip_code"])

        print(f"[{i+1}/{len(restaurants)}] {name} | {borough} {zipcode}")

        reviews = scrape_restaurant(driver, name, camis, borough, zipcode)

        if reviews:
            save_reviews(reviews, OUTPUT_PATH)   # ← saves immediately, every restaurant
            print(f"    Extracted {len(reviews)} reviews  ✓ saved")
            successful += 1
        else:
            skipped += 1

        # Progress summary every 50 restaurants
        if (i + 1) % 50 == 0:
            print(f"\n    === Progress: {successful} scraped, {skipped} skipped ===\n")

        time.sleep(2)

    driver.quit()

    if os.path.exists(OUTPUT_PATH):
        final_df = pd.read_csv(OUTPUT_PATH)
        total_reviews = len(final_df)
        total_restaurants = final_df["camis"].nunique()
    else:
        total_reviews, total_restaurants = 0, 0

    print("\n" + "=" * 60)
    print(f"  Done!")
    print(f"  Restaurants scraped : {total_restaurants:,}")
    print(f"  Total reviews       : {total_reviews:,}")
    print(f"  Saved → {OUTPUT_PATH}")
    print("=" * 60)