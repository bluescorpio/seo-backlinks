"""Bounded public fetches. Unreviewed hosts are denied, including redirect targets."""
import ipaddress
import socket
import time
import urllib.request
import urllib.error
import urllib.robotparser
from urllib.parse import urlsplit, urljoin
from html.parser import HTMLParser
from .storage import url, domain


class Page(HTMLParser):
    def __init__(self, html, base):
        super().__init__()
        self.base, self.links, self.texts, self.anchor = base, [], [], None
        self.hidden = 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style'):
            self.hidden += 1
        if tag == 'a' and a.get('href'):
            self.anchor = [urljoin(self.base, a['href']), '', a.get('rel', '')]

    def handle_data(self, data):
        if not self.hidden:
            self.texts.append(data)
            if self.anchor:
                self.anchor[1] += data

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = max(0, self.hidden - 1)
        if tag == 'a' and self.anchor:
            self.links.append(tuple(self.anchor))
            self.anchor = None

    @property
    def text(self):
        return ' '.join(self.texts)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Fetcher:
    agent = 'BacklinkDiscovery/1.0'

    def __init__(self, config):
        self.config, self.last, self.robots = config, {}, {}
        self.remaining = config.get('max_requests', 40)
        self.opener = urllib.request.build_opener(NoRedirect)

    def request(self, address):
        host = domain(address)
        review = self.config.get('approved_hosts', {}).get(host, {})
        if not review.get('terms_reviewed_at') or not review.get('terms_url'):
            raise ValueError(f'Terms approval missing for {host}')
        addresses = socket.getaddrinfo(urlsplit(address).hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('Non-public address denied')
        if self.remaining <= 0:
            raise ValueError('Request budget exhausted')
        delay = max(2, self.config.get('delay_seconds', 3), self.config.get('crawl_delay', {}).get(host, 0))
        time.sleep(max(0, self.last.get(host, 0) + delay - time.monotonic()))
        self.remaining -= 1
        self.last[host] = time.monotonic()
        req = urllib.request.Request(address, headers={'User-Agent': self.agent})
        with self.opener.open(req, timeout=15) as response:
            if response.headers.get_content_type() not in ('text/html', 'text/plain'):
                raise ValueError('Unsupported content type')
            data = response.read(1_000_001)
            if len(data) > 1_000_000:
                raise ValueError('Page exceeds limit')
            return data.decode(response.headers.get_content_charset() or 'utf-8', errors='replace')

    def fetch(self, address, hops=0):
        address = url(address)
        p = urlsplit(address)
        origin = f'{p.scheme}://{p.netloc}'
        if origin not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(self.request(origin + '/robots.txt').splitlines())
            self.robots[origin] = rp
            delay = rp.crawl_delay(self.agent) or rp.crawl_delay('*') or 0
            self.config.setdefault('crawl_delay', {})[domain(address)] = delay
        if not self.robots[origin].can_fetch(self.agent, address):
            raise ValueError('robots.txt disallows URL')
        try:
            html = self.request(address)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308) and hops < 3:
                return self.fetch(urljoin(address, exc.headers['Location']), hops + 1)
            raise
        if any(x in html.lower() for x in ('verify you are human', 'cf-chl-', 'captcha', 'access denied')):
            raise ValueError('Access challenge; manual review required')
        return Page(html, address)
