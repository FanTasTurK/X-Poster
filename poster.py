import os
import asyncio
import time
import random
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
import database

SESSIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessions")
os.makedirs(SESSIONS_DIR, exist_ok=True)

def get_active_browsers_count() -> int:
    try:
        return int(database.get_setting("active_browsers_count", 0))
    except Exception:
        return 0

def increment_active_browsers():
    try:
        current = get_active_browsers_count()
        database.set_setting("active_browsers_count", current + 1)
        print(f"[Browser Counter] Incremented: {current + 1}")
    except Exception as e:
        print(f"Error incrementing active browsers: {e}")

def decrement_active_browsers():
    try:
        current = get_active_browsers_count()
        new_val = max(0, current - 1)
        database.set_setting("active_browsers_count", new_val)
        print(f"[Browser Counter] Decremented: {new_val}")
    except Exception as e:
        print(f"Error decrementing active browsers: {e}")

class BrowserManager:
    def __init__(self):
        self.playwright = None
        self.browser = None

    async def get_browser(self):
        if not self.browser:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-gpu",
                    "--disable-dev-shm-usage"
                ]
            )
            increment_active_browsers()
        return self.browser

    async def close_browser(self):
        if self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass
            finally:
                decrement_active_browsers()
            self.browser = None
        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception:
                pass
            self.playwright = None

browser_manager = BrowserManager()

import json
import re
import mimetypes
import httpx

GRAPHQL_QUERY_IDS = {
    "CreateTweet": "DQIp0b4mKIciCAZ3bfrwAA",
    "FavoriteTweet": "lI07N6Otwv1PhnEgXILM7A",
    "CreateRetweet": "mbRO74GrOvSfRcJnlMapnQ",
    "SearchTimeline": "yIphfmxUO-hddQHKIOk9tA"
}

async def fetch_graphql_query_ids() -> dict[str, str]:
    global GRAPHQL_QUERY_IDS
    default_ids = {
        "CreateTweet": "DQIp0b4mKIciCAZ3bfrwAA",
        "FavoriteTweet": "lI07N6Otwv1PhnEgXILM7A",
        "CreateRetweet": "mbRO74GrOvSfRcJnlMapnQ",
        "SearchTimeline": "yIphfmxUO-hddQHKIOk9tA"
    }
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    }
    
    try:
        async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=10.0) as client:
            r = await client.get("https://x.com")
            if r.status_code != 200:
                print(f"[Auto-Fetcher] Failed to load x.com, using fallback IDs. Status: {r.status_code}")
                return default_ids
                
            script_srcs = re.findall(r'<script[^>]*src="([^"]+)"', r.text)
            script_urls = []
            for src in script_srcs:
                if "twimg" in src or "responsive-web" in src:
                    if src.startswith("//"):
                        script_urls.append(f"https:{src}")
                    elif src.startswith("/"):
                        script_urls.append(f"https://abs.twimg.com{src}")
                    else:
                        script_urls.append(src)
                
            if not script_urls:
                print("[Auto-Fetcher] No twimg script URLs found in HTML, using fallback IDs.")
                return default_ids
                
            script_urls = list(set(script_urls))
            script_urls.sort(key=lambda url: "main" in url, reverse=True)
            
            extracted = {}
            for url in script_urls[:5]:
                print(f"[Auto-Fetcher] Scanning X JS asset: {url}")
                resp = await client.get(url)
                if resp.status_code == 200:
                    matches = re.finditer(r'(?:queryName|operationName)\s*:\s*"([^"]+)"', resp.text)
                    for match in matches:
                        qname = match.group(1)
                        if qname in default_ids:
                            start = max(0, match.start() - 150)
                            end = min(len(resp.text), match.end() + 150)
                            window = resp.text[start:end]
                            id_match = re.search(r'(?:queryId|id)\s*:\s*"([a-zA-Z0-9_-]{10,45})"', window)
                            if id_match:
                                extracted[qname] = id_match.group(1)
                                
                    if all(k in extracted for k in default_ids):
                        print(f"[Auto-Fetcher] Successfully found all Query IDs: {extracted}")
                        GRAPHQL_QUERY_IDS.update(extracted)
                        return extracted
                        
            for k, v in default_ids.items():
                if k not in extracted:
                    extracted[k] = v
                    
            print(f"[Auto-Fetcher] Scoped Query IDs: {extracted}")
            GRAPHQL_QUERY_IDS.update(extracted)
            return extracted
            
    except Exception as e:
        print(f"[Auto-Fetcher] Error while fetching GraphQL Query IDs: {e}. Using fallback IDs.")
        return default_ids

def load_session_credentials(username: str):
    username = username.strip().lower().replace("@", "")
    session_file = os.path.join(SESSIONS_DIR, f"{username}.json")
    if not os.path.exists(session_file):
        raise FileNotFoundError(f"Session file not found for {username}")
        
    with open(session_file, "r", encoding="utf-8") as f:
        session_data = json.load(f)
        
    cookies = {}
    for c in session_data.get("cookies", []):
        domain = c.get("domain", "")
        if "x.com" in domain or "twitter.com" in domain:
            cookies[c["name"]] = c["value"]
        
    auth_token = cookies.get("auth_token")
    ct0 = cookies.get("ct0")
    
    if not auth_token or not ct0:
        raise ValueError(f"Required cookies (auth_token or ct0) not found in session for {username}")
        
    ua = get_or_create_user_agent(username)
    
    # Format raw Cookie header manually to avoid httpx domain/path filtering
    cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
    
    headers = {
        "authorization": "Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA",
        "x-csrf-token": ct0,
        "x-twitter-active-user": "yes",
        "x-twitter-auth-type": "OAuth2Session",
        "x-twitter-client-language": "tr",
        "user-agent": ua,
        "content-type": "application/json",
        "referer": "https://x.com/",
        "origin": "https://x.com",
        "Cookie": cookie_str
    }
    
    return cookies, headers

class TwitterHTTPClient:
    def __init__(self, username: str):
        self.username = username
        self.cookies, self.headers = load_session_credentials(username)
        
    async def post_tweet(self, text: str, media_ids: list[str] = None, reply_to_url: str = None) -> tuple[bool, str, str | None]:
        reply_to_tweet_id = None
        if reply_to_url:
            match = re.search(r'/status/(\d+)', reply_to_url)
            if match:
                reply_to_tweet_id = match.group(1)
                
        query_id = GRAPHQL_QUERY_IDS.get("CreateTweet")
        url = f"https://x.com/i/api/graphql/{query_id}/CreateTweet"
        
        variables = {
            "tweet_text": text,
            "dark_request": False,
            "media": {
                "media_entities": [],
                "possibly_sensitive": False
            },
            "semantic_annotation_ids": []
        }
        
        if media_ids:
            for mid in media_ids:
                variables["media"]["media_entities"].append({
                    "media_id": mid,
                    "tagged_users": []
                })
                
        if reply_to_tweet_id:
            variables["reply"] = {
                "in_reply_to_status_id": reply_to_tweet_id,
                "exclude_reply_user_ids": []
            }
            
        payload = {
            "variables": variables,
            "features": {
                "tweetypie_unmention_optimization_enabled": True,
                "responsive_web_edit_tweet_api_enabled": True,
                "graphql_is_translatable_rweb_tweet_by_key_query_enabled": True,
                "view_counts_everywhere_api_enabled": True,
                "longform_notetweets_consumption_enabled": True,
                "responsive_web_twitter_article_tweet_consumption_enabled": True,
                "tweet_awards_web_tipping_enabled": False,
                "creator_subscriptions_quote_tweet_preview_enabled": True,
                "freedom_of_speech_not_reach_fetch_enabled": True,
                "standardized_nudges_misinfo": True,
                "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
                "rweb_video_timestamps_enabled": True,
                "longform_notetweets_rich_text_read_enabled": True,
                "longform_notetweets_inline_expand_super_liked_by_or_rt_enabled": True,
                "responsive_web_enhance_cards_enabled": False
            },
            "fieldToggles": {
                "withArticleRichContentState": True
            }
        }
        
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(url, json=payload, headers=self.headers)
                r.raise_for_status()
                data = r.json()
                
                tweet_results = data.get("data", {}).get("create_tweet", {}).get("tweet_results", {}).get("result", {})
                rest_id = tweet_results.get("rest_id")
                if not rest_id:
                    rest_id = data.get("data", {}).get("create_tweet", {}).get("rest_id")
                    
                if rest_id:
                    tweet_url = f"https://x.com/{self.username}/status/{rest_id}"
                    return True, "Paylaşım başarılı.", tweet_url
                else:
                    return False, f"API yanıtında tweet ID'si bulunamadı. Yanıt: {data}", None
        except httpx.HTTPStatusError as e:
            return False, f"HTTP Hatası: {e.response.status_code} - {e.response.text}", None
        except Exception as e:
            return False, f"İstek Hatası: {str(e)}", None

    async def like_tweet(self, tweet_id: str) -> tuple[bool, str]:
        query_id = GRAPHQL_QUERY_IDS.get("FavoriteTweet")
        url = f"https://x.com/i/api/graphql/{query_id}/FavoriteTweet"
        
        payload = {
            "variables": {
                "tweet_id": tweet_id
            },
            "queryId": query_id
        }
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(url, json=payload, headers=self.headers)
                r.raise_for_status()
                data = r.json()
                if "errors" in data:
                    err_msg = data["errors"][0].get("message", "Bilinmeyen API Hatası")
                    if "already favorited" in err_msg.lower():
                        print(f"[{self.username}] Tweet {tweet_id} zaten beğenilmiş (HTTP).")
                        return True, "Tweet zaten beğenilmiş."
                    return False, f"Beğeni API Hatası: {err_msg}"
                print(f"[{self.username}] Tweet {tweet_id} başarıyla beğenildi (HTTP).")
                return True, "Beğeni başarılı."
        except httpx.HTTPStatusError as e:
            return False, f"HTTP Hatası: {e.response.status_code} - {e.response.text}"
        except Exception as e:
            return False, f"İstek Hatası: {str(e)}"
            
    async def retweet_tweet(self, tweet_id: str) -> tuple[bool, str]:
        query_id = GRAPHQL_QUERY_IDS.get("CreateRetweet")
        url = f"https://x.com/i/api/graphql/{query_id}/CreateRetweet"
        
        payload = {
            "variables": {
                "tweet_id": tweet_id,
                "dark_request": False
            },
            "queryId": query_id
        }
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post(url, json=payload, headers=self.headers)
                r.raise_for_status()
                data = r.json()
                if "errors" in data:
                    err_msg = data["errors"][0].get("message", "Bilinmeyen API Hatası")
                    if "already retweeted" in err_msg.lower():
                        print(f"[{self.username}] Tweet {tweet_id} zaten retweet edilmiş (HTTP).")
                        return True, "Tweet zaten retweet edilmiş."
                    return False, f"RT API Hatası: {err_msg}"
                print(f"[{self.username}] Tweet {tweet_id} başarıyla retweet edildi (HTTP).")
                return True, "Retweet başarılı."
        except httpx.HTTPStatusError as e:
            return False, f"HTTP Hatası: {e.response.status_code} - {e.response.text}"
        except Exception as e:
            return False, f"İstek Hatası: {str(e)}"

    async def upload_media_chunked(self, filepath: str) -> str:
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Media file not found: {filepath}")
            
        total_bytes = os.path.getsize(filepath)
        media_type, _ = mimetypes.guess_type(filepath)
        if not media_type:
            media_type = "image/jpeg"
            
        async with httpx.AsyncClient(timeout=30.0) as client:
            init_data = {
                "command": "INIT",
                "total_bytes": str(total_bytes),
                "media_type": media_type,
                "media_category": "tweet_image"
            }
            upload_headers = self.headers.copy()
            upload_headers["referer"] = "https://x.com/"
            upload_headers.pop("content-type", None)
            
            r = await client.post(
                "https://upload.x.com/1.1/media/upload.json",
                data=init_data,
                headers=upload_headers
            )
            r.raise_for_status()
            media_id = r.json()["media_id_string"]
            
            chunk_size = 1 * 1024 * 1024
            segment_index = 0
            
            with open(filepath, "rb") as f:
                while True:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                        
                    files = {
                        "media": (os.path.basename(filepath), chunk, media_type)
                    }
                    data = {
                        "command": "APPEND",
                        "media_id": media_id,
                        "segment_index": str(segment_index)
                    }
                    
                    r_append = await client.post(
                        "https://upload.x.com/1.1/media/upload.json",
                        data=data,
                        files=files,
                        headers=upload_headers
                    )
                    r_append.raise_for_status()
                    segment_index += 1
                    
            finalize_data = {
                "command": "FINALIZE",
                "media_id": media_id
            }
            r_finalize = await client.post(
                "https://upload.x.com/1.1/media/upload.json",
                data=finalize_data,
                headers=upload_headers
            )
            r_finalize.raise_for_status()
            
            return media_id

def extract_tweet_ids_from_timeline(data) -> list[str]:
    tweet_ids = []
    if isinstance(data, dict):
        if data.get("__typename") == "Tweet" and "rest_id" in data:
            tweet_ids.append(data["rest_id"])
        for k, v in data.items():
            tweet_ids.extend(extract_tweet_ids_from_timeline(v))
    elif isinstance(data, list):
        for item in data:
            tweet_ids.extend(extract_tweet_ids_from_timeline(item))
    return list(dict.fromkeys(tweet_ids))

browser_manager = BrowserManager()

# Predefined modern Windows Chrome User-Agents
USER_AGENTS = [

    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
]

def get_random_user_agent():
    return random.choice(USER_AGENTS)

def get_or_create_user_agent(username: str) -> str:
    username = username.strip().lower().replace("@", "")
    account = database.get_account(username)
    if account and account.get("user_agent"):
        return account["user_agent"]
    
    # Generate new UA and update db
    ua = get_random_user_agent()
    conn = database.get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE accounts SET user_agent = ? WHERE username = ?", (ua, username))
        conn.commit()
    finally:
        conn.close()
    return ua

# Keep track of active login processes to avoid duplicates
active_logins = {}

async def run_login_session(username: str):
    username = username.strip().lower().replace("@", "")
    session_file = os.path.join(SESSIONS_DIR, f"{username}.json")
    
    if username in active_logins:
        return False, "A login session is already active for this account."
        
    active_logins[username] = True
    chosen_ua = get_random_user_agent()
    database.add_account(username, status="pending", user_agent=chosen_ua)
    
    try:
        async with async_playwright() as p:
            # Launch headful browser so the user can interact
            browser = await p.chromium.launch(
                headless=False,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
            )
            increment_active_browsers()
            try:
                context = await browser.new_context(
                    user_agent=chosen_ua
                )
                await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                page = await context.new_page()
                await Stealth().apply_stealth_async(page)
                
                # Set a standard viewport
                await page.set_viewport_size({"width": 1280, "height": 800})
                
                # Navigate to login
                await page.goto("https://x.com/i/flow/login")
                
                # Poll page URL to check if user has successfully logged in
                timeout = 300 # 5 minutes timeout
                start_time = time.time()
                login_success = False
                display_name = username
                
                while time.time() - start_time < timeout:
                    await asyncio.sleep(1)
                    try:
                        # If page is closed
                        if page.is_closed():
                            break
                            
                        current_url = page.url
                        if "x.com/home" in current_url or "twitter.com/home" in current_url:
                            # Wait for cookies and storage state to settle
                            await asyncio.sleep(3)
                            await context.storage_state(path=session_file)
                            
                            # Try to extract the display name
                            try:
                                # The side navigation account switcher button contains the display name
                                # selector updated for standard twitter web UI
                                name_elem = await page.wait_for_selector('div[data-testid="SideNav_AccountSwitcher_Button"]', timeout=4000)
                                if name_elem:
                                    text_content = await name_elem.inner_text()
                                    if text_content:
                                        # Split by newline (first line is display name, second is @username)
                                        lines = [line.strip() for line in text_content.split("\n") if line.strip()]
                                        if lines:
                                            display_name = lines[0]
                            except Exception as e:
                                print(f"Could not extract display name: {e}")
                                
                            database.update_account_status(username, "active", display_name=display_name)
                            login_success = True
                            break
                    except Exception as e:
                        print(f"Error in polling loop: {e}")
                        break
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
                decrement_active_browsers()
            
            if login_success:
                return True, "Oturum başarıyla kaydedildi."
            else:
                # If they didn't succeed, mark status as error or delete if new
                account = database.get_account(username)
                if account and account["status"] == "pending":
                    database.delete_account(username)
                return False, "Giriş işlemi tamamlanamadı veya zaman aşımına uğradı."
                
    except Exception as e:
        database.update_account_status(username, "error")
        return False, f"Hata oluştu: {str(e)}"
    finally:
        if username in active_logins:
            del active_logins[username]

async def verify_session(username: str) -> bool:
    username = username.strip().lower().replace("@", "")
    try:
        client = TwitterHTTPClient(username)
        url = "https://x.com/i/api/graphql/xF6sXnKJfS2AOylzxRjf6A/DataSaverMode?variables=%7B%22device_id%22%3A%22Windows%2FChrome%22%7D"
        async with httpx.AsyncClient(timeout=10.0) as httpx_client:
            r = await httpx_client.get(
                url,
                headers=client.headers
            )
            if r.status_code == 200:
                data = r.json()
                if "data" in data and "viewer" in data["data"]:
                    database.update_account_status(username, "active")
                    return True
            print(f"Verify credentials failed for {username} with status {r.status_code}: {r.text}")
            database.update_account_status(username, "error")
            return False
    except Exception as e:
        print(f"Error verifying session for {username}: {e}")
        database.update_account_status(username, "error")
        return False

async def post_tweet_playwright(username: str, text: str, image_path: str = None, reply_to_url: str = None, page_instance = None) -> tuple[bool, str, str | None]:
    username = username.strip().lower().replace("@", "")
    session_file = os.path.join(SESSIONS_DIR, f"{username}.json")
    if not os.path.exists(session_file):
        database.update_account_status(username, "error")
        return False, "Oturum dosyası bulunamadı. Lütfen hesabı tekrar ekleyin.", None
        
    context_to_close = None
    page = page_instance
    
    # List to capture the created tweet rest_id from API responses
    captured_tweet_id = []
    
    try:
        if not page:
            browser = await browser_manager.get_browser()
            chosen_ua = get_or_create_user_agent(username)
            context = await browser.new_context(
                storage_state=session_file,
                user_agent=chosen_ua
            )
            await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            page = await context.new_page()
            await Stealth().apply_stealth_async(page)
            
            # Enable stylesheet, image, media, font blocking to make it extremely lightweight
            async def block_resources(route):
                req = route.request
                if req.resource_type in ["image", "media", "font", "stylesheet"] and not (image_path and req.resource_type == "image"):
                    await route.abort()
                else:
                    await route.continue_()
            await page.route("**/*", block_resources)
            context_to_close = context
            
        # Hook response event to capture the tweet rest_id
        async def on_response(response):
            if "CreateTweet" in response.url and response.request.method == "POST":
                try:
                    data = await response.json()
                    tweet_results = data.get("data", {}).get("create_tweet", {}).get("tweet_results", {}).get("result", {})
                    rest_id = tweet_results.get("rest_id")
                    if not rest_id:
                        rest_id = data.get("data", {}).get("create_tweet", {}).get("rest_id")
                    if rest_id:
                        captured_tweet_id.append(rest_id)
                except Exception:
                    pass
        
        page.on("response", on_response)
            
        # Navigate to compose or the tweet to reply to
        if reply_to_url:
            await page.goto(reply_to_url, timeout=30000)
        else:
            await page.goto("https://x.com/compose/post", timeout=30000)
        
        # Wait for editor
        editor = await page.wait_for_selector('div[data-testid="tweetTextarea_0"]', timeout=15000)
        if not editor:
            if context_to_close:
                await context_to_close.close()
            database.update_account_status(username, "error")
            return False, "Paylaşım kutusu bulunamadı.", None
            
        await editor.click(force=True)
        await page.keyboard.type(text)
        await page.wait_for_timeout(1000)
        
        # Handle media upload
        if image_path and os.path.exists(image_path):
            file_input = await page.wait_for_selector('input[data-testid="fileInput"]', timeout=5000)
            if file_input:
                await file_input.set_input_files(image_path)
                await page.wait_for_timeout(4000) # wait for upload
                
        # Click post button
        post_btn = await page.wait_for_selector('[data-testid="tweetButtonInline"], [data-testid="tweetButton"]', timeout=5000)
        if not post_btn:
            if context_to_close:
                await context_to_close.close()
            return False, "Paylaş butonu bulunamadı.", None
            
        # Force click using DOM evaluate to bypass overlays
        await page.evaluate('el => el.click()', post_btn)
        await page.wait_for_timeout(5000)
        
        tweet_url = None
        if captured_tweet_id:
            tweet_url = f"https://x.com/{username}/status/{captured_tweet_id[0]}"
            print(f"[{username}] Yakalanan Tweet URL'si: {tweet_url}")
            
        if context_to_close:
            await context_to_close.close()
            
        database.update_account_status(username, "active")
        print(f"[{username}] Gönderi başarıyla paylaşıldı (Playwright).")
        return True, "Paylaşım başarılı.", tweet_url
        
    except Exception as e:
        print(f"Playwright post failed for {username}: {e}")
        if context_to_close:
            try:
                await context_to_close.close()
            except Exception:
                pass
        if "timeout" not in str(e).lower():
            database.update_account_status(username, "error")
        return False, f"Paylaşım hatası: {str(e)}", None

async def like_tweet_playwright(username: str, tweet_id: str, page_instance = None) -> tuple[bool, str]:
    username = username.strip().lower().replace("@", "")
    session_file = os.path.join(SESSIONS_DIR, f"{username}.json")
    if not os.path.exists(session_file):
        database.update_account_status(username, "error")
        return False, "Oturum dosyası bulunamadı."
        
    context_to_close = None
    page = page_instance
    
    try:
        if not page:
            browser = await browser_manager.get_browser()
            chosen_ua = get_or_create_user_agent(username)
            context = await browser.new_context(
                storage_state=session_file,
                user_agent=chosen_ua
            )
            await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            page = await context.new_page()
            await Stealth().apply_stealth_async(page)
            
            # Enable request blocking
            async def block_resources(route):
                if route.request.resource_type in ["image", "media", "font", "stylesheet"]:
                    await route.abort()
                else:
                    await route.continue_()
            await page.route("**/*", block_resources)
            context_to_close = context
            
        # Navigate directly to the tweet status page
        url = f"https://x.com/i/status/{tweet_id}"
        await page.goto(url, timeout=25000)
        
        # Wait for like button
        like_btn = await page.wait_for_selector('[data-testid="like"]', timeout=10000)
        if not like_btn:
            # Maybe already liked? Check if "unlike" button exists
            unlike_btn = await page.query_selector('[data-testid="unlike"]')
            if unlike_btn:
                if context_to_close:
                    await context_to_close.close()
                print(f"[{username}] Tweet {tweet_id} zaten beğenilmiş (Playwright).")
                return True, "Tweet zaten beğenilmiş."
                
            if context_to_close:
                await context_to_close.close()
            return False, "Beğeni butonu bulunamadı."
            
        # Click like button
        await page.evaluate('el => el.click()', like_btn)
        await page.wait_for_timeout(2000)
        
        if context_to_close:
            await context_to_close.close()
            
        print(f"[{username}] Tweet {tweet_id} başarıyla beğenildi (Playwright).")
        return True, "Beğeni başarılı."
        
    except Exception as e:
        print(f"Playwright like failed for {username}: {e}")
        if context_to_close:
            try:
                await context_to_close.close()
            except Exception:
                pass
        return False, f"Beğeni hatası: {str(e)}"

async def retweet_tweet_playwright(username: str, tweet_id: str, page_instance = None) -> tuple[bool, str]:
    username = username.strip().lower().replace("@", "")
    session_file = os.path.join(SESSIONS_DIR, f"{username}.json")
    if not os.path.exists(session_file):
        database.update_account_status(username, "error")
        return False, "Oturum dosyası bulunamadı."
        
    context_to_close = None
    page = page_instance
    
    try:
        if not page:
            browser = await browser_manager.get_browser()
            chosen_ua = get_or_create_user_agent(username)
            context = await browser.new_context(
                storage_state=session_file,
                user_agent=chosen_ua
            )
            await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            page = await context.new_page()
            await Stealth().apply_stealth_async(page)
            
            # Enable request blocking
            async def block_resources(route):
                if route.request.resource_type in ["image", "media", "font", "stylesheet"]:
                    await route.abort()
                else:
                    await route.continue_()
            await page.route("**/*", block_resources)
            context_to_close = context
            
        # Navigate directly to the tweet status page
        url = f"https://x.com/i/status/{tweet_id}"
        await page.goto(url, timeout=25000)
        
        # Wait for retweet button
        retweet_btn = await page.wait_for_selector('[data-testid="retweet"]', timeout=10000)
        if not retweet_btn:
            # Maybe already retweeted? Check if "unretweet" button exists
            unretweet_btn = await page.query_selector('[data-testid="unretweet"]')
            if unretweet_btn:
                if context_to_close:
                    await context_to_close.close()
                print(f"[{username}] Tweet {tweet_id} zaten retweet edilmiş (Playwright).")
                return True, "Tweet zaten retweet edilmiş."
                
            if context_to_close:
                await context_to_close.close()
            return False, "Retweet butonu bulunamadı."
            
        # Click retweet button
        await page.evaluate('el => el.click()', retweet_btn)
        
        # Wait for retweet confirm popup button
        confirm_btn = await page.wait_for_selector('[data-testid="retweetConfirm"]', timeout=5000)
        if not confirm_btn:
            if context_to_close:
                await context_to_close.close()
            return False, "Retweet onay butonu bulunamadı."
            
        await page.evaluate('el => el.click()', confirm_btn)
        await page.wait_for_timeout(2000)
        
        if context_to_close:
            await context_to_close.close()
            
        print(f"[{username}] Tweet {tweet_id} başarıyla retweet edildi (Playwright).")
        return True, "Retweet başarılı."
        
    except Exception as e:
        print(f"Playwright retweet failed for {username}: {e}")
        if context_to_close:
            try:
                await context_to_close.close()
            except Exception:
                pass
        return False, f"Retweet hatası: {str(e)}"

async def post_tweet(username: str, text: str, image_path: str = None, reply_to_url: str = None, page_instance = None) -> tuple[bool, str, str | None]:
    return await post_tweet_playwright(username, text, image_path, reply_to_url, page_instance)

async def like_and_retweet_tweets(username: str, query_or_url: str, limit: int = 5, page_instance = None) -> tuple[int, int, str]:
    username = username.strip().lower().replace("@", "")
    liked_count = 0
    rt_count = 0
    
    try:
        client = TwitterHTTPClient(username)
        tweet_ids = []
        
        # 1. Check if the query_or_url is a direct status URL
        if query_or_url.startswith("http://") or query_or_url.startswith("https://"):
            match = re.search(r'/status/(\d+)', query_or_url)
            if not match:
                return 0, 0, "Tweet linki geçersiz, status ID bulunamadı."
            tweet_ids = [match.group(1)]
        else:
            # 2. It is a search query. Call SearchTimeline via HTTP
            query_id = GRAPHQL_QUERY_IDS.get("SearchTimeline")
            url = f"https://x.com/i/api/graphql/{query_id}/SearchTimeline"
            
            variables = {
                "rawQuery": query_or_url,
                "count": 20,
                "querySource": "typed_query",
                "product": "Latest"
            }
            
            payload = {
                "variables": variables,
                "features": {
                    "blue_business_profile_image_shape_enabled": True,
                    "responsive_web_graphql_exclude_directive_enabled": True,
                    "verified_phone_label_enabled": False,
                    "responsive_web_graphql_timeline_navigation_enabled": True,
                    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
                    "tweetypie_unmention_optimization_enabled": True,
                    "vibe_api_enabled": True,
                    "responsive_web_edit_tweet_api_enabled": True,
                    "graphql_is_translatable_rweb_tweet_by_key_query_enabled": True,
                    "view_counts_everywhere_api_enabled": True,
                    "longform_notetweets_consumption_enabled": True,
                    "tweet_awards_web_tipping_enabled": False,
                    "freedom_of_speech_not_reach_fetch_enabled": True,
                    "standardized_nudges_misinfo": True,
                    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
                    "interactive_text_enabled": True,
                    "responsive_web_text_direction_annotations_enabled": False,
                    "responsive_web_enhance_cards_enabled": False
                }
            }
            
            async with httpx.AsyncClient(timeout=15.0) as httpx_client:
                r = await httpx_client.post(
                    url,
                    json=payload,
                    headers=client.headers
                )
                r.raise_for_status()
                data = r.json()
                
            tweet_ids = extract_tweet_ids_from_timeline(data)
            print(f"[SearchTimeline] Extracted {len(tweet_ids)} tweet IDs for query '{query_or_url}': {tweet_ids}")
            
        if not tweet_ids:
            return 0, 0, f"Aramada beğenecek tweet bulunamadı."
            
        for tid in tweet_ids[:limit]:
            # Like via Playwright
            l_ok, l_msg = await like_tweet_playwright(username, tid, page_instance)
            if l_ok:
                liked_count += 1
            await asyncio.sleep(random.uniform(1.0, 2.0))
            
            # Retweet via Playwright
            r_ok, r_msg = await retweet_tweet_playwright(username, tid, page_instance)
            if r_ok:
                rt_count += 1
            await asyncio.sleep(random.uniform(1.5, 3.0))
            
        status_msg = f"Etkileşim tamamlandı: {liked_count} Beğeni ve {rt_count} RT başarıyla uygulandı."
        return liked_count, rt_count, status_msg
            
    except Exception as e:
        print(f"Error in like_and_retweet_tweets for {username}: {e}")
        if "401" in str(e) or "403" in str(e):
            database.update_account_status(username, "error")
        return liked_count, rt_count, f"Etkileşim hatası: {str(e)}"
