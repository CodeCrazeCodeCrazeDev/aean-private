"""Bounded public GET transport. No credentials, forms, scripts or paid APIs.

DNS is validated and the connection is pinned to a public address. Redirects
are rechecked, TLS verifies the original hostname, and page fetches obey robots.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser


class WebError(Exception):
    pass


class WebLimit(WebError):
    pass


@dataclass(frozen=True)
class WebPolicy:
    max_requests: int = 20
    max_sources: int = 4
    max_bytes: int = 512_000
    timeout: float = 10.
    max_seconds: float = 90.
    max_redirects: int = 3
    allowed_domains: tuple[str, ...] = ()
    min_interval: float = .5
    user_agent: str = 'AEANResearch/0.1 (public-source research)'

    def __post_init__(self):
        import math
        for key, ceiling in (('max_requests',100),('max_sources',20),('max_bytes',2_000_000),('max_redirects',5)):
            value=getattr(self,key)
            if isinstance(value,bool) or not isinstance(value,int) or not 1 <= value <= ceiling:
                raise ValueError(f'{key} must be an integer from 1 to {ceiling}')
        for key, ceiling in (('timeout',30.),('max_seconds',300.),('min_interval',10.)):
            value=getattr(self,key)
            if not isinstance(value,(int,float)) or not math.isfinite(value) or value < (0 if key=='min_interval' else .1) or value>ceiling:
                raise ValueError(f'invalid {key}')
        if not isinstance(self.user_agent,str) or not self.user_agent.startswith('AEANResearch/') or any(ord(c)<32 for c in self.user_agent):
            raise ValueError('use an identifying AEANResearch user agent')
        for domain in self.allowed_domains:
            if not isinstance(domain,str) or not domain or any(c in domain for c in '/:@* \t\r\n'):
                raise ValueError('allow domains must be plain DNS names, not URLs or wildcards')


@dataclass
class Response:
    url: str
    status: int
    headers: dict
    body: bytes
    retrieved_at: float = field(default_factory=time.time)


def canonical_url(url):
    if not isinstance(url,str) or len(url)>4096 or any(ord(c)<33 for c in url):
        raise WebError('invalid URL or embedded whitespace')
    try:
        p=urlsplit(url)
        if p.scheme not in ('https','http') or not p.hostname or p.username is not None or p.password is not None:
            raise WebError('only credential-free public HTTP(S) URLs are allowed')
        host=p.hostname.encode('idna').decode('ascii').lower().rstrip('.')
        port=p.port or (443 if p.scheme=='https' else 80)
        if port != (443 if p.scheme=='https' else 80):
            raise WebError('nonstandard ports are not allowed')
        if host=='localhost' or host.endswith(('.localhost','.local','.internal')) or '%' in host:
            raise WebError('local hostnames are not allowed')
        netloc='['+host+']' if ':' in host else host
        path=quote(p.path or '/',safe="/%:@!$&'()*+,;=-._~")
        query=quote(p.query,safe="%=&:@!$'()*+,;/?-._~")
        return urlunsplit((p.scheme,netloc,path,query,''))
    except (ValueError,UnicodeError) as exc:
        raise WebError('invalid URL') from exc


def public_addresses(host,port):
    try:
        answers=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
    except OSError as exc:
        raise WebError('DNS lookup failed') from exc
    addresses=list(dict.fromkeys(a[4][0] for a in answers))
    if not addresses:
        raise WebError('DNS returned no address')
    for value in addresses:
        ip=ipaddress.ip_address(value)
        if not ip.is_global or (ip.version==6 and ip.ipv4_mapped and not ip.ipv4_mapped.is_global):
            raise WebError('private, loopback or reserved destination blocked')
    return addresses


def network_get(url, addresses, timeout, max_bytes, user_agent):
    """GET a prevalidated origin through a pinned socket, without env proxies."""
    p=urlsplit(url);port=443 if p.scheme=='https' else 80
    conn=http.client.HTTPConnection(p.hostname,port,timeout=timeout)
    started=time.monotonic()
    sock=None
    try:
        # One address per request avoids hidden unbounded address retries.
        sock=socket.create_connection((addresses[0],port),timeout=timeout)
        if p.scheme=='https':
            context=ssl.create_default_context()
            context.set_alpn_protocols(['http/1.1'])
            sock=context.wrap_socket(sock,server_hostname=p.hostname)
        conn.sock=sock
        conn.request('GET',(p.path or '/')+('?' + p.query if p.query else ''),headers={
            'Host':p.netloc,'User-Agent':user_agent,'Accept-Encoding':'identity',
            'Accept':'text/html,application/json,application/rss+xml,application/xml,text/plain;q=0.9',
            'Connection':'close'})
        response=conn.getresponse()
        headers={k.lower():v for k,v in response.getheaders()}
        if headers.get('content-encoding','identity').lower() not in ('','identity'):
            raise WebError('compressed response refused; bounded identity response required')
        try: declared=int(headers.get('content-length','0'))
        except ValueError: declared=0
        if declared>max_bytes: raise WebLimit('response exceeds byte limit')
        chunks=[];size=0
        while True:
            remaining=timeout-(time.monotonic()-started)
            if remaining<=0: raise WebLimit('response time limit reached')
            # HTTPResponse may own the socket file after getresponse() closes
            # the connection wrapper (Connection: close). Its existing timeout
            # remains effective; touching the closed wrapper fails on Windows.
            chunk=response.read1(min(65536,max_bytes+1-size))
            if not chunk: break
            size+=len(chunk)
            if size>max_bytes: raise WebLimit('response exceeds byte limit')
            chunks.append(chunk)
        return Response(url,response.status,headers,b''.join(chunks))
    except (OSError,http.client.HTTPException) as exc:
        raise WebError(f'network request failed: {type(exc).__name__} (errno {getattr(exc,"errno",None)})') from exc
    finally:
        conn.close()
        if sock is not None: sock.close()


class PublicWebClient:
    API_ENDPOINTS={('en.wikipedia.org','/w/api.php'),('api.crossref.org','/works')}

    def __init__(self,policy=None,*,transport=None,resolver=None,clock=None,sleeper=None):
        self.policy=policy or WebPolicy()
        self.transport=transport or network_get
        self.resolver=resolver or public_addresses
        self.clock=clock or time.monotonic
        self.sleep=sleeper or time.sleep
        self.started=self.clock();self.requests_used=0
        self.robots={};self.last_request={};self.visits=[]
        self.deferred_origins=set()

    def _check(self,url,api=False):
        url=canonical_url(url);p=urlsplit(url)
        from .research_sources import api_kind,source_domain
        kind=api_kind(url)
        if api and not kind: raise WebError('API policy exception is limited to documented public read endpoints')
        domains=self.policy.allowed_domains
        host=source_domain(url)
        if domains and not (api and kind=='discovery') and not any(host==d.lower().rstrip('.') or host.endswith('.'+d.lower().rstrip('.')) for d in domains):
            raise WebError('source domain is outside the allowed list')
        return url

    def _single(self,url):
        p=urlsplit(url);origin=(p.scheme,p.netloc)
        if origin in self.deferred_origins:raise WebError('origin rate-limited or unavailable; deferred for this run')
        if self.requests_used>=self.policy.max_requests: raise WebLimit('request limit reached')
        remaining=self.policy.max_seconds-(self.clock()-self.started)
        if remaining<=0: raise WebLimit('research time limit reached')
        # arXiv recommends >=3 seconds. Space unauthenticated GitHub reads
        # by six seconds, conservatively below its search quota per client.
        minimum=max(self.policy.min_interval,3.1 if p.hostname=='export.arxiv.org' else 6.1 if p.hostname=='api.github.com' else 0.)
        wait=self.last_request.get(origin,-1e9)+minimum-self.clock()
        if wait>0:
            if wait>=remaining: raise WebLimit('rate limit exceeds remaining research time')
            self.sleep(wait)
        addresses=self.resolver(p.hostname,443 if p.scheme=='https' else 80)
        # Recheck even an injected resolver: transports never receive a private IP.
        if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
            raise WebError('nonpublic address blocked')
        self.requests_used+=1;self.last_request[origin]=self.clock()
        self.visits.append(url)
        response=self.transport(url,addresses,min(self.policy.timeout,remaining),self.policy.max_bytes,self.policy.user_agent)
        if response.status in (429,503) or response.headers.get('x-ratelimit-remaining')=='0':self.deferred_origins.add(origin)
        if len(response.body)>self.policy.max_bytes: raise WebLimit('response exceeds byte limit')
        return response

    def _robots(self,url):
        p=urlsplit(url);origin=urlunsplit((p.scheme,p.netloc,'','',''))
        if origin not in self.robots:
            robot_url=origin+'/robots.txt'
            response=self.get(robot_url,robots=False)
            parser=RobotFileParser(robot_url)
            if response.status in (404,410): parser.parse([])
            elif response.status==200:
                if 'html' in response.headers.get('content-type',''):
                    raise WebError('robots response was HTML, policy unknown')
                parser.parse(response.body.decode('utf-8',errors='replace').splitlines())
            else: raise WebError(f'robots policy unavailable (HTTP {response.status}); fetch deferred')
            self.robots[origin]=parser
        parser=self.robots[origin]
        if not parser.can_fetch(self.policy.user_agent,url): raise WebError('robots.txt disallows this page')
        delay=parser.crawl_delay(self.policy.user_agent) or 0
        rate=parser.request_rate(self.policy.user_agent)
        if rate and rate.requests: delay=max(delay,rate.seconds/rate.requests)
        elapsed=self.clock()-self.last_request.get((p.scheme,p.netloc),-1e9)
        if delay>elapsed:
            wait=delay-elapsed
            if wait>self.policy.timeout or self.clock()-self.started+wait>=self.policy.max_seconds:
                raise WebLimit('site crawl delay exceeds this run; fetch deferred')
            self.sleep(wait)

    def get(self,url,*,api=False,robots=True):
        for hop in range(self.policy.max_redirects+1):
            url=self._check(url,api=api)
            if robots and not api: self._robots(url)
            response=self._single(url)
            if response.status not in (301,302,303,307,308): return response
            if hop==self.policy.max_redirects: raise WebLimit('redirect limit reached')
            location=response.headers.get('location')
            if not location: raise WebError('redirect missing location')
            new_url=urljoin(url,location)
            if urlsplit(url).scheme=='https' and urlsplit(new_url).scheme=='http':
                raise WebError('HTTPS downgrade redirect refused')
            url=new_url
        raise WebLimit('redirect limit reached')
