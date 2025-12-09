# crawler.py
import json
import logging
import random
import re
import time
from pathlib import Path
from typing import List, Dict, Optional, Any
from urllib.parse import urljoin, urlparse, urlsplit
from playwright.sync_api import sync_playwright
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from dataclasses import asdict

from models import MediaFile, CommentNode, PostRecord

# --------------------- Configuration ---------------------
DATA_DIR = Path("data")
AUDIO_DIR = Path("audio")
IMAGES_DIR = Path("images")

REQUEST_TIMEOUT = 15
MIN_DELAY = 1.0
MAX_DELAY = 3.0

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept-Language": "vi,en;q=0.9",
}

COMMENT_LIST_URL = "https://id.tuoitre.vn/api/getlist-comment.api"
POST_REACTION_URL = "https://s5.tuoitre.vn/showvote-reaction.htm"

COMMENT_REACT_MAP = {
    "1": "like", "3": "love", "5": "haha",
    "7": "sad", "9": "wow", "11": "angry",
}

# --------------------- HTTP Client ---------------------
class HttpClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def get(self, url: str, **kwargs) -> Optional[requests.Response]:
        try:
            r = self.session.get(url, timeout=REQUEST_TIMEOUT, **kwargs)
            r.raise_for_status()
            time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
            return r
        except Exception as e:
            logging.warning("GET failed %s: %s", url, e)
            return None

# --------------------- Helpers ---------------------
def ensure_dirs():
    for d in (DATA_DIR, AUDIO_DIR, IMAGES_DIR):
        d.mkdir(exist_ok=True, parents=True)

def sanitize_filename(name: str) -> str:
    return re.sub(r"[^\w\-.]+", "_", name)

def download_file(client: HttpClient, url: str, path: Path) -> bool:
    if url.startswith("data:"):
        logging.info("Skipping inline base64 image: %s", url[:50] + "...")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with client.session.get(url, stream=True, timeout=REQUEST_TIMEOUT) as r:
            r.raise_for_status()
            if "text/html" in r.headers.get("Content-Type", ""):
                logging.warning("URL returned HTML, skipping: %s", url)
                return False
            with open(path, "wb") as f:
                for chunk in r.iter_content(8192):
                    if chunk:
                        f.write(chunk)
        return True
    except Exception as e:
        logging.warning("Failed to download %s: %s", url, e)
        return False

def extract_post_id(url: str) -> Optional[str]:
    m = re.search(r"-(\d+)\.htm$", url)
    if m:
        return m.group(1)
    # Fallback: extract numeric ID from query params if needed
    query_id = re.search(r"id=(\d+)", url)
    if query_id:
        return query_id.group(1)
    logging.warning("Cannot extract post ID from URL: %s", url)
    return None

# --------------------- Comments ---------------------
def parse_comment(raw: Dict[str, Any]) -> CommentNode:
    reactions = {COMMENT_REACT_MAP.get(str(k), str(k)): int(v) for k, v in (raw.get("reactions") or {}).items()}
    replies = [parse_comment(ch) for ch in (raw.get("child_comments") or [])]
    return CommentNode(
        commentId=str(raw.get("id", "")),
        author=raw.get("sender_fullname"),
        text=raw.get("content", ""),
        date=raw.get("published_date"),
        reactions=reactions,
        replies=replies
    )

def fetch_comments(client: HttpClient, post_id: str, max_pages=20) -> List[CommentNode]:
    comments: List[CommentNode] = []
    for page in range(1, max_pages + 1):
        r = client.get(COMMENT_LIST_URL, params={
            "objId": post_id, "objType": 1, "pageindex": page, "pagesize": 20,
        })
        if not r:
            break
        try:
            js = r.json()
            rows = js.get("Data") or []
            if isinstance(rows, str):
                rows = json.loads(rows)
            for c in rows:
                if str(c.get("parent_id", "0")) == "0":
                    comments.append(parse_comment(c))
            if len(rows) < 20:
                break
        except json.JSONDecodeError as e:
            logging.warning("JSON decode failed for comments page %d: %s", page, e)
            break
        except Exception as e:
            logging.warning("Failed to parse comments page %d: %s", page, e)
            break
    return comments

# --------------------- Reactions ---------------------
def fetch_post_reactions(client: HttpClient, post_id: str) -> Dict[str, int]:
    r = client.get(POST_REACTION_URL, params={"newsid": post_id, "m": "viewreact"})
    if not r:
        return {}
    try:
        js = r.json()
        data = js.get("Data") or []
        reactions = {}
        for item in data:
            rtype = item.get("Type")
            votes = item.get("TotalVotes", 0)
            # Map all types safely
            if rtype == 1:
                reactions["like"] = votes
            elif rtype == 2:
                reactions["star"] = votes
            elif rtype == 3:
                reactions["love"] = votes
            elif rtype == 5:
                reactions["haha"] = votes
            elif rtype == 7:
                reactions["sad"] = votes
            elif rtype == 9:
                reactions["wow"] = votes
            elif rtype == 11:
                reactions["angry"] = votes
        return reactions
    except Exception as e:
        logging.warning("Failed to parse reactions for %s: %s", post_id, e)
        return {}

# --------------------- Audio Helpers ---------------------
def is_valid_audio(url: str) -> bool:
    if not url:
        return False
    path = urlsplit(url).path
    return path.lower().endswith((".mp3", ".m4a", ".wav"))

def fetch_audio_static(soup: BeautifulSoup, base_url: str) -> str | None:
    """Try to get audio URL from static HTML."""
    # <audio> tags
    for audio_tag in soup.find_all("audio"):
        src = audio_tag.get("src")
        if src and is_valid_audio(src):
            return urljoin(base_url, src)
        source_tag = audio_tag.find("source")
        if source_tag:
            src2 = source_tag.get("src")
            if src2 and is_valid_audio(src2):
                return urljoin(base_url, src2)
    # <div class="audioplayer">
    for div in soup.find_all("div", class_="audioplayer"):
        file_url = div.get("data-file")
        if file_url and is_valid_audio(file_url):
            return urljoin(base_url, file_url)
    # <a> links
    for a in soup.find_all("a", href=True):
        if is_valid_audio(a["href"]):
            return urljoin(base_url, a["href"])
    # meta og:audio
    for meta_attr in [{"property": "og:audio"}, {"name": "og:audio"}]:
        meta = soup.find("meta", attrs=meta_attr)
        content = meta.get("content") if meta else None
        if content and is_valid_audio(content):
            return urljoin(base_url, content)
    return None

def fetch_audio_dynamic(url: str) -> str | None:
    """Try fetching dynamically loaded audio using Playwright for up to 30 seconds."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            try:
                # Try to load page and wait for audio element for up to 30s
                page.goto(url, timeout=20000)  # 30s page load timeout
                page.wait_for_selector("div.audioplayer, audio", timeout=20000)
            except Exception:
                # Timeout or any loading issue: just skip
                logging.info("Dynamic audio not found or page load timed out")
                browser.close()
                return None

            # Check <div class="audioplayer">
            div = page.query_selector("div.audioplayer")
            if div:
                file_url = div.get_attribute("data-file")
                if file_url:
                    browser.close()
                    return urljoin(url, file_url)

            # Check <audio> tag
            audio_tag = page.query_selector("audio")
            if audio_tag:
                src = audio_tag.get_attribute("src")
                if src:
                    browser.close()
                    return urljoin(url, src)
                source_tag = audio_tag.query_selector("source")
                if source_tag:
                    src2 = source_tag.get_attribute("src")
                    if src2:
                        browser.close()
                        return urljoin(url, src2)

            browser.close()
    except Exception as e:
        logging.warning("Dynamic audio fetch failed: %s", e)

    return None


# --------------------- Main Fetch ---------------------
def fetch_article(client: HttpClient, url: str) -> Optional[PostRecord]:
    post_id = extract_post_id(url)
    if not post_id:
        return None

    r = client.get(url)
    if not r:
        logging.warning("Failed to fetch page %s", url)
        return None

    soup = BeautifulSoup(r.text, "html.parser")
    title = soup.find("h1").get_text(strip=True) if soup.find("h1") else ""
    content_div = (
        soup.find("div", id="main-detail-body") or
        soup.find("div", class_="detail-content") or
        soup.find("article") or
        soup.find("div", class_="main-content") or
        soup.find("div", class_="article-body")
    )

    # Fallback: pick the largest <div> if none matched
    if not content_div:
        divs = soup.find_all("div")
        if divs:
            # choose div with most text
            content_div = max(divs, key=lambda d: len(d.get_text(strip=True)))

    # Extract HTML and plain text
    content_html = str(content_div) if content_div else ""
    content_text = content_div.get_text("\n", strip=True) if content_div else ""

    # ---------------- Author ----------------
    author = None
    author_div = soup.find("div", class_="detail-author oneauthor")
    if author_div:
        name_tag = author_div.find("a", class_="name")
        if name_tag:
            author = name_tag.get("title") or name_tag.get_text(strip=True)

    # ---------------Category ----------------
    category_div = soup.find("div", class_="detail-cate")
    category = None
    if category_div:
        a_tag = category_div.find("a")
        if a_tag:
            category = a_tag.get_text(strip=True)

    # ---------------- Date ----------------
    date = None
    date_div = soup.find("div", attrs={"data-role": "publishdate"})
    if date_div:
        date = date_div.get_text(strip=True)

    # ---------------- Images ----------------
    images: List[Dict[str, str]] = []
    img_tags = content_div.find_all("img") if content_div else soup.find_all("img")
    for img in img_tags:
        src = img.get("data-src") or img.get("src") or img.get("data-original")
        if not src:
            continue
        img_url = urljoin(url, src)
        fname = Path(urlparse(img_url).path).name or "image.jpg"
        local = IMAGES_DIR / post_id / sanitize_filename(fname)
        if download_file(client, img_url, local):
            images.append({"url": img_url, "saved_path": str(local)})

    # ---------------- Audio ----------------
    audio = None
    audio_url = fetch_audio_static(soup, url)
    if not audio_url:
        logging.info("Trying dynamic JS audio extraction...")
        audio_url = fetch_audio_dynamic(url)

    if audio_url:
        AUDIO_DIR.mkdir(exist_ok=True, parents=True)
        ext = Path(urlsplit(audio_url).path).suffix or ".mp3"
        local_audio = AUDIO_DIR / f"{post_id}{ext}"
        if download_file(client, audio_url, local_audio):
            audio = {
                "url": audio_url,
                "saved_path": str(local_audio)
            }
    else:
        logging.info("No valid audio found for post %s", post_id)

    # ---------------- Comments & Reactions ----------------
    comments = fetch_comments(client, post_id)
    if len(comments) >= 20:
        logging.info("Found post with >=20 comments: %s", post_id)
    
    reactions = fetch_post_reactions(client, post_id)

    # ---------------- Assemble PostRecord ----------------
    post = PostRecord(
        postId=post_id,
        url=url,
        title=title,
        content_text=content_text,
        content_html=content_html,
        author=author,
        date=date,
        category=category,
        audio=audio,
        images=images,
        post_reactions=reactions,
        comments=comments
    )

    # Save JSON safely
    DATA_DIR.mkdir(exist_ok=True, parents=True)
    out_path = DATA_DIR / f"{post_id}.json"
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(asdict(post), f, ensure_ascii=False, indent=2)
        logging.info("Saved post %s", out_path)
    except TypeError as e:
        logging.error("Failed to serialize post %s: %s", post_id, e)

    return post
