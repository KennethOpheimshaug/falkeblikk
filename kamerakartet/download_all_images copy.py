"""Bulk webcam preview image downloader.

Highlights:
  - Cooperative per-row timeout (thread‑local deadline) to avoid stalls.
  - Multi-source heuristics: direct images, MJPEG snapshot, HTML parsing, Vegvesen API,
    Panomax, Skistar, multi.kamerakartet resolver, CameraFTP, Schibsted poster, YouTube thumbnail.
  - Vegvesen suffix + negative caches and optional ID whitelist.
  - Single shared requests Session with retries.
  - Writes JSON summary + CSV of successful downloads.
"""

import csv
import os
import re
import sys
import time
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
from pathlib import Path
from typing import Optional

import requests
from requests.adapters import HTTPAdapter, Retry
from lxml import html

try:
    import yt_dlp  # For YouTube thumbnails / snapshots
    YT_AVAILABLE = True
except ImportError:  # pragma: no cover
    YT_AVAILABLE = False

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DEFAULT_CSV = os.path.join(os.path.dirname(__file__), 'unique_coordinates.csv')
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), 'images')
MAX_WORKERS = 8
# Base per-request timeout (seconds); kept small since overall row budget is 5s
REQUEST_TIMEOUT = 3
# Hard overall budget per CSV row (seconds). Any row exceeding this is marked timeout.
DEFAULT_ROW_TIMEOUT = 5  # seconds max per row overall (user requirement)
FETCH_RETRIES = 2
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) geosint-image-downloader/1.0'
HEADERS = {'User-Agent': USER_AGENT, 'Accept': '*/*'}
LOG_FILE = os.path.join(os.path.dirname(__file__), 'download_all_images.log')
VEGVESEN_CACHE_FILE = os.path.join(os.path.dirname(__file__), 'vegvesen_suffix_cache.json')
VEGVESEN_NEG_CACHE_FILE = os.path.join(os.path.dirname(__file__), 'vegvesen_neg_cache.json')
VEGVESEN_ID_FILE = os.path.join(os.path.dirname(__file__), 'vegvesen_cam_id.txt')  # newline-delimited camera ids
WORKING_LINKS_CSV = os.path.join(os.path.dirname(__file__), 'working_links.csv')  # CSV of successful downloads

# Compile regex patterns once
IMG_EXT_RE = re.compile(r'\.(jpe?g|png|gif|webp|bmp|svg)$', re.IGNORECASE)
STREAM_EXT_HINT_RE = re.compile(r'(mjpg|mjpeg|stream|video)', re.IGNORECASE)
YOUTUBE_RE = re.compile(r'(youtube\.com|youtu\.be)')
ANCHOR_HREF_RE = re.compile(r'<a[^>]+href="([^"]+)"', re.IGNORECASE)
VEGVESEN_PAGE_RE = re.compile(r'vegvesen\.no/.*/vaerveikamera/(\d+)', re.IGNORECASE)
PANOMAX_RE = re.compile(r'panomax\.com')
SKISTAR_RE = re.compile(r'skistar\.com/.+/WebCam/\?webcamId=(\d+)', re.IGNORECASE)
NORWAYLIVE_RE = re.compile(r'cdn\.norwaylive\.tv')
SCHIBSTED_IFRAME_RE = re.compile(r'cdn\.stream\.schibsted\.media')
CAMERAFTP_RE = re.compile(r'cameraftp\.com', re.IGNORECASE)
HH_SNAPSHOT_RE = re.compile(r'snapshot\.hhcamping\.no')

# Hosts temporarily blocked (skip downloading). Extend as needed.
BLOCKED_HOSTS: set[str] = {
    'fevikbrygge.camdvr.org',
    'kamera01gatedalen.sarpsborg.com',
    'www.portofkristiansand.no',
    'portofkristiansand.no',
    'www.lussevika.com',
    'lussevika.com',
    'vennesla-ock.no',
    'www.vennesla-ock.no',
    'www.repvik.no',
    'repvik.no',
    '193.214.77.234',
    'http://overstu.zapto.org:8150/stream.jpg',
    
}

# Exact URLs to skip (in addition to host-based blocking). Useful for opaque resolver tokens or known problematic single endpoints.
BLOCKED_URLS: set[str] = {
    'https://multi.kamerakartet.no/19732a1df36c88f7f4183ae717da22796fe7',
    'http://193.214.77.234:8002/',
    'http://193.214.77.234:8009/',
    'http://overstu.zapto.org:8150/stream.jpg',
    'http://213.236.250.78/',
    'https://cdn.stream.schibsted.media/embed/latest/iframe.html?id=1004581&noads=true&provider=fvn',
    'https://cdn.stream.schibsted.media/embed/latest/iframe.html?id=1004478&noads=true&provider=fvn',
    'https://cdn.stream.schibsted.media/embed/latest/iframe.html?id=1001407&noads=true&provider=fvn',
    'https://cdn.stream.schibsted.media/embed/latest/iframe.html?id=1004748&noads=true&provider=fvn',
}


# Thread-level lock for logging from workers
print_lock = threading.Lock()
_thread_ctx = threading.local()

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger('downloader')

# Cache for vegvesen camera id -> working suffix (e.g., '_1','_2','_3') discovered from previous logs / runs
VEGVESEN_SUFFIX_CACHE: dict[str, str] = {}
# Negative cache for vegvesen camera IDs that have been probed and produced only 404s (persisted)
VEGVESEN_NEG_CACHE: set[str] = set()
# Whitelist of vegvesen IDs loaded from vegvesen_cam_id.txt (if present). Empty set => no restriction.
VEGVESEN_ID_WHITELIST: set[str] = set()

# Requests session (initialized lazily) with basic retry strategy
_session: Optional[requests.Session] = None

# ---------------------------------------------------------------------------
# Working links CSV helpers
# ---------------------------------------------------------------------------
_working_links_lock = threading.Lock()
_existing_links_cache: dict[tuple[str, str], str] = {}

def load_existing_working_links():
    """Load existing working_links.csv into a (lat,lon)->original_url cache.

    We reconstruct the original URL by re-parsing the description anchor.
    If duplicate lat/lon rows exist, the first encountered is kept.
    """
    if _existing_links_cache:
        return  # already loaded
    if not os.path.exists(WORKING_LINKS_CSV):
        return
    try:
        with open(WORKING_LINKS_CSV, 'r', encoding='utf-8', errors='ignore') as f:
            header = f.readline()
            for line in f:
                parts = []
                cur = ''
                in_q = False
                for ch in line.rstrip('\n'):
                    if ch == '"':
                        in_q = not in_q
                        cur += ch
                    elif ch == ',' and not in_q:
                        parts.append(cur)
                        cur = ''
                    else:
                        cur += ch
                parts.append(cur)
                if len(parts) < 6:
                    continue
                lat = parts[0].strip().strip('"')
                lon = parts[1].strip().strip('"')
                description = parts[5].strip().strip('"')
                url = extract_anchor_url(description) if description else None
                if url and (lat, lon) not in _existing_links_cache:
                    _existing_links_cache[(lat, lon)] = url
    except Exception as e:  # pragma: no cover
        logger.debug('Failed loading existing working links cache: %s', e)

def init_working_links_csv():
    """Ensure working_links.csv exists with header.

    Columns: latitude,longitude,filename,image_path,name,description
    """
    if not os.path.exists(WORKING_LINKS_CSV):
        try:
            with open(WORKING_LINKS_CSV, 'w', encoding='utf-8', newline='') as f:
                f.write('latitude,longitude,filename,image_path,name,description\n')
        except Exception as e:  # pragma: no cover
            logger.debug('Failed creating working_links.csv: %s', e)

def append_working_link(lat: str, lon: str, filename: str, image_path: str, name: str, description: str):
    """Append a successful download record to working_links.csv.

    Fields are individually quoted; internal quotes doubled. Newlines removed.
    """
    # Sanitize fields (remove CR/LF)
    def clean(s: str) -> str:
        return (s or '').replace('\r', ' ').replace('\n', ' ')
    row = [clean(lat), clean(lon), clean(filename), clean(image_path), clean(name), clean(description)]
    line = ','.join('"' + c.replace('"', '""') + '"' for c in row)
    try:
        with _working_links_lock:
            with open(WORKING_LINKS_CSV, 'a', encoding='utf-8', newline='') as f:
                f.write(line + '\n')
    except Exception as e:  # pragma: no cover
        logger.debug('Failed appending working link row: %s', e)


def get_session() -> requests.Session:
    global _session
    if _session is None:
        s = requests.Session()
        retries = Retry(total=2, backoff_factor=0.2, status_forcelist=[500, 502, 503, 504])
        adapter = HTTPAdapter(max_retries=retries, pool_connections=16, pool_maxsize=32)
        s.mount('http://', adapter)
        s.mount('https://', adapter)
        s.headers.update(HEADERS)
        _session = s
    return _session

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def sanitize_name(name: str) -> str:
    name = name.strip().replace(' ', '_')
    name = re.sub(r'[^A-Za-z0-9_.\-]+', '_', name)
    return name[:180]  # avoid path too long


def ensure_output_dir():
    os.makedirs(OUTPUT_DIR, exist_ok=True)


def read_csv_rows(csv_path, start_line: int = 1, limit: int | None = None):
    """Yield rows from CSV starting at data row number start_line (1-based, excluding header)."""
    with open(csv_path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            if idx < start_line:
                continue
            yield row
            if limit is not None and idx >= start_line + limit - 1:
                break


def extract_anchor_url(description: str) -> str | None:
    if not description:
        return None
    m = ANCHOR_HREF_RE.search(description)
    if m:
        return m.group(1)
    return None


def build_filename(lat: str, lon: str, name: str | None, raw_url: str) -> str:
    base = ''
    if lat and lon:
        base += f"{lat}_{lon}"
    if name:
        base += '_' + sanitize_name(name)[:60]
    # Append domain to avoid collisions
    try:
        netloc = urlparse(raw_url).netloc.replace(':', '_')
        if netloc:
            base += '_' + netloc
    except Exception:  # pragma: no cover
        pass
    if not base:
        base = 'image'
    return sanitize_name(base)


def is_direct_image_url(url: str) -> bool:
    return bool(IMG_EXT_RE.search(url.split('?', 1)[0]))


def fetch_url(url: str, stream: bool = False) -> requests.Response | None:
    verify = True
    if NORWAYLIVE_RE.search(url):  # host with frequent cert chain issues
        verify = False
    # Some endpoints are slow; allow longer timeout for known slow hosts
    timeout = REQUEST_TIMEOUT
    if HH_SNAPSHOT_RE.search(url):
        timeout = REQUEST_TIMEOUT * 2
    for attempt in range(1, FETCH_RETRIES + 2):  # retries + initial
        # Cooperative per-row timeout: adjust remaining per attempt if row deadline set
        row_deadline = getattr(_thread_ctx, 'deadline', None)
        if row_deadline is not None:
            remaining = row_deadline - time.time()
            if remaining <= 0:
                logger.debug('Row deadline exceeded before request %s', url)
                return None
            # cap timeout by remaining
            timeout = min(timeout, max(0.5, remaining))
        logger.info('FETCH attempt=%d url=%s', attempt, url)
        try:
            resp = get_session().get(url, timeout=timeout, stream=stream, verify=verify)
            if resp.status_code == 200:
                return resp
            logger.warning('Non-200 status %s for %s (attempt %d)', resp.status_code, url, attempt)
        except Exception as e:
            logger.warning('Request failed for %s (attempt %d): %s', url, attempt, e)
        # brief backoff
        # Avoid sleeping past the row deadline
        row_deadline = getattr(_thread_ctx, 'deadline', None)
        if row_deadline is not None and time.time() >= row_deadline:
            return None
        time.sleep(0.15 * attempt)
    return None


def fetch_with_auth_retry(url: str) -> requests.Response | None:
    """Retry 401 URLs with basic auth if credentials are embedded in URL (user:pass@host)."""
    # Detect pattern user:pass@host
    parsed = urlparse(url)
    if '@' not in parsed.netloc:
        return fetch_url(url)
    creds, host = parsed.netloc.split('@', 1)
    if ':' in creds:
        user, pwd = creds.split(':', 1)
    else:
        user, pwd = creds, ''
    clean_url = parsed._replace(netloc=host).geturl()
    resp = fetch_url(clean_url)
    if resp and resp.status_code == 200:
        return resp
    try:
        r = get_session().get(clean_url, timeout=REQUEST_TIMEOUT, auth=(user, pwd))
        if r.status_code == 200:
            return r
        logger.warning('Auth retry non-200 %s for %s', r.status_code, clean_url)
    except Exception as e:
        logger.warning('Auth retry failed for %s: %s', clean_url, e)
    return None


def save_binary(content: bytes, path: str):
    with open(path, 'wb') as f:
        f.write(content)


def download_direct_image(url: str, out_base: str) -> str | None:
    resp = fetch_url(url)
    if not resp:
        return None
    # If the content-type indicates an MJPEG/multipart stream despite .jpg suffix, delegate to snapshot logic
    ctype = resp.headers.get('Content-Type','').lower()
    if 'mjpeg' in ctype or 'multipart/x-mixed-replace' in ctype:
        try:
            resp.close()
        except Exception:
            pass
        return snapshot_mjpeg_stream(url, out_base)
    ext = '.jpg'
    ct = ctype
    if 'png' in ct:
        ext = '.png'
    elif 'gif' in ct:
        ext = '.gif'
    elif 'webp' in ct:
        ext = '.webp'
    elif 'svg' in ct:
        ext = '.svg'
    else:
        # try from url
        m = IMG_EXT_RE.search(url)
        if m:
            ext = '.' + m.group(1).lower().replace('jpeg', 'jpg')
    out_path = os.path.join(OUTPUT_DIR, out_base + ext)
    save_binary(resp.content, out_path)
    return out_path


def snapshot_mjpeg_stream(url: str, out_base: str) -> str | None:
    # For MJPEG we just download a small chunk and try to parse first JPEG
    resp = fetch_url(url, stream=True)
    if not resp:
        return None
    boundary = None
    ctype = resp.headers.get('Content-Type', '')
    if 'boundary=' in ctype:
        boundary = ctype.split('boundary=')[1].strip()
    chunks = b''
    try:
        for i, chunk in enumerate(resp.iter_content(chunk_size=4096)):
            row_deadline = getattr(_thread_ctx, 'deadline', None)
            if row_deadline is not None and time.time() > row_deadline:
                logger.debug('Stream snapshot aborted due to deadline %s', url)
                break
            if chunk:
                chunks += chunk
            if len(chunks) > 120_000 or i > 60:  # tighter limits for speed
                break
    finally:
        resp.close()
    # Find JPEG SOI/EOI
    start = chunks.find(b'\xff\xd8')
    end = chunks.find(b'\xff\xd9', start + 2)
    if start != -1 and end != -1:
        jpg = chunks[start:end+2]
        out_path = os.path.join(OUTPUT_DIR, out_base + '.jpg')
        save_binary(jpg, out_path)
        return out_path
    return None


def download_youtube(url: str, out_base: str) -> str | None:
    if not YT_AVAILABLE:
        logger.info('yt-dlp not available, skipping YouTube %s', url)
        return None
    # Try to get thumbnail via yt-dlp extract_info
    ydl_opts = {'skip_download': True, 'quiet': True, 'no_warnings': True}
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            thumb = info.get('thumbnail')
            if thumb:
                return download_direct_image(thumb, out_base + '_thumb')
    except Exception as e:
        logger.warning('YouTube extraction failed for %s: %s', url, e)
    return None


def extract_first_image_from_html(url: str, out_base: str) -> str | None:
    resp = fetch_url(url)
    if not resp:
        return None
    try:
        tree = html.fromstring(resp.content)
        # Schibsted iframe pages: look for data-poster or poster attribute
        if SCHIBSTED_IFRAME_RE.search(url):
            poster = tree.xpath('//video/@poster | //div[@data-poster]/@data-poster')
            for p in poster:
                fullp = requests.compat.urljoin(resp.url, p)
                saved = download_direct_image(fullp, out_base + '_poster')
                if saved:
                    return saved
        # Try meta og:image first
        og = tree.xpath('//meta[@property="og:image" or @name="og:image" or @property="twitter:image" or @name="twitter:image"]/ @content')
        for candidate in og:
            full = requests.compat.urljoin(resp.url, candidate)
            if is_direct_image_url(full):
                saved = download_direct_image(full, out_base + '_og')
                if saved:
                    return saved
        # Prefer obvious webcam image ids
        candidates = tree.xpath('//img[@src]/@src')
        if not candidates:
            return None
        # Resolve relative URLs
        base = resp.url
        for c in candidates:
            c_full = requests.compat.urljoin(base, c)
            if is_direct_image_url(c_full):
                saved = download_direct_image(c_full, out_base)
                if saved:
                    return saved
        # Fallback: first candidate even if without ext
        c_full = requests.compat.urljoin(base, candidates[0])
        saved = download_direct_image(c_full, out_base)
        return saved
    except Exception as e:
        logger.warning('HTML parse failed for %s: %s', url, e)
        return None


def resolve_multi_kamerakartet(url: str) -> str | None:
    # These URLs often redirect or contain an image directly.
    resp = fetch_url(url)
    if not resp:
        return None
    ct = resp.headers.get('Content-Type', '')
    if 'text/html' in ct.lower():
        try:
            tree = html.fromstring(resp.content)
            # Prefer images with plausible webcam classes/ids
            imgs = tree.xpath('//img[contains(@class, "cam") or contains(@id, "cam") or @src]/@src')
            for src in imgs:
                full = requests.compat.urljoin(resp.url, src)
                if is_direct_image_url(full):
                    return full
            # look for meta og:image as fallback
            og = tree.xpath('//meta[@property="og:image" or @name="og:image"]/ @content')
            for o in og:
                full = requests.compat.urljoin(resp.url, o)
                if is_direct_image_url(full):
                    return full
        except Exception:
            pass
    else:
        # maybe already an image
        if 'image' in ct.lower():
            return resp.url
    return None


def try_vegvesen_api(url: str) -> str | None:
    m = VEGVESEN_PAGE_RE.search(url)
    if not m:
        return None
    cam_id = m.group(1)
    # Enforce whitelist if loaded
    if VEGVESEN_ID_WHITELIST and cam_id not in VEGVESEN_ID_WHITELIST:
        logger.debug('Skipping vegvesen cam id %s not present in whitelist (%d ids)', cam_id, len(VEGVESEN_ID_WHITELIST))
        return None
    # If previously confirmed missing during this run, skip
    if cam_id in VEGVESEN_NEG_CACHE:
        return None
    # If we already learned a working suffix from the log, reuse it directly
    cached = VEGVESEN_SUFFIX_CACHE.get(cam_id)
    if cached:
        test = f'https://kamera.atlas.vegvesen.no/api/images/{cam_id}{cached}'
        resp = fetch_url(test)
        if resp:
            return test
        # If cached one now fails, fall back to probing once (network condition changed)
    for suffix in ['_3', '_2', '_1']:
        test = f'https://kamera.atlas.vegvesen.no/api/images/{cam_id}{suffix}'
        resp = fetch_url(test)
        if resp:
            VEGVESEN_SUFFIX_CACHE[cam_id] = suffix
            return test
    # Mark negative if all suffixes failed quickly
    VEGVESEN_NEG_CACHE.add(cam_id)
    return None


def parse_log_for_vegvesen_suffixes(log_path: str):
    """Populate VEGVESEN_SUFFIX_CACHE by scanning existing log for successful vegvesen downloads.

    Looks for lines like:
        Downloaded https://www.vegvesen.no/trafikk/vaerveikamera/3000610 -> ... _api.jpg
    After preceding 404 lines we know which suffix worked; we infer from earlier tries in the same block.
    Simpler: capture preceding attempts for same cam id: lines with /api/images/{id}_X then succeeding Downloaded page.
    We'll map id -> first successfully fetched suffix encountered chronologically (priority _3 > _2 > _1 already attempted order).
    """
    path_obj = Path(log_path)
    if not path_obj.exists():
        return
    attempted: dict[str, list[str]] = {}
    try:
        with path_obj.open('r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                # Record attempts
                m_attempt = re.search(r'https://kamera\.atlas\.vegvesen\.no/api/images/(\d+)_([123])', line)
                if m_attempt:
                    cam, suf = m_attempt.group(1), '_' + m_attempt.group(2)
                    attempted.setdefault(cam, [])
                    if suf not in attempted[cam]:
                        attempted[cam].append(suf)
                # Success line referencing vegvesen page
                m_success = re.search(r'Downloaded https://www\.vegvesen\.no/trafikk/vaerveikamera/(\d+)', line)
                if m_success:
                    cam = m_success.group(1)
                    # Choose best suffix recorded (_3 preferred if exists, else _2 else _1)
                    opts = attempted.get(cam)
                    if opts:
                        for pref in ['_3','_2','_1']:
                            if pref in opts:
                                VEGVESEN_SUFFIX_CACHE.setdefault(cam, pref)
                                break
        if VEGVESEN_SUFFIX_CACHE:
            logger.info('Preloaded %d vegvesen suffix mappings from log', len(VEGVESEN_SUFFIX_CACHE))
    except Exception as e:  # pragma: no cover
        logger.debug('Log parsing failed: %s', e)


def try_panorama(url: str) -> str | None:
    if PANOMAX_RE.search(url):
        # common pattern: append /current.jpg or /thumb.jpg
        for tail in ['current.jpg', 'current_800.jpg', 'thumb.jpg']:
            candidate = url.rstrip('/') + '/' + tail
            if fetch_url(candidate):
                return candidate
    return None


def try_skistar(url: str) -> str | None:
    if not SKISTAR_RE.search(url):
        return None
    resp = fetch_url(url)
    if not resp:
        return None
    # Look for JSON with image url
    try:
        text = resp.text
        img_match = re.search(r'https://[^"\s]+/webcams[^"\s]+\.jpg', text)
        if img_match:
            img_url = img_match.group(0)
            if fetch_url(img_url):
                return img_url
    except Exception:
        pass
    return None


def process_row(row: dict) -> dict:
    """Process a single CSV row.

    Rules:
      - Rows that already have a generated preview (image_path column) are skipped.
      - Only rows with an anchor tag in description are attempted for download.
      - We never count skipped rows as failures.
    """
    lat = row.get('latitude', '').strip()
    lon = row.get('longitude', '').strip()
    name = (row.get('name') or '').strip()
    description = (row.get('description') or '').strip()
    image_path = (row.get('image_path') or '').strip()

    # Skip if local preview already exists (image_path points to local file)
    if image_path and os.path.isabs(image_path):
        return {'status': 'skip-local', 'detail': image_path}

    # Extract URL from description anchor
    url = extract_anchor_url(description) if description else None

    # Fast-path: if we already have a successful record for this lat/lon, reuse its URL
    if lat and lon and (lat, lon) in _existing_links_cache:
        cached_url = _existing_links_cache[(lat, lon)]
        # If current row has no URL or differs, prefer cached (assumption: stable camera)
        if not url or url != cached_url:
            url = cached_url
    if not url:
        return {'status': 'skip-no-url', 'detail': name}

    out_base = build_filename(lat, lon, name if name else None, url)

    # Blocked host skip
    try:
        host = urlparse(url).netloc.lower()
        if host in BLOCKED_HOSTS:
            return {'status': 'skip-blocked', 'url': url, 'name': name}
        # Exact URL block
        if url in BLOCKED_URLS:
            return {'status': 'skip-blocked', 'url': url, 'name': name}
    except Exception:
        pass

    # Decide strategy
    saved_path = None
    if YOUTUBE_RE.search(url):
        saved_path = download_youtube(url, out_base)
    elif is_direct_image_url(url):
        # Try auth-aware fetch if credentials present
        if re.search(r'\w+:\w+@', url):
            resp = fetch_with_auth_retry(url)
            if resp and resp.status_code == 200:
                ext = '.jpg'
                ct = resp.headers.get('Content-Type', '').lower()
                if 'png' in ct:
                    ext = '.png'
                elif 'gif' in ct:
                    ext = '.gif'
                out_path = os.path.join(OUTPUT_DIR, out_base + ext)
                save_binary(resp.content, out_path)
                saved_path = out_path
            else:
                saved_path = download_direct_image(url, out_base)
        else:
            saved_path = download_direct_image(url, out_base)
    else:
        # heuristics
        if STREAM_EXT_HINT_RE.search(url):
            saved_path = snapshot_mjpeg_stream(url, out_base)
        if not saved_path:
            # specialized handlers
            api_candidate = try_vegvesen_api(url)
            # Vegvesen atlas API endpoints don't have a file extension, so we must
            # attempt the download based on Content-Type rather than extension.
            if api_candidate:
                saved_path = download_direct_image(api_candidate, out_base + '_api')
        if not saved_path:
            pano_candidate = try_panorama(url)
            if pano_candidate and is_direct_image_url(pano_candidate):
                saved_path = download_direct_image(pano_candidate, out_base + '_pano')
        if not saved_path:
            ski_candidate = try_skistar(url)
            if ski_candidate and is_direct_image_url(ski_candidate):
                saved_path = download_direct_image(ski_candidate, out_base + '_skistar')
        if not saved_path and 'multi.kamerakartet.no' in url or 'multi-n.kamerakartet.no' in url:
            resolved = resolve_multi_kamerakartet(url)
            if resolved:
                if is_direct_image_url(resolved):
                    saved_path = download_direct_image(resolved, out_base)
                else:
                    saved_path = extract_first_image_from_html(resolved, out_base)
        if not saved_path and 'ipcamlive.com' in url:
            # ipcamlive often has an mjpeg stream endpoint at /stream.mjpg or snapshot.jpg
            for suffix in ['stream.mjpg', 'snapshot.jpg', 'axis-cgi/jpg/image.cgi']:
                test_url = url.rstrip('/') + '/' + suffix
                if is_direct_image_url(test_url):
                    saved_path = download_direct_image(test_url, out_base)
                    if saved_path:
                        break
                else:
                    attempt = download_direct_image(test_url, out_base)
                    if attempt:
                        saved_path = attempt
                        break
        if not saved_path and CAMERAFTP_RE.search(url):
            # CameraFTP often has a direct jpg if replacing Cameraplayer.aspx with latest.jpg
            if 'Cameraplayer.aspx' in url:
                alt = re.sub(r'Cameraplayer\.aspx.*', 'latest.jpg', url)
                if is_direct_image_url(alt):
                    saved_path = download_direct_image(alt, out_base + '_camftp')
        if not saved_path and SCHIBSTED_IFRAME_RE.search(url):
            # attempt extraction of poster image via generic HTML again (already tries og:image earlier)
            saved_path = extract_first_image_from_html(url, out_base + '_sch')
        if not saved_path:
            # generic HTML attempt
            saved_path = extract_first_image_from_html(url, out_base)
        if not saved_path:
            # last resort treat as mjpeg
            saved_path = snapshot_mjpeg_stream(url, out_base)

    status = 'saved' if saved_path else 'failed'
    return {
        'status': status,
        'url': url,
        'saved_path': saved_path,
        'name': name,
        'lat': lat,
        'lon': lon,
        'out_base': out_base
    }


def worker(row, row_timeout: int = DEFAULT_ROW_TIMEOUT):
    started = time.time()
    _thread_ctx.deadline = started + row_timeout
    try:
        res = process_row(row)
    except Exception as e:  # pragma: no cover
        res = {'status': 'failed', 'error': str(e), 'name': row.get('name'), 'url': row.get('description')}
    elapsed = time.time() - started
    if elapsed > row_timeout:
        res['status'] = 'timeout'
        res['elapsed'] = elapsed
    with print_lock:
        status = res.get('status')
        if status == 'saved':
            logger.info('Downloaded %s -> %s', res.get('url'), res.get('saved_path'))
            # Append successful download metadata to working_links.csv
            try:
                append_working_link(
                    res.get('lat', ''),
                    res.get('lon', ''),
                    os.path.basename(res.get('saved_path') or ''),
                    res.get('saved_path') or '',
                    res.get('name') or '',
                    row.get('description', '') or ''
                )
            except Exception as e:  # pragma: no cover
                logger.debug('Failed to record working link: %s', e)
        elif status.startswith('skip'):
            logger.debug('Skipping row (%s): %s', status, res.get('name'))
        elif status == 'timeout':
            logger.warning('Timeout %s (%s) after %.1fs', res.get('url'), res.get('name'), elapsed)
        else:
            logger.warning('Failed %s (%s)', res.get('url'), res.get('name'))
    return res


def load_persistent_caches():
    """Load Vegvesen suffix & negative caches from JSON if present."""
    for path, target, kind in [
        (VEGVESEN_CACHE_FILE, VEGVESEN_SUFFIX_CACHE, 'suffix'),
        (VEGVESEN_NEG_CACHE_FILE, VEGVESEN_NEG_CACHE, 'negative'),
    ]:
        p = Path(path)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding='utf-8'))
                if isinstance(target, dict) and isinstance(data, dict):
                    target.update({k: v for k, v in data.items() if isinstance(v, str)})
                elif isinstance(target, set) and isinstance(data, list):
                    target.update([str(x) for x in data])
                logger.info('Loaded %d persistent vegvesen %s entries', len(data), kind)
            except Exception as e:  # pragma: no cover
                logger.debug('Failed loading %s: %s', path, e)


def load_vegvesen_id_whitelist():
    """Load vegvesen camera id whitelist from vegvesen_cam_id.txt.

    File format: one numeric id per line. Blank lines and lines beginning with '#' are ignored.
    IDs are stored as strings (leading zeros preserved). If the file is missing the whitelist
    remains empty and no restriction is applied.
    """
    path = Path(VEGVESEN_ID_FILE)
    if not path.exists():
        logger.info('Vegvesen id file not found (%s); proceeding without whitelist restriction', VEGVESEN_ID_FILE)
        return
    loaded = 0
    try:
        with path.open('r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if not re.fullmatch(r'\d+', line):
                    logger.debug('Ignoring invalid vegvesen id line: %s', line)
                    continue
                if line not in VEGVESEN_ID_WHITELIST:
                    VEGVESEN_ID_WHITELIST.add(line)
                    loaded += 1
        logger.info('Loaded %d vegvesen camera ids (whitelist size now %d)', loaded, len(VEGVESEN_ID_WHITELIST))
    except Exception as e:  # pragma: no cover
        logger.warning('Failed loading vegvesen id file %s: %s', VEGVESEN_ID_FILE, e)


def save_persistent_caches():
    """Persist Vegvesen caches to JSON files."""
    try:
        Path(VEGVESEN_CACHE_FILE).write_text(json.dumps(VEGVESEN_SUFFIX_CACHE, indent=2, ensure_ascii=False), encoding='utf-8')
        Path(VEGVESEN_NEG_CACHE_FILE).write_text(json.dumps(sorted(VEGVESEN_NEG_CACHE), indent=2, ensure_ascii=False), encoding='utf-8')
        logger.info('Persisted vegvesen caches (suffix=%d negative=%d)', len(VEGVESEN_SUFFIX_CACHE), len(VEGVESEN_NEG_CACHE))
    except Exception as e:  # pragma: no cover
        logger.debug('Failed saving caches: %s', e)


def download_vegvesen_bulk(limit: int | None = None, row_timeout: int = DEFAULT_ROW_TIMEOUT, skip_existing: bool = True):
    """Download images for all vegvesen camera IDs into the main OUTPUT_DIR.

    This is now integrated main functionality (formerly test mode):
      * Loads whitelist, caches, and log-derived suffix hints.
      * For each camera id probe cached suffix first, then _3, _2, _1.
      * Saves file as: vegvesen_<id><suffix>.jpg (or .png depending on content-type).
      * Skips download if file already exists (unless skip_existing=False).
      * Applies per-id timeout similar to row processing.
      * Updates suffix/negative caches and prints a summary.
    """
    ensure_output_dir()
    init_working_links_csv()
    load_persistent_caches()
    load_vegvesen_id_whitelist()
    parse_log_for_vegvesen_suffixes(LOG_FILE)

    ids = list(sorted(VEGVESEN_ID_WHITELIST)) if VEGVESEN_ID_WHITELIST else []
    if limit is not None:
        ids = ids[:limit]
    if not ids:
        print('No vegvesen ids available.')
        return
    logger.info('Vegvesen bulk: processing %d camera ids (limit=%s)', len(ids), limit)
    successes = 0
    failures = 0
    skipped_existing = 0
    timeouts = 0
    started_all = time.time()
    for cam_id in ids:
        started = time.time()
        deadline = started + row_timeout
        suffixes: list[str] = []
        cached = VEGVESEN_SUFFIX_CACHE.get(cam_id)
        if cached:
            suffixes.append(cached)
        for s in ['_3','_2','_1']:
            if s not in suffixes:
                suffixes.append(s)
        # Precompute possible existing names to detect skip
        existing_any = False
        for sfx in suffixes:
            for ext in ['.jpg', '.png']:
                candidate = os.path.join(OUTPUT_DIR, f'vegvesen_{cam_id}{sfx}{ext}')
                if os.path.exists(candidate):
                    existing_any = True
                    break
            if existing_any:
                break
        if skip_existing and existing_any:
            skipped_existing += 1
            continue
        got = False
        for suffix in suffixes:
            if time.time() >= deadline:
                timeouts += 1
                logger.warning('Vegvesen timeout cam_id=%s', cam_id)
                break
            url = f'https://kamera.atlas.vegvesen.no/api/images/{cam_id}{suffix}'
            logger.info('VEGVESEN FETCH cam_id=%s url=%s', cam_id, url)
            resp = fetch_url(url)
            if not resp:
                continue
            ctype = resp.headers.get('Content-Type','').lower()
            ext = '.jpg'
            if 'png' in ctype:
                ext = '.png'
            out_path = os.path.join(OUTPUT_DIR, f'vegvesen_{cam_id}{suffix}{ext}')
            save_binary(resp.content, out_path)
            successes += 1
            VEGVESEN_SUFFIX_CACHE[cam_id] = suffix
            logger.info('Vegvesen downloaded %s -> %s', url, out_path)
            # Record vegvesen success in working_links.csv (lat/lon/description unknown here)
            try:
                append_working_link('', '', os.path.basename(out_path), out_path, f'vegvesen_{cam_id}', '')
            except Exception as e:  # pragma: no cover
                logger.debug('Failed to record vegvesen working link: %s', e)
            got = True
            break
        if not got and time.time() < deadline:
            failures += 1
            VEGVESEN_NEG_CACHE.add(cam_id)
    duration = time.time() - started_all
    print(f'VEGVESEN SUMMARY: ids={len(ids)} saved={successes} failed={failures} skipped_existing={skipped_existing} timeout={timeouts} duration={duration:.1f}s')
    save_persistent_caches()


def main(csv_path: str = DEFAULT_CSV, max_workers: int = MAX_WORKERS, start_line: int = 1, limit: int | None = None, row_timeout: int = DEFAULT_ROW_TIMEOUT):
    ensure_output_dir()
    init_working_links_csv()
    load_existing_working_links()
    # Load persistent vegvesen caches then optionally augment from current log
    load_persistent_caches()
    # Load vegvesen camera id whitelist (non-fatal if absent)
    load_vegvesen_id_whitelist()
    parse_log_for_vegvesen_suffixes(LOG_FILE)
    rows = list(read_csv_rows(csv_path, start_line=start_line, limit=limit))
    logger.info('Loaded %d rows from %s (start_line=%d limit=%s)', len(rows), csv_path, start_line, limit)

    results = []
    counters = {
        'saved': 0,
        'failed': 0,
        'timeout': 0,
        'skip-local': 0,
        'skip-no-url': 0,
        'skip-blocked': 0,
    }
    start = time.time()
    completed = 0
    report_every = max(5, len(rows)//20) if rows else 1
    # Track submission times for diagnostics (used for timeout enforcement)
    submit_times: dict[int, float] = {}
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = {}
            for r in rows:
                fut = ex.submit(worker, r, row_timeout)
                futures[fut] = r
                submit_times[id(fut)] = time.time()

            poll_sleep = 0.5
            last_progress_count = 0
            last_progress_time = time.time()
            while futures:
                done = [f for f in futures if f.done()]
                for f in done:
                    row = futures.pop(f)
                    try:
                        rres = f.result()
                        results.append(rres)
                        st = rres.get('status')
                        if st in counters:
                            counters[st] += 1
                    except Exception as e:  # pragma: no cover
                        logger.exception('Worker crashed: %s', e)
                        fail_res = {'status': 'failed', 'error': str(e), 'name': row.get('name')}
                        results.append(fail_res)
                        counters['failed'] += 1
                    completed += 1
                    if completed % report_every == 0:
                        logger.info('Progress: %d/%d (saved=%d)', completed, len(rows), counters['saved'])

                now = time.time()
                for f, row in list(futures.items()):
                    age = now - submit_times[id(f)]
                    if age > row_timeout:
                        logger.warning('Timeout (loop) %s (%s) after %.1fs', row.get('description'), row.get('name'), age)
                        results.append({'status': 'timeout', 'name': row.get('name'), 'elapsed': age})
                        counters['timeout'] += 1
                        futures.pop(f)
                        completed += 1
                # Detect lack of progress; if everything accounted for, break early
                if completed == len(rows) and futures:
                    # We have counted all rows (some were force-timed-out), but there are
                    # still underlying futures running (likely stuck network calls).
                    # We can't forcibly kill threads, but we stop waiting for them and proceed.
                    logger.warning('All %d rows accounted for, proceeding to shutdown without waiting for %d lingering futures.', completed, len(futures))
                    futures.clear()
                    break
                # Progress stall safeguard: if no new completions for > 15s AND no pending meaningful work
                if completed != last_progress_count:
                    last_progress_count = completed
                    last_progress_time = now
                elif now - last_progress_time > 15 and futures:
                    # Age out any futures that exceeded deadline but slipped through
                    stale = [f for f in futures if not f.done() and (now - submit_times[id(f)]) > (row_timeout + 1)]
                    for f in stale:
                        row = futures.pop(f)
                        logger.warning('Stale future forced timeout %s (%s)', row.get('description'), row.get('name'))
                        results.append({'status': 'timeout', 'name': row.get('name'), 'elapsed': now - submit_times[id(f)]})
                        counters['timeout'] += 1
                        completed += 1
                    if not futures:
                        break
                if not futures:
                    break
                time.sleep(poll_sleep)
    finally:
        logger.info('All tasks completed or accounted for. Shutting down.')


    duration = time.time() - start
    saved = counters['saved']
    failed = counters['failed']
    timeouts = counters['timeout']
    skipped_local = counters['skip-local']
    skipped_no_url = counters['skip-no-url']
    skipped_blocked = counters['skip-blocked']
    logger.info('Done in %.1fs: saved=%d failed=%d timeout=%d skip-local=%d skip-no-url=%d skip-blocked=%d', duration, saved, failed, timeouts, skipped_local, skipped_no_url, skipped_blocked)
    print(f"SUMMARY: saved={saved} failed={failed} timeout={timeouts} skip-local={skipped_local} skip-no-url={skipped_no_url} skip-blocked={skipped_blocked} duration={duration:.1f}s")
    print(f"OK saved={saved} failed={failed} timeout={timeouts} total={len(results)} skip-blocked={skipped_blocked} duration={duration:.1f}s")

    # Write summary JSON
    summary_path = os.path.join(OUTPUT_DIR, 'download_summary.json')
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    logger.info('Summary written to %s', summary_path)
    save_persistent_caches()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Download all webcam images listed in unique_coordinates.csv')
    parser.add_argument('--csv', default=DEFAULT_CSV, help='Path to unique_coordinates.csv')
    parser.add_argument('--workers', type=int, default=MAX_WORKERS, help='Number of parallel workers')
    parser.add_argument('--start-line', type=int, default=1, help='Data row number (1-based, excluding header) to start from')
    parser.add_argument('--limit', type=int, default=None, help='Max number of data rows to process')
    parser.add_argument('--row-timeout', type=int, default=DEFAULT_ROW_TIMEOUT, help='Max seconds to spend per row before marking timeout')
    parser.add_argument('--no-log-cache', action='store_true', help='Disable vegvesen suffix preload from log')
    parser.add_argument('--vegvesen-only', action='store_true', help='Download only vegvesen camera images (bulk) and exit')
    parser.add_argument('--vegvesen-limit', type=int, default=None, help='Limit number of vegvesen ids in vegvesen-only mode')
    parser.add_argument('--vegvesen-refresh', action='store_true', help='Force re-download even if images already exist')
    args = parser.parse_args()
    if args.no_log_cache:
        VEGVESEN_SUFFIX_CACHE.clear()
    if args.vegvesen_only:
        download_vegvesen_bulk(limit=args.vegvesen_limit, row_timeout=args.row_timeout, skip_existing=not args.vegvesen_refresh)
    else:
        main(args.csv, args.workers, args.start_line, args.limit, args.row_timeout)
