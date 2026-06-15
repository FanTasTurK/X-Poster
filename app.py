import sys
import asyncio

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import os
import shutil
from fastapi import FastAPI, Request, Form, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

import database
import poster
from playwright_stealth import Stealth

# Initialize directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOADS_DIR, exist_ok=True)
LOOP_IMAGES_DIR = os.path.join(BASE_DIR, "loop_images")
os.makedirs(LOOP_IMAGES_DIR, exist_ok=True)

# Initialize database
database.init_db()

class LoopStatus:
    def __init__(self, texts, loop_count, delay, target_usernames, reply_to_url=None, use_random_image=False):
        self.texts = [t.strip() for t in texts if t.strip()]
        self.loop_count = loop_count
        self.delay = delay
        self.target_usernames = target_usernames
        self.reply_to_url = reply_to_url
        self.use_random_image = use_random_image
        self.current_loop = 1
        self.current_text_index = 0
        self.current_text = ""
        self.status = "running" # 'running', 'sleeping', 'cancelled', 'completed'
        self.next_action_time = 0
        self.task = None
        self.cancel_event = asyncio.Event()
        self.playwright_instance = None
        self.browsers = {}
        self.contexts = {}
        self.pages = {}

class LoopManager:
    def __init__(self):
        self.active_loops = {} # dict of LoopStatus

    def get_status(self):
        if not self.active_loops:
            return None
        loop_id, status = list(self.active_loops.items())[0]
        remaining_sleep = max(0, int(status.next_action_time - asyncio.get_event_loop().time())) if status.status == "sleeping" else 0
        return {
            "loop_id": loop_id,
            "current_loop": status.current_loop,
            "total_loops": status.loop_count,
            "current_text_index": status.current_text_index + 1,
            "total_texts": len(status.texts),
            "current_text": status.current_text,
            "status": status.status,
            "remaining_sleep": remaining_sleep
        }

    def cancel_all(self):
        for loop_id, status in list(self.active_loops.items()):
            status.cancel_event.set()
            if status.task:
                status.task.cancel()
        self.active_loops.clear()

loop_manager = LoopManager()

class EngageStatus:
    def __init__(self, query_or_url, limit, interval_mins, target_usernames):
        self.query_or_url = query_or_url.strip()
        self.limit = limit
        self.interval_mins = interval_mins
        self.target_usernames = target_usernames
        self.status = "running" # 'running', 'sleeping', 'cancelled', 'completed'
        self.next_run_time = 0
        self.task = None
        self.cancel_event = asyncio.Event()

class EngageManager:
    def __init__(self):
        self.active_engages = {} # dict of EngageStatus

    def get_status(self):
        if not self.active_engages:
            return None
        engage_id, status = list(self.active_engages.items())[0]
        remaining_sleep = max(0, int(status.next_run_time - asyncio.get_event_loop().time())) if status.status == "sleeping" else 0
        return {
            "engage_id": engage_id,
            "query_or_url": status.query_or_url,
            "limit": status.limit,
            "interval_mins": status.interval_mins,
            "status": status.status,
            "remaining_sleep": remaining_sleep
        }

    def cancel_all(self):
        for engage_id, status in list(self.active_engages.items()):
            status.cancel_event.set()
            if status.task:
                status.task.cancel()
        self.active_engages.clear()

engage_manager = EngageManager()

synergy_enabled = True

def load_concurrency_settings():
    try:
        post_lim = int(database.get_setting("posting_concurrency_limit", 5))
        eng_lim = int(database.get_setting("engage_concurrency_limit", 3))
        stagger_delay = int(database.get_setting("staggered_delay_ms", 2000))
        syn_lim = int(database.get_setting("synergy_concurrency_limit", 2))
        syn_delay = int(database.get_setting("synergy_delay_ms", 15000))
    except Exception:
        post_lim = 5
        eng_lim = 3
        stagger_delay = 2000
        syn_lim = 2
        syn_delay = 15000
    return post_lim, eng_lim, stagger_delay, syn_lim, syn_delay

posting_concurrency_limit, engage_concurrency_limit, staggered_delay_ms, synergy_concurrency_limit, synergy_delay_ms = load_concurrency_settings()

async def run_loop_posting_task(loop_id: str, status: LoopStatus):
    from playwright.async_api import async_playwright
    
    try:
        if not status.texts:
            status.status = "completed"
            return
            
        # Initialize Playwright and open browsers for all target accounts to reuse them
        status.playwright_instance = await async_playwright().start()
        
        async def launch_account_browser(username):
            session_file = os.path.join(poster.SESSIONS_DIR, f"{username}.json")
            if not os.path.exists(session_file):
                return
            browser = None
            try:
                browser = await status.playwright_instance.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
                )
                poster.increment_active_browsers()
                chosen_ua = poster.get_or_create_user_agent(username)
                context = await browser.new_context(
                    storage_state=session_file,
                    user_agent=chosen_ua
                )
                await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                page = await context.new_page()
                await Stealth().apply_stealth_async(page)
                
                # Enable request routing/blocking
                async def block_unnecessary_requests(route):
                    url = route.request.url.lower()
                    resource_type = route.request.resource_type
                    if resource_type in ["image", "media", "font"] or \
                       any(keyword in url for keyword in ["analytics", "telemetry", "tracking", "google-analytics", "doubleclick", "ads-twitter", "facebook.net"]):
                        await route.abort()
                    else:
                        await route.continue_()
                
                await page.route("**/*", block_unnecessary_requests)
                
                status.browsers[username] = browser
                status.contexts[username] = context
                status.pages[username] = page
            except Exception as e:
                print(f"Error pre-launching browser for {username}: {e}")
                if browser:
                    try:
                        await browser.close()
                    except Exception:
                        pass
                    poster.decrement_active_browsers()
                
        # Launch them with a staggered delay at startup to prevent network spikes
        for u in status.target_usernames:
            asyncio.create_task(launch_account_browser(u))
            await asyncio.sleep(staggered_delay_ms / 1000.0)
            
        for loop_idx in range(1, status.loop_count + 1):
            status.current_loop = loop_idx
            
            for text_idx, text in enumerate(status.texts):
                if status.cancel_event.is_set():
                    status.status = "cancelled"
                    return
                    
                status.current_text_index = text_idx
                status.current_text = text
                status.status = "running"
                
                # Determine if we should attach a random image from loop_images folder
                selected_image = None
                if status.use_random_image:
                    import glob
                    import random
                    image_extensions = ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif"]
                    all_images = []
                    for ext in image_extensions:
                        all_images.extend(glob.glob(os.path.join(LOOP_IMAGES_DIR, ext)))
                        all_images.extend(glob.glob(os.path.join(LOOP_IMAGES_DIR, ext.upper())))
                    all_images = list(set(all_images))
                    if all_images:
                        selected_image = random.choice(all_images)
                        print(f"Selected random image for loop tweet: {selected_image}")
                    else:
                        print("No images found in loop_images directory even though use_random_image is enabled.")

                # Create post record in DB to log
                post_id = database.create_post(text, selected_image, status.reply_to_url)
                
                # Post to each account in parallel (limited by configuration)
                semaphore = asyncio.Semaphore(posting_concurrency_limit)
                
                async def post_to_account_task(username):
                    if status.cancel_event.is_set():
                        return
                    
                    async with semaphore:
                        if status.cancel_event.is_set():
                            return
                            
                        database.add_post_log(post_id, username, "sending")
                        
                        if status.cancel_event.is_set():
                            return
                            
                        # Retrieve reused page instance (if not launched due to startup error, it falls back to on-the-fly)
                        page_instance = status.pages.get(username)
                        
                        # Attempt tweet post
                        success, message, tweet_url = await poster.post_tweet(username, text, selected_image, status.reply_to_url, page_instance=page_instance)
                        
                        if success:
                            database.add_post_log(post_id, username, "success")
                            if synergy_enabled and tweet_url:
                                await queue_synergy_tasks(tweet_url, username, status.target_usernames)
                        else:
                            database.add_post_log(post_id, username, "failed", message)

                # Create tasks for all selected accounts and run in parallel
                tasks = [asyncio.create_task(post_to_account_task(u)) for u in status.target_usernames]
                await asyncio.gather(*tasks)
                        
                # Delay between tweets if not the last item of the last loop
                is_last_text = (text_idx == len(status.texts) - 1)
                is_last_loop = (loop_idx == status.loop_count)
                
                if not (is_last_text and is_last_loop):
                    status.status = "sleeping"
                    status.next_action_time = asyncio.get_event_loop().time() + status.delay
                    
                    # Sleep in small steps to remain responsive to cancel/stop requests
                    elapsed = 0.0
                    sleep_interval = 1.0
                    while elapsed < status.delay:
                        if status.cancel_event.is_set():
                            status.status = "cancelled"
                            return
                        await asyncio.sleep(sleep_interval)
                        elapsed += sleep_interval
                        
        status.status = "completed"
    except asyncio.CancelledError:
        status.status = "cancelled"
    except Exception as e:
        print(f"Error in loop posting task: {e}")
        status.status = "error"
    finally:
        # Clean up and close all persistent browser pages
        for username, browser in list(status.browsers.items()):
            try:
                await browser.close()
            except Exception as e:
                print(f"Error closing browser for {username}: {e}")
            finally:
                poster.decrement_active_browsers()
        status.browsers.clear()
        status.contexts.clear()
        status.pages.clear()
        
        if status.playwright_instance:
            try:
                await status.playwright_instance.stop()
            except Exception as e:
                print(f"Error stopping playwright: {e}")
                
        # Remove from loop_manager after it finishes or cancels
        if loop_id in loop_manager.active_loops:
            del loop_manager.active_loops[loop_id]

async def run_engage_loop_task(engage_id: str, status: EngageStatus):
    try:
        while not status.cancel_event.is_set():
            status.status = "running"
            
            post_content = f"[Oto Beğeni/RT] {status.query_or_url}"
            post_id = database.create_post(post_content, None, None)
            
            # Use Semaphore based on configuration
            semaphore = asyncio.Semaphore(engage_concurrency_limit)
            
            async def run_single_engage(username):
                if status.cancel_event.is_set():
                    return
                async with semaphore:
                    if status.cancel_event.is_set():
                        return
                    
                    database.add_post_log(post_id, username, "sending")
                    
                    try:
                        liked, rted, msg = await poster.like_and_retweet_tweets(username, status.query_or_url, status.limit)
                        # Store status message in database error_message field
                        if "Etkileşim hatası" in msg or "Oturum geçersiz" in msg or "Oturum dosyası bulunamadı" in msg:
                            database.add_post_log(post_id, username, "failed", msg)
                        else:
                            database.add_post_log(post_id, username, "success", msg)
                    except Exception as e:
                        database.add_post_log(post_id, username, "failed", str(e))
            
            tasks = [asyncio.create_task(run_single_engage(u)) for u in status.target_usernames]
            await asyncio.gather(*tasks)
            
            if status.cancel_event.is_set():
                status.status = "cancelled"
                break
                
            status.status = "sleeping"
            sleep_duration = status.interval_mins * 60
            status.next_run_time = asyncio.get_event_loop().time() + sleep_duration
            
            elapsed = 0.0
            sleep_interval = 1.0
            while elapsed < sleep_duration:
                if status.cancel_event.is_set():
                    status.status = "cancelled"
                    return
                await asyncio.sleep(sleep_interval)
                elapsed += sleep_interval
                
        status.status = "completed"
    except asyncio.CancelledError:
        status.status = "cancelled"
    except Exception as e:
        print(f"Error in engage loop task: {e}")
        status.status = "error"
    finally:
        if engage_id in engage_manager.active_engages:
            del engage_manager.active_engages[engage_id]

synergy_queue = asyncio.Queue()
active_synergy_workers = []

async def synergy_worker(worker_id):
    import random
    print(f"Synergy worker {worker_id} started.")
    try:
        while True:
            username, tweet_url, post_id = await synergy_queue.get()
            try:
                print(f"[Worker {worker_id}] Starting interaction for {username} on {tweet_url}")
                liked, rted, msg = await poster.like_and_retweet_tweets(username, tweet_url, limit=1)
                
                if "Etkileşim hatası" in msg or "Oturum geçersiz" in msg or "Oturum dosyası bulunamadı" in msg:
                    database.add_post_log(post_id, username, "failed", msg)
                else:
                    database.add_post_log(post_id, username, "success", msg)
                
                delay_sec = synergy_delay_ms / 1000.0
                actual_delay = max(1.0, delay_sec + random.uniform(-2.0, 2.0))
                print(f"[Worker {worker_id}] Interaction done for {username}. Sleeping for {actual_delay:.1f}s...")
                await asyncio.sleep(actual_delay)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"Error in synergy worker {worker_id}: {e}")
            finally:
                synergy_queue.task_done()
    except asyncio.CancelledError:
        print(f"Synergy worker {worker_id} cancelled.")

async def start_synergy_workers():
    global active_synergy_workers
    for task in active_synergy_workers:
        task.cancel()
    active_synergy_workers.clear()
    
    for i in range(synergy_concurrency_limit):
        task = asyncio.create_task(synergy_worker(i))
        active_synergy_workers.append(task)
    print(f"Started {synergy_concurrency_limit} synergy workers.")

async def queue_synergy_tasks(tweet_url: str, posting_username: str, target_usernames: list[str]):
    interaction_accounts = [u for u in target_usernames if u != posting_username]
    if not interaction_accounts:
        return
        
    print(f"Queueing synergy auto-like & RT for tweet: {tweet_url} by accounts: {interaction_accounts}")
    post_content = f"[Sinerji Beğeni/RT] {tweet_url}"
    post_id = database.create_post(post_content, None, None)
    
    for username in interaction_accounts:
        database.add_post_log(post_id, username, "sending")
        await synergy_queue.put((username, tweet_url, post_id))

from fastapi.exceptions import RequestValidationError

app = FastAPI(title="X-Auto-Poster API")

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    import logging
    err_detail = exc.errors()
    logging.error(f"Validation Error: {err_detail}")
    print(f"Validation Error: {err_detail}")
    return JSONResponse(
        status_code=422,
        content={"detail": err_detail, "message": "Gönderilen veriler geçersiz."}
    )

@app.on_event("startup")
async def startup_event():
    database.sync_database_with_sessions()
    database.set_setting("active_browsers_count", 0)
    asyncio.create_task(poster.fetch_graphql_query_ids())
    await start_synergy_workers()
    
    # Auto-open web browser
    try:
        import webbrowser
        async def open_browser_delayed():
            await asyncio.sleep(1.0)
            webbrowser.open("http://127.0.0.1:8000")
        asyncio.create_task(open_browser_delayed())
    except Exception as e:
        print(f"Error opening browser automatically: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    await poster.browser_manager.close_browser()

# Mount static and templates
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

class AccountAddRequest(BaseModel):
    username: str

@app.get("/", response_class=HTMLResponse)
async def read_index(request: Request):
    return templates.TemplateResponse(request, "index.html", {})

@app.get("/api/accounts")
async def get_accounts():
    accounts = database.get_accounts()
    return accounts

@app.get("/api/status/stats")
async def get_system_stats():
    return JSONResponse(
        content={
            "active_browsers": poster.get_active_browsers_count(),
            "successful_posts": database.get_successful_posts_count()
        },
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
    )


@app.post("/api/accounts/add")
async def add_account(req: AccountAddRequest, background_tasks: BackgroundTasks):
    username = req.username.strip().lower().replace("@", "")
    if not username:
        raise HTTPException(status_code=400, detail="Kullanıcı adı geçersiz.")
        
    # Check if already active login
    if username in poster.active_logins:
        return {"success": False, "message": "Bu hesap için giriş işlemi zaten devam ediyor."}
        
    # Spawn background task to open headful browser and capture login
    background_tasks.add_task(poster.run_login_session, username)
    
    return {"success": True, "message": "Giriş penceresi açılıyor. Lütfen açılan tarayıcıdan giriş yapın."}

@app.delete("/api/accounts/{username}")
async def delete_account(username: str):
    username = username.strip().lower().replace("@", "")
    
    # Delete from DB
    database.delete_account(username)
    
    # Delete session file if exists
    session_file = os.path.join(poster.SESSIONS_DIR, f"{username}.json")
    if os.path.exists(session_file):
        try:
            os.remove(session_file)
        except Exception as e:
            print(f"Error deleting session file: {e}")
            
    return {"success": True, "message": "Hesap silindi."}

@app.post("/api/accounts/{username}/verify")
async def verify_account(username: str, background_tasks: BackgroundTasks):
    username = username.strip().lower().replace("@", "")
    
    # Quick session verification in background
    async def verify_task():
        await poster.verify_session(username)
        
    background_tasks.add_task(verify_task)
    return {"success": True, "message": "Doğrulama işlemi başlatıldı."}

async def sequential_posting_task(post_id: int, text: str, image_path: str | None, reply_to_url: str | None, target_usernames: list[str]):
    # Post to each account in parallel (limited by configuration)
    semaphore = asyncio.Semaphore(posting_concurrency_limit)
    
    async def post_to_account(username):
        async with semaphore:
            database.add_post_log(post_id, username, "sending")
            
            # Attempt tweet post directly (login verification is handled inside post_tweet)
            success, message, tweet_url = await poster.post_tweet(username, text, image_path, reply_to_url)
            
            if success:
                database.add_post_log(post_id, username, "success")
                if synergy_enabled and tweet_url:
                    await queue_synergy_tasks(tweet_url, username, target_usernames)
            else:
                database.add_post_log(post_id, username, "failed", message)

    # Launch parallel tasks
    tasks = [asyncio.create_task(post_to_account(u)) for u in target_usernames]
    await asyncio.gather(*tasks)
        
    # Cleanup uploaded file if it exists
    if image_path and os.path.exists(image_path):
        try:
            os.remove(image_path)
        except Exception as e:
            print(f"Error cleaning up image {image_path}: {e}")

@app.post("/api/post")
async def create_post(
    background_tasks: BackgroundTasks,
    text: str = Form(...),
    accounts: str = Form(...), # comma separated usernames or "all"
    reply_to_url: str = Form(None),
    image: UploadFile = File(None)
):
    text = text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Tweet metni boş olamaz.")
        
    # Get target accounts
    all_accounts = database.get_accounts()
    active_accounts = [a["username"] for a in all_accounts if a["status"] == "active"]
    
    if not active_accounts:
        raise HTTPException(status_code=400, detail="Paylaşım yapacak aktif (giriş yapılmış) hesap bulunamadı.")
        
    target_usernames = []
    if accounts == "all":
        target_usernames = active_accounts
    else:
        selected = [a.strip().lower().replace("@", "") for a in accounts.split(",") if a.strip()]
        target_usernames = [u for u in selected if u in active_accounts]
        
    if not target_usernames:
        raise HTTPException(status_code=400, detail="Seçilen geçerli veya aktif hesap bulunamadı.")
        
    # Handle image upload if present
    saved_image_path = None
    if image and image.filename:
        # Save temp file
        file_ext = os.path.splitext(image.filename)[1]
        temp_filename = f"temp_{int(asyncio.get_event_loop().time())}{file_ext}"
        saved_image_path = os.path.join(UPLOADS_DIR, temp_filename)
        
        with open(saved_image_path, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
            
    # Save post record in DB
    post_id = database.create_post(text, saved_image_path, reply_to_url)
    
    # Spawn background worker for sequential posting
    background_tasks.add_task(
        sequential_posting_task,
        post_id,
        text,
        saved_image_path,
        reply_to_url,
        target_usernames
    )
    
    return {
        "success": True, 
        "message": f"{len(target_usernames)} hesap için paylaşım sıraya alındı.",
        "post_id": post_id
    }

@app.get("/api/logs")
async def get_logs():
    logs = database.get_logs()
    return logs

@app.delete("/api/logs")
async def delete_logs():
    database.clear_logs()
    return {"success": True, "message": "Loglar başarıyla temizlendi."}

class LoopPostRequest(BaseModel):
    texts: list[str]
    loop_count: int
    delay: int
    accounts: str # comma-separated list of usernames
    reply_to_url: str | None = None
    use_random_image: bool = False

@app.post("/api/post/loop")
async def start_loop(req: LoopPostRequest):
    # Verify we have active accounts
    all_accounts = database.get_accounts()
    active_accounts = [a["username"] for a in all_accounts if a["status"] == "active"]
    
    if not active_accounts:
        raise HTTPException(status_code=400, detail="Paylaşım yapacak aktif (giriş yapılmış) hesap bulunamadı.")
        
    target_usernames = []
    if req.accounts == "all":
        target_usernames = active_accounts
    else:
        selected = [a.strip().lower().replace("@", "") for a in req.accounts.split(",") if a.strip()]
        target_usernames = [u for u in selected if u in active_accounts]
        
    if not target_usernames:
        raise HTTPException(status_code=400, detail="Seçilen geçerli veya aktif hesap bulunamadı.")
        
    # Cancel any existing loop first
    loop_manager.cancel_all()
    
    # Filter empty lines
    clean_texts = [t.strip() for t in req.texts if t.strip()]
    if not clean_texts:
        raise HTTPException(status_code=400, detail="Paylaşılacak metin listesi boş olamaz.")
        
    # Save loop settings to database for persistence
    database.set_setting("loop_tweets_text", "\n".join(req.texts))
    database.set_setting("loop_tweets_loop_count", req.loop_count)
    database.set_setting("loop_tweets_delay", req.delay)
    database.set_setting("loop_tweets_reply_to_url", req.reply_to_url or "")
    database.set_setting("loop_tweets_use_random_image", "1" if req.use_random_image else "0")

    loop_id = f"loop_{int(asyncio.get_event_loop().time())}"
    status = LoopStatus(clean_texts, req.loop_count, req.delay, target_usernames, req.reply_to_url, req.use_random_image)

    # Spawn background task
    task = asyncio.create_task(run_loop_posting_task(loop_id, status))
    status.task = task
    
    loop_manager.active_loops[loop_id] = status
    
    return {"success": True, "message": "Döngülü paylaşım başlatıldı.", "loop_id": loop_id}

@app.get("/api/post/loop/status")
async def get_loop_status():
    status = loop_manager.get_status()
    if status is None:
        return {"active": False}
    return {"active": True, "status": status}

@app.post("/api/post/loop/cancel")
async def cancel_loop():
    loop_manager.cancel_all()
    return {"success": True, "message": "Aktif döngüler durduruldu."}

class EngageStartRequest(BaseModel):
    query_or_url: str
    limit: int
    interval_mins: int
    accounts: str

@app.post("/api/engage/start")
async def start_engage(req: EngageStartRequest):
    all_accounts = database.get_accounts()
    active_accounts = [a["username"] for a in all_accounts if a["status"] == "active"]
    
    if not active_accounts:
        raise HTTPException(status_code=400, detail="Etkileşim yapacak aktif (giriş yapılmış) hesap bulunamadı.")
        
    target_usernames = []
    if req.accounts == "all":
        target_usernames = active_accounts
    else:
        selected = [a.strip().lower().replace("@", "") for a in req.accounts.split(",") if a.strip()]
        target_usernames = [u for u in selected if u in active_accounts]
        
    if not target_usernames:
        raise HTTPException(status_code=400, detail="Seçilen geçerli veya aktif hesap bulunamadı.")
        
    engage_manager.cancel_all()
    
    query = req.query_or_url.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Hashtag veya Link boş olamaz.")
        
    engage_id = f"engage_{int(asyncio.get_event_loop().time())}"
    status = EngageStatus(query, req.limit, req.interval_mins, target_usernames)
    
    task = asyncio.create_task(run_engage_loop_task(engage_id, status))
    status.task = task
    
    engage_manager.active_engages[engage_id] = status
    
    return {"success": True, "message": "Oto Beğeni & RT görevi başlatıldı.", "engage_id": engage_id}

@app.get("/api/engage/status")
async def get_engage_status():
    status = engage_manager.get_status()
    if status is None:
        return {"active": False}
    return {"active": True, "status": status}

@app.post("/api/engage/cancel")
async def cancel_engage():
    engage_manager.cancel_all()
    return {"success": True, "message": "Oto Beğeni & RT görevi durduruldu."}

class SynergySettingsRequest(BaseModel):
    enabled: bool

@app.get("/api/settings/synergy")
async def get_synergy_settings():
    return {"enabled": synergy_enabled}

@app.post("/api/settings/synergy")
async def update_synergy_settings(req: SynergySettingsRequest):
    global synergy_enabled
    synergy_enabled = req.enabled
    status_str = "aktif" if synergy_enabled else "pasif"
    return {"success": True, "message": f"Sinerji modu {status_str} hale getirildi."}

class ConcurrencySettingsRequest(BaseModel):
    posting_limit: int
    engage_limit: int
    staggered_delay_ms: int
    synergy_limit: int
    synergy_delay_ms: int

@app.get("/api/settings/concurrency")
async def get_concurrency_settings():
    return {
        "posting_limit": posting_concurrency_limit,
        "engage_limit": engage_concurrency_limit,
        "staggered_delay_ms": staggered_delay_ms,
        "synergy_limit": synergy_concurrency_limit,
        "synergy_delay_ms": synergy_delay_ms
    }

@app.post("/api/settings/concurrency")
async def update_concurrency_settings(req: ConcurrencySettingsRequest):
    global posting_concurrency_limit, engage_concurrency_limit, staggered_delay_ms, synergy_concurrency_limit, synergy_delay_ms
    
    if req.posting_limit < 1 or req.engage_limit < 1 or req.synergy_limit < 1 or req.staggered_delay_ms < 0 or req.synergy_delay_ms < 0:
        raise HTTPException(status_code=400, detail="Limitler 1'den küçük olamaz. Gecikme süreleri negatif olamaz.")
        
    posting_concurrency_limit = req.posting_limit
    engage_concurrency_limit = req.engage_limit
    staggered_delay_ms = req.staggered_delay_ms
    synergy_concurrency_limit = req.synergy_limit
    synergy_delay_ms = req.synergy_delay_ms
    
    database.set_setting("posting_concurrency_limit", posting_concurrency_limit)
    database.set_setting("engage_concurrency_limit", engage_concurrency_limit)
    database.set_setting("staggered_delay_ms", staggered_delay_ms)
    database.set_setting("synergy_concurrency_limit", synergy_concurrency_limit)
    database.set_setting("synergy_delay_ms", synergy_delay_ms)
    
    await start_synergy_workers()
    
    return {"success": True, "message": "Sistem ayarları başarıyla güncellendi."}

@app.get("/api/settings/loop_config")
async def get_loop_config():
    return {
        "texts": database.get_setting("loop_tweets_text", ""),
        "loop_count": int(database.get_setting("loop_tweets_loop_count", 1)),
        "delay": int(database.get_setting("loop_tweets_delay", 60)),
        "reply_to_url": database.get_setting("loop_tweets_reply_to_url", ""),
        "use_random_image": database.get_setting("loop_tweets_use_random_image", "0") == "1"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
