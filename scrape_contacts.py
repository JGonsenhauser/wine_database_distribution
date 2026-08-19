"""
scrape_contacts.py — Scrape email and phone from importer/distributor websites.

Usage:
    python scrape_contacts.py --importers              # scrape all importers missing contacts
    python scrape_contacts.py --distributors            # scrape all distributors missing contacts
    python scrape_contacts.py --importers --dry-run     # preview without DB writes
    python scrape_contacts.py --importers --limit 20    # first N only
    python scrape_contacts.py --playwright-retry        # re-scrape JS failures with Playwright
"""
import argparse
import json
import logging
import re
import sqlite3
import sys
import time
import uuid
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

# ── Config ────────────────────────────────────────────────────────────────────

DB_PATH = Path(__file__).parent / "data" / "db" / "wineroutes.db"
LOG_DIR = Path(__file__).parent / "logs"
TODAY = date.today().isoformat()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (WineRoutes Research Bot - contact: research@wineroutes.app)"
}

CONTACT_PATHS = ["/contact", "/contact-us", "/get-in-touch", "/connect"]
ABOUT_PATHS = ["/about", "/about-us", "/who-we-are"]

REQUEST_DELAY = 2.0   # seconds between requests
MAX_PAGES_PER_SITE = 4

# ── Logging ───────────────────────────────────────────────────────────────────

LOG_DIR.mkdir(exist_ok=True)
log_file = LOG_DIR / f"contact_scrape_{TODAY.replace('-', '')}.log"

log = logging.getLogger("contact_scraper")
log.setLevel(logging.DEBUG)

fh = logging.FileHandler(str(log_file), encoding="utf-8")
fh.setLevel(logging.DEBUG)
fh.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))
log.addHandler(fh)

ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
ch.setFormatter(logging.Formatter("%(message)s"))
log.addHandler(ch)

# ── HTTP ──────────────────────────────────────────────────────────────────────

def fetch(url, retries=2, delay=REQUEST_DELAY):
    """Polite fetch with retry. Returns Response or None."""
    for attempt in range(retries):
        try:
            time.sleep(delay)
            r = requests.get(url, headers=HEADERS, timeout=15, allow_redirects=True)
            r.raise_for_status()
            return r
        except requests.exceptions.HTTPError as e:
            if e.response is not None and 400 <= e.response.status_code < 500:
                return None
            if attempt < retries - 1:
                time.sleep(delay * 2)
        except Exception:
            if attempt < retries - 1:
                time.sleep(delay * 2)
    return None


def make_soup(url):
    """Fetch URL and return BeautifulSoup, or None."""
    r = fetch(url)
    if r:
        return BeautifulSoup(r.text, "html.parser"), r.text
    return None, None


# ── Email Extraction ──────────────────────────────────────────────────────────

EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

OBFUSCATION_PATTERNS = [
    (re.compile(r"\s*\[at\]\s*", re.I), "@"),
    (re.compile(r"\s*\(at\)\s*", re.I), "@"),
    (re.compile(r"\s+at\s+", re.I), "@"),
    (re.compile(r"\s*\[dot\]\s*", re.I), "."),
    (re.compile(r"\s*\(dot\)\s*", re.I), "."),
]

EMAIL_BLACKLIST_DOMAINS = {
    "sentry.io", "wixpress.com", "w3.org", "schema.org", "example.com",
    "wordpress.org", "gravatar.com", "googleapis.com", "gstatic.com",
    "cloudflare.com", "jquery.com", "bootstrapcdn.com", "fontawesome.com",
    "typekit.net", "adobe.com", "google.com", "facebook.com",
}

EMAIL_BLACKLIST_EXTENSIONS = re.compile(r"\.(png|jpg|jpeg|gif|svg|css|js|woff|ttf|eot)$", re.I)

PRIORITY_PREFIXES = ["info", "contact", "sales", "wine", "office", "hello", "inquiries", "orders"]


def extract_emails(html_text, soup_obj):
    """Extract email addresses from HTML content."""
    emails = set()

    # 1. mailto: links (most reliable)
    if soup_obj:
        for a in soup_obj.select('a[href^="mailto:"]'):
            href = a.get("href", "")
            email = href.replace("mailto:", "").split("?")[0].strip()
            if email and "@" in email:
                emails.add(email.lower())

    # 2. Deobfuscate text then regex
    text = html_text
    for pattern, replacement in OBFUSCATION_PATTERNS:
        text = pattern.sub(replacement, text)

    for match in EMAIL_RE.findall(text):
        emails.add(match.lower())

    # Filter
    filtered = set()
    for e in emails:
        domain = e.split("@")[1]
        if domain in EMAIL_BLACKLIST_DOMAINS:
            continue
        if EMAIL_BLACKLIST_EXTENSIONS.search(e):
            continue
        filtered.add(e)

    return filtered


def best_email(emails):
    """Pick the most useful contact email from a set."""
    if not emails:
        return None
    for prefix in PRIORITY_PREFIXES:
        for e in emails:
            if e.lower().startswith(prefix + "@"):
                return e
    # Fallback: shortest email (usually the main one)
    return min(emails, key=len)


# ── Phone Extraction ──────────────────────────────────────────────────────────

PHONE_RE = re.compile(
    r"(?<!\d)"
    r"(?:\+?1[-.\s]?)?"
    r"\(?\d{3}\)?[-.\s]?"
    r"\d{3}[-.\s]?\d{4}"
    r"(?!\d)"
)

FAX_CONTEXT_RE = re.compile(r"\bfax\b", re.I)


def normalize_phone(raw):
    """Normalize a US phone number to (555) 123-4567 format."""
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits[0] == "1":
        digits = digits[1:]
    if len(digits) != 10:
        return raw.strip()  # non-US, return as-is
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def extract_phones(html_text, soup_obj):
    """Extract phone numbers from HTML, filtering out fax numbers."""
    phones = set()

    # Get visible text
    if soup_obj:
        text = soup_obj.get_text(separator=" ")
    else:
        text = html_text

    for match in PHONE_RE.finditer(text):
        raw = match.group()
        # Check surrounding context for "fax"
        start = max(0, match.start() - 30)
        end = min(len(text), match.end() + 10)
        context = text[start:end]
        if FAX_CONTEXT_RE.search(context):
            continue
        normalized = normalize_phone(raw)
        if normalized:
            phones.add(normalized)

    return phones


def best_phone(phones):
    """Pick the first phone number (usually the main one)."""
    if not phones:
        return None
    return sorted(phones)[0]


# ── Page Discovery ────────────────────────────────────────────────────────────

def get_base_url(url):
    """Strip path to get base domain URL."""
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def find_contact_pages(base_url, homepage_soup):
    """Return candidate contact page URLs."""
    candidates = []

    # Known paths
    for path in CONTACT_PATHS + ABOUT_PATHS:
        candidates.append(urljoin(base_url, path))

    # Parse homepage links
    if homepage_soup:
        for a in homepage_soup.find_all("a", href=True):
            href = a["href"].lower()
            text = (a.get_text() or "").lower().strip()
            keywords = ["contact", "about", "reach", "connect", "get-in-touch"]
            if any(kw in href or kw in text for kw in keywords):
                full_url = urljoin(base_url, a["href"])
                if urlparse(full_url).netloc == urlparse(base_url).netloc:
                    candidates.append(full_url)

    # Deduplicate, preserve order
    seen = set()
    unique = []
    for url in candidates:
        normalized = url.rstrip("/").lower()
        if normalized not in seen:
            seen.add(normalized)
            unique.append(url)
    return unique


def extract_from_footer(soup_obj):
    """Try footer elements specifically."""
    if not soup_obj:
        return set(), set()
    footer_selectors = ["footer", "#footer", ".footer", ".site-footer",
                        '[role="contentinfo"]', ".widget-area"]
    for sel in footer_selectors:
        footer = soup_obj.select_one(sel)
        if footer:
            footer_html = str(footer)
            return extract_emails(footer_html, footer), extract_phones(footer_html, footer)
    return set(), set()


# ── Site Orchestrator ─────────────────────────────────────────────────────────

def scrape_site_contacts(website_url, use_playwright=True):
    """Scrape a single site for email and phone.

    Strategy: try requests first (fast). If the page is JS-rendered (body < 200 chars)
    or no contacts found, automatically fall through to Playwright.
    """
    base_url = get_base_url(website_url)
    all_emails = set()
    all_phones = set()
    pages_checked = []
    error = None
    method = "requests"
    js_site = False

    start = time.time()

    try:
        # 1. Homepage via requests
        soup, html = make_soup(base_url)
        pages_checked.append(base_url)

        if soup:
            body_text = soup.get_text(strip=True)
            js_site = len(body_text) < 200  # JS SPA shell

            if not js_site:
                # Footer first
                f_emails, f_phones = extract_from_footer(soup)
                all_emails.update(f_emails)
                all_phones.update(f_phones)

                # Full page
                all_emails.update(extract_emails(html, soup))
                all_phones.update(extract_phones(html, soup))

                # If we have both, done
                if all_emails and all_phones:
                    return _result(all_emails, all_phones, pages_checked, time.time() - start, None, method)

                # 2. Try contact/about pages
                contact_pages = find_contact_pages(base_url, soup)
                checked = 0
                for page_url in contact_pages:
                    if checked >= MAX_PAGES_PER_SITE - 1:
                        break
                    page_soup, page_html = make_soup(page_url)
                    if page_soup:
                        pages_checked.append(page_url)
                        checked += 1
                        all_emails.update(extract_emails(page_html, page_soup))
                        all_phones.update(extract_phones(page_html, page_soup))
                        if all_emails and all_phones:
                            break
        else:
            js_site = True  # fetch failed, might be JS-only

    except Exception as e:
        error = str(e)[:200]

    # 3. If no contacts found and Playwright available, try rendering
    if use_playwright and not (all_emails and all_phones):
        pw_result = scrape_site_playwright(website_url)
        if pw_result.get("email") or pw_result.get("phone"):
            # Merge Playwright results
            if pw_result.get("all_emails"):
                all_emails.update(pw_result["all_emails"])
            if pw_result.get("all_phones"):
                all_phones.update(pw_result["all_phones"])
            pages_checked.extend(pw_result.get("pages_checked", []))
            method = "requests+playwright" if not js_site else "playwright"
            error = None
        elif pw_result.get("error"):
            error = pw_result["error"]

    if not all_emails and not all_phones and not error:
        error = "no_contacts"

    return _result(all_emails, all_phones, pages_checked, time.time() - start, error, method)


def _result(emails, phones, pages_checked, duration, error, method="requests"):
    email = best_email(emails)
    phone = best_phone(phones)
    return {
        "email": email,
        "phone": phone,
        "all_emails": list(emails),
        "all_phones": list(phones),
        "pages_checked": pages_checked,
        "method": method,
        "error": error,
        "duration": round(duration, 1),
    }


# ── Playwright Fallback ──────────────────────────────────────────────────────

def scrape_site_playwright(website_url):
    """Playwright fallback for JS-rendered sites."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log.warning("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return {"email": None, "phone": None, "error": "playwright_not_installed", "pages_checked": [], "duration": 0}

    base_url = get_base_url(website_url)
    all_emails = set()
    all_phones = set()
    pages_checked = []
    start = time.time()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            # Homepage
            page.goto(base_url, timeout=20000)
            page.wait_for_load_state("networkidle", timeout=10000)
            html = page.content()
            soup = BeautifulSoup(html, "html.parser")
            pages_checked.append(base_url)

            all_emails.update(extract_emails(html, soup))
            all_phones.update(extract_phones(html, soup))

            if not (all_emails and all_phones):
                # Try /contact
                for path in ["/contact", "/contact-us"]:
                    try:
                        page.goto(urljoin(base_url, path), timeout=15000)
                        page.wait_for_load_state("networkidle", timeout=8000)
                        html2 = page.content()
                        soup2 = BeautifulSoup(html2, "html.parser")
                        pages_checked.append(urljoin(base_url, path))
                        all_emails.update(extract_emails(html2, soup2))
                        all_phones.update(extract_phones(html2, soup2))
                        if all_emails and all_phones:
                            break
                    except Exception:
                        pass

            browser.close()

    except Exception as e:
        return {"email": None, "phone": None, "error": str(e)[:200],
                "pages_checked": pages_checked, "duration": round(time.time() - start, 1)}

    email = best_email(all_emails)
    phone = best_phone(all_phones)
    return {
        "email": email,
        "phone": phone,
        "all_emails": list(all_emails),
        "all_phones": list(all_phones),
        "pages_checked": pages_checked,
        "method": "playwright",
        "error": None,
        "duration": round(time.time() - start, 1),
    }


# ── DB Integration ────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def update_importer_contacts(conn, dry_run=False, limit=None, use_playwright=True):
    """Scrape and update importers missing email/phone."""
    rows = conn.execute(
        """SELECT i.importer_id, i.importer_name, i.importer_website,
                  COUNT(DISTINCT d.producer_id) AS n
           FROM importers i
           LEFT JOIN distributions d ON d.importer_id = i.importer_id
           WHERE i.importer_website IS NOT NULL AND (i.email IS NULL OR i.phone IS NULL)
           GROUP BY i.importer_id
           ORDER BY n DESC, i.importer_name"""
    ).fetchall()

    if limit:
        rows = rows[:limit]

    total = len(rows)
    log.info(f"Importers to scrape: {total} (playwright={'on' if use_playwright else 'off'})")

    stats = {"total": total, "emails_found": 0, "phones_found": 0, "failed": 0, "errors": []}

    for i, row in enumerate(rows, 1):
        name = row["importer_name"]
        url = row["importer_website"]
        iid = row["importer_id"]

        log.info(f"[{i}/{total}] {name} | {url}")

        result = scrape_site_contacts(url, use_playwright=use_playwright)

        email = result["email"]
        phone = result["phone"]

        log.debug(f"  Pages: {result['pages_checked']}")
        log.debug(f"  All emails: {result.get('all_emails', [])}")
        log.debug(f"  All phones: {result.get('all_phones', [])}")
        log.info(f"  Method: {result['method']}")

        if email:
            log.info(f"  Email: {email}")
            stats["emails_found"] += 1
        if phone:
            log.info(f"  Phone: {phone}")
            stats["phones_found"] += 1
        if result["error"]:
            log.info(f"  Error: {result['error']}")
            stats["errors"].append(f"{name}: {result['error']}")
        if not email and not phone:
            log.info(f"  No contacts found ({result['duration']}s)")
            stats["failed"] += 1

        if not dry_run and (email or phone):
            if email:
                conn.execute("UPDATE importers SET email=COALESCE(email,?) WHERE importer_id=?",
                             (email, iid))
            if phone:
                conn.execute("UPDATE importers SET phone=COALESCE(phone,?) WHERE importer_id=?",
                             (phone, iid))
            conn.commit()

    return stats


def update_distributor_contacts(conn, dry_run=False, limit=None, use_playwright=True):
    """Scrape and update distributors missing phone."""
    rows = conn.execute(
        """SELECT z.distributor_id, z.distributor_name, z.website,
                  COUNT(DISTINCT d.producer_id) AS n
           FROM distributors z
           LEFT JOIN distributions d
             ON d.distributor_name = z.distributor_name AND d.state = z.state
           WHERE z.website IS NOT NULL AND z.phone IS NULL
           GROUP BY z.distributor_id
           ORDER BY n DESC, z.distributor_name"""
    ).fetchall()

    if limit:
        rows = rows[:limit]

    total = len(rows)
    log.info(f"Distributors to scrape: {total} (playwright={'on' if use_playwright else 'off'})")

    stats = {"total": total, "emails_found": 0, "phones_found": 0, "failed": 0, "errors": []}

    for i, row in enumerate(rows, 1):
        name = row["distributor_name"]
        url = row["website"]
        did = row["distributor_id"]

        log.info(f"[{i}/{total}] {name} | {url}")

        result = scrape_site_contacts(url, use_playwright=use_playwright)

        phone = result["phone"]
        email = result["email"]

        log.info(f"  Method: {result['method']}")
        if phone:
            log.info(f"  Phone: {phone}")
            stats["phones_found"] += 1
        if email:
            log.info(f"  Email: {email}")
            stats["emails_found"] += 1
        if not phone and not email:
            log.info(f"  No contacts found ({result['duration']}s)")
            stats["failed"] += 1

        if not dry_run and phone:
            conn.execute("UPDATE distributors SET phone=COALESCE(phone,?) WHERE distributor_id=?",
                         (phone, did))
            conn.commit()

    return stats


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Scrape contact details from importer/distributor websites")
    parser.add_argument("--importers", action="store_true", help="Scrape importers")
    parser.add_argument("--distributors", action="store_true", help="Scrape distributors")
    parser.add_argument("--dry-run", action="store_true", help="Preview without DB writes")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of sites (largest books first)")
    parser.add_argument("--no-playwright", action="store_true", help="Skip Playwright (requests only, faster but misses JS sites)")
    args = parser.parse_args()

    if not args.importers and not args.distributors:
        parser.error("Specify --importers, --distributors, or both")

    use_pw = not args.no_playwright
    conn = get_db()

    if args.dry_run:
        log.info("=== DRY RUN — no DB changes ===\n")

    all_stats = {}

    if args.importers:
        log.info("=" * 60)
        log.info("IMPORTERS — Contact Scrape")
        log.info("=" * 60)
        stats = update_importer_contacts(conn, args.dry_run, args.limit, use_pw)
        all_stats["importers"] = stats
        log.info(f"\nImporter results: {stats['emails_found']} emails, {stats['phones_found']} phones, {stats['failed']} no-contact out of {stats['total']}")

    if args.distributors:
        log.info("\n" + "=" * 60)
        log.info("DISTRIBUTORS — Contact Scrape")
        log.info("=" * 60)
        stats = update_distributor_contacts(conn, args.dry_run, args.limit, use_pw)
        all_stats["distributors"] = stats
        log.info(f"\nDistributor results: {stats['phones_found']} phones, {stats['failed']} no-contact out of {stats['total']}")

    # Write scrape_log entry
    if not args.dry_run:
        total_found = sum(s.get("emails_found", 0) + s.get("phones_found", 0) for s in all_stats.values())
        total_checked = sum(s.get("total", 0) for s in all_stats.values())
        total_errors = []
        for s in all_stats.values():
            total_errors.extend(s.get("errors", []))
        conn.execute(
            """INSERT INTO scrape_log (log_id, source_id, records_found, records_added,
               records_updated, records_skipped, errors, notes)
               VALUES (?, 'contact_scrape', ?, 0, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), total_checked, total_found,
             sum(s.get("failed", 0) for s in all_stats.values()),
             json.dumps(total_errors[:50]) if total_errors else None,
             f"Contact scrape {TODAY}: {json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'errors'} for k, v in all_stats.items()})}")
        )
        conn.commit()

    conn.close()
    log.info(f"\nLog written to: {log_file}")
    log.info("Done.")


if __name__ == "__main__":
    main()
