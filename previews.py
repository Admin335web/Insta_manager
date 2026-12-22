"""Public website cover images for profiles. No URL or credentials are accepted from the UI."""
from collections import OrderedDict
from html.parser import HTMLParser
import http.client
import re
from threading import BoundedSemaphore, Lock
import time
from urllib.parse import urljoin, urlsplit

from discovery import allowed, domain, fetch, site, SHARED

SKIP_ASSET = re.compile(r'(?:logo|favicon|tracker|pixel[._-]|sprite|1x1[._-]|placeholder|loading|gravatar|avatar|blank\.|social-icon|badge[-.])', re.I)
SKIP_PAGE = re.compile(r'(?:login|terms|legal|signup|contact|privacy|book|order|download|account|checkout|register|basket|action|cart|delete|logout|sign-|cookie|search|language|support|donat|plan-your|/feed|/news|payment)', re.I)
IGNORED = ('nav','footer','aside','script','template','noscript','form')
ERRORS = (OSError, http.client.HTTPException, ValueError, UnicodeError, AssertionError)
MIME_HEADER = {
    'image/jpeg': b'\xff\xd8\xff',
    'image/png': b'\x89PNG\r\n\x1a\n',
    'image/webp': b'RIFF',
}


class PublicArt(HTMLParser):
    """Prefer publisher-provided share previews, then images in the page's main content."""
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.main = self.ignored = 0
        self.images = {}
        self.sections = {}

    def image(self, value, score):
        if not value or len(value) > 1500 or len(self.images) >= 180:
            return
        url = site(urljoin(self.url, value.strip()), image=True)
        if not allowed(url, image=True):
            return
        path = urlsplit(url).path
        if SKIP_ASSET.search(path) or re.search(r'\.(css|js|php|ico|pdf|gif|svg|avif)$', path, re.I):
            return
        self.images[url] = max(score, self.images.get(url, 0))

    def handle_starttag(self, tag, attrs):
        if tag in IGNORED:
            self.ignored += 1
        if tag in ('main','article'):
            self.main += 1
        if self.ignored:
            return
        a = {k:v or '' for k,v in attrs}
        if tag == 'meta' and (a.get('property') or a.get('name','')).lower() in (
                'og:image','og:image:secure_url','og:image:url','twitter:image','twitter:image:src'):
            self.image(a.get('content'), 100)
        elif tag == 'img':
            width = a.get('width','')
            if a.get('aria-hidden')=='true' or (width.isdigit() and int(width) < 260):
                return
            if any(x in (a.get('class','')+' '+a.get('alt','')).lower() for x in ('logo','tracking','avatar','spinner')):
                return
            if a.get('height','').isdigit() and int(a['height'])<130:
                return
            candidate = a.get('data-src') or a.get('data-lazy-src') or a.get('src')
            self.image(candidate, (65 if self.main else 15)+(7 if width.isdigit() and int(width)>560 else 0))
        elif tag == 'video':
            self.image(a.get('poster'), 72)
        elif tag == 'a' and len(self.sections)<30 and not urlsplit(self.url).path.strip('/'):
            # A home page may use a video instead of a share image. Try at
            # most one same-site editorial section when no photo is available.
            link = site(urljoin(self.url, a.get('href','')))
            if not link or domain(link) != domain(self.url):
                return
            parsed = urlsplit(link)
            if parsed.query or not re.fullmatch('/[a-zA-Z-]{3,32}/?', parsed.path) or SKIP_PAGE.search(parsed.path):
                return
            self.sections[link] = 2 if self.main else 1

    def handle_endtag(self, tag):
        if tag in IGNORED:
            self.ignored = max(0,self.ignored-1)
        if tag in ('main','article'):
            self.main = max(0,self.main-1)

    def ranked(self):
        return sorted(self.images, key=self.images.get, reverse=True)


def is_photo(mime, body):
    if mime not in MIME_HEADER or not body.startswith(MIME_HEADER[mime]) or len(body)<3000:
        return False
    if mime=='image/webp' and body[8:12]!=b'WEBP':
        return False
    if mime=='image/png':
        w,h=(int.from_bytes(body[i:i+4],'big') for i in (16,20))
        if w<210 or h<100 or w*h>40_000_000:
            return False
    return True


def find_photo(url):
    until = time.monotonic()+17
    for depth in range(2):
        if not allowed(url) or domain(url) in SHARED:
            return None
        final, html = fetch(url, until)
        art = PublicArt(final)
        art.feed(html)
        for candidate in art.ranked()[:3]:
            if time.monotonic()>=until:
                break
            try:
                result=fetch(candidate, until, image=True)
                if is_photo(*result):
                    return result
            except ERRORS:
                continue
        if depth or not art.sections:
            return None
        url=max(art.sections,key=art.sections.get)
    return None


class Covers:
    """Small bounded RAM cache, with a negative cache for inaccessible sites."""
    def __init__(self):
        self.cache = OrderedDict()
        self.lock = Lock()
        self.lanes = [Lock() for _ in range(31)]
        self.slots = BoundedSemaphore(5)

    def cached(self, source):
        with self.lock:
            entry = self.cache.get(source)
            if entry and time.monotonic()<entry[0]:
                self.cache.move_to_end(source)
                return entry
        return None

    def get(self, source):
        with self.lanes[hash(source)%len(self.lanes)]:
            hit=self.cached(source)
            if hit:
                return hit[1]
            try:
                with self.slots:
                    value=find_photo(source)
            except ERRORS:
                value=None
            with self.lock:
                self.cache[source]=(time.monotonic()+(21600 if value else 300), value)
                self.cache.move_to_end(source)
                while len(self.cache)>90 or sum(len(v[1][1]) for v in self.cache.values() if v[1])>38_000_000:
                    self.cache.popitem(last=False)
            return value
