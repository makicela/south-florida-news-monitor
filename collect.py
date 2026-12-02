#!/usr/bin/env python3
"""One-shot RSS/Atom collector for GitHub Actions; publishes static JSON."""
import concurrent.futures as cf
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sqlite3
import threading
import time
import urllib.parse as u
import urllib.request as req
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SOURCES=json.loads((ROOT/'sources.json').read_text(encoding='utf-8'))
NAMES={s['name'] for s in SOURCES}
PLATFORMS=['Website','Facebook','Instagram','YouTube','TikTok']
INTERVALS=[15,30,60,360,720,1440]
LOCK=threading.RLock()
WAKE=threading.Event()
DB=ROOT/'.archive'/'monitor.sqlite3'
WORKFLOW=ROOT/'.github'/'workflows'/'monitor.yml'
UTC=dt.timezone.utc

def now(): return dt.datetime.now(UTC).isoformat()
def parse_date(s):
    if not s: return None
    try:
        try: d=dt.datetime.fromisoformat(s.strip().replace('Z','+00:00'))
        except ValueError: d=email.utils.parsedate_to_datetime(s.strip())
        if d.tzinfo is None: return None
        return d.astimezone(UTC).isoformat()
    except (ValueError,TypeError,OverflowError): return None

SCHEDULES={
    '7,22,37,52 * * * *':15,
    '7,37 * * * *':30,
    '7 * * * *':60,
    '7 */6 * * *':360,
    '7 */12 * * *':720,
    '7 0 * * *':1440,
}

def settings():
    # Never persist or publish feed credentials. Fail fast on invalid configuration.
    raw=os.environ.get('SOCIAL_FEEDS_JSON','').strip()
    try:
        feeds=json.loads(raw) if raw else {}
        if not isinstance(feeds,dict): raise ValueError
        for name,platforms in feeds.items():
            if name not in NAMES or not isinstance(platforms,dict): raise ValueError
            for platform,url in platforms.items():
                if platform not in PLATFORMS or not isinstance(url,str): raise ValueError
                if u.urlparse(url).scheme!='https' or not u.urlparse(url).hostname: raise ValueError
    except (ValueError,TypeError):
        raise SystemExit('Invalid SOCIAL_FEEDS_JSON. See README for expected format.') from None
    match=re.search(r"- cron: '([^']+)'",WORKFLOW.read_text(encoding='utf-8'))
    interval=SCHEDULES.get(match.group(1)) if match else None
    return {'interval':interval,'feeds':feeds}

def db():
    conn=sqlite3.connect(DB,timeout=30); conn.row_factory=sqlite3.Row
    return conn

def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS posts(id TEXT PRIMARY KEY, source TEXT, platform TEXT, title TEXT, url TEXT, published TEXT, discovered TEXT, summary TEXT, origin TEXT);
        CREATE TABLE IF NOT EXISTS status(source TEXT,platform TEXT,state TEXT,detail TEXT,checked TEXT,PRIMARY KEY(source,platform));''')

def fetch(url):
    if u.urlparse(url).scheme not in ('http','https'): raise ValueError('HTTP(S) feeds only')
    request=req.Request(url,headers={'User-Agent':'SouthFloridaNewsMonitor/1.0 (RSS reader)','Accept':'application/rss+xml, application/atom+xml, application/xml, text/html, */*'})
    with req.urlopen(request,timeout=12) as r:
        data=r.read(5_000_001)
        if len(data)>5_000_000: raise ValueError('Feed exceeds 5 MB')
        return data,r.geturl()

class FeedLinks(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and 'alternate' in a.get('rel','').lower().split() and ('rss' in a.get('type','') or 'atom' in a.get('type','')) and a.get('href'): self.links.append(a['href'])

def clean(s): return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s or ''))).strip()
def local(t): return t.rsplit('}',1)[-1]
def field(el,*keys):
    for key in keys:
        for child in el:
            if local(child.tag)==key:
                if child.text and child.text.strip(): return child.text.strip()
    return ''

def parse_feed(data,source,platform,origin,base):
    root=ET.fromstring(data)
    if local(root.tag).lower() not in ('rss','feed','rdf'): raise ValueError('Not an RSS/Atom feed')
    out=[]
    for el in root.iter():
        if local(el.tag) not in ('item','entry'): continue
        title=clean(field(el,'title')); link=field(el,'link')
        if not link:
            for ch in el:
                if local(ch.tag)=='link' and ch.get('rel','alternate')=='alternate' and ch.get('href'):
                    link=ch.get('href'); break
        link=u.urljoin(base,link) if link else ''
        parsed=u.urlparse(link)
        if not title or parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password: continue
        # Avoid publishing obvious authentication parameters in item URLs.
        if any(k.lower() in {'token','access_token','api_key','apikey','key','password','signature','auth','sig','secret'} for k,v in u.parse_qsl(parsed.query)): continue
        date=parse_date(field(el,'pubDate','published','date'))
        # Updated timestamps are not presented as original publication times.
        desc=clean(field(el,'description','summary'))[:220] if platform!='Website' else ''
        out.append({'source':source,'platform':platform,'title':title[:500],'url':link,'published':date,'discovered':now(),'summary':desc,'origin':origin})
    return out

def store(rows):
    with db() as c:
        for r in rows:
            key=hashlib.sha256((r['source']+'|'+r['platform']+'|'+r['url']).encode()).hexdigest()
            c.execute('INSERT INTO posts VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title, published=COALESCE(excluded.published,posts.published), summary=excluded.summary, origin=excluded.origin', (key,*[r[k] for k in ('source','platform','title','url','published','discovered','summary','origin')]))

def status(source,platform,state,detail):
    with db() as c: c.execute('INSERT OR REPLACE INTO status VALUES(?,?,?,?,?)',(source,platform,state,detail,now()))

def safe_error(e):
    # Exception messages can contain private feed URLs. Do not publish them.
    code=getattr(e,'code',None)
    return f'HTTP {code}' if isinstance(code,int) else type(e).__name__

def collect(s,p,cfg):
    name=s['name']; custom=cfg.get('feeds',{}).get(name,{}).get(p,'').strip(); urls=[]; errors=[]
    if custom: urls=[custom]
    elif p=='Website': urls=list(s.get('feeds',[]))
    elif p=='YouTube' and s.get('youtube'): urls=['https://www.youtube.com/feeds/videos.xml?channel_id='+s['youtube']]
    if not custom and p=='Website' and s.get('website') and s.get('discover',True):
        # Try known feeds first. If none work, discover publisher-advertised RSS/Atom.
        pass
    elif not urls:
        status(name,p,'Needs feed','Add an approved RSS/Atom feed for this account. Direct profile access is not automated.'); return
    tried=set()
    def attempt(url):
        tried.add(url)
        try:
            data,final=fetch(url); rows=parse_feed(data,name,p,'Configured feed' if custom else ('YouTube uploads' if p=='YouTube' else 'Publisher feed'),final)
            # Avoid accidentally ingesting national CBS or other outlets from an incorrect candidate.
            if p=='Website' and not custom and name=='CBS Miami': rows=[r for r in rows if '/miami/' in r['url']]
            store(rows); status(name,p,'Connected',f'{len(rows)} entries returned in latest check'); return True
        except Exception as e: errors.append(safe_error(e)); return False
    for url in urls:
        if attempt(url): return
    if not custom and p=='Website' and s.get('website') and s.get('discover',True):
        try:
            page,base=fetch(s['website']); parser=FeedLinks(); parser.feed(page.decode('utf-8','replace'))
            for link in parser.links[:5]:
                url=u.urljoin(base,link)
                if url not in tried and attempt(url): return
        except Exception as e: errors.append(safe_error(e))
    if errors: status(name,p,'Unavailable','Latest scan failed: '+errors[-1]+'. Earlier posts are retained.')
    else: status(name,p,'Needs feed','No publisher-advertised RSS/Atom feed found. Configure a feed.')

def scan(cfg):
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        jobs={pool.submit(collect,s,p,cfg):(s['name'],p) for s in SOURCES for p in PLATFORMS}
        for j in cf.as_completed(jobs):
            try: j.result()
            except Exception as e:
                source,platform=jobs[j]
                status(source,platform,'Unavailable','Collection failed: '+safe_error(e))

def profile(s,p):
    if p=='Website' and s.get('website'): return s['website'],True
    if p=='YouTube' and s.get('youtube'):return 'https://www.youtube.com/channel/'+s['youtube'],True
    if p in s.get('profiles',{}):return s['profiles'][p],True
    domains={'Facebook':'facebook.com','Instagram':'instagram.com','YouTube':'youtube.com','TikTok':'tiktok.com','Website':''}
    return 'https://www.google.com/search?'+u.urlencode({'q':s.get('search',s['name'])+(' site:'+domains[p] if domains[p] else ' official website')}),False

def snapshot(cfg, completed):
    cutoff=(dt.datetime.now(UTC)-dt.timedelta(days=7)).isoformat()
    with db() as c:
        # A rolling working feed, not a guaranteed historical archive.
        c.execute('DELETE FROM posts WHERE COALESCE(published,discovered) < ?', (cutoff,))
        c.execute('DELETE FROM posts WHERE id NOT IN (SELECT id FROM posts ORDER BY COALESCE(published,discovered) DESC LIMIT 4000)')
        rows=[dict(r) for r in c.execute('SELECT * FROM posts ORDER BY COALESCE(published,discovered) DESC')]
        states=[dict(r) for r in c.execute('SELECT * FROM status')]
    sources=[{'name':s['name'],'group':s['group'],'platforms':{p:{'url':profile(s,p)[0],'direct':profile(s,p)[1]} for p in PLATFORMS}} for s in SOURCES]
    present={(r['source'],r['platform']) for r in states}
    for s in SOURCES:
        for p in PLATFORMS:
            if (s['name'],p) not in present:
                states.append({'source':s['name'],'platform':p,'state':'Pending','detail':'No completed check yet','checked':None})
    return {'posts':rows,'status':states,'sources':sources,'interval':cfg['interval'],'running':False,'last_scan':completed,'next_scan':None}

def main():
    cfg=settings()
    init()
    scan(cfg)
    payload=snapshot(cfg,now())
    out=ROOT/'site'/'data.json'
    out.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(f"Published {len(payload['posts'])} records; {sum(r['state']=='Connected' for r in payload['status'])} of 70 feeds responded.")

if __name__=='__main__':main()
