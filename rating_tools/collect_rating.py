"""Collect JRA rating source snapshots only. No changes to existing MASTERs."""
import argparse, csv, hashlib, json, re, time, zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
import requests
from bs4 import BeautifulSoup
BASE='https://www.jra.go.jp/datafile/ranking/'
JST=timezone(timedelta(hours=9))

def clean_url(base, href):
    url=urldefrag(urljoin(base,href))[0]; p=urlsplit(url)
    if p.scheme=='https' and p.netloc=='www.jra.go.jp' and not p.query and p.path.startswith('/datafile/ranking/'):
        return url
    return None

def links(soup,url,kind,year):
    pattern=(rf'/datafile/ranking/g1/{year}/[^/]+\.html?' if kind=='pre' else rf'/datafile/ranking/jyusyo/{year}/[^/]+\.html?')
    return sorted({u for a in soup.select('a[href]') if (u:=clean_url(url,a['href'])) and re.fullmatch(pattern,urlsplit(u).path,re.I)})

def tables(soup):
    out=[]
    for t in soup.find_all('table'):
        rows=[]
        for tr in t.find_all('tr'):
            if tr.find_parent('table') is not t: continue
            cells=[]
            for c in tr.find_all(['td','th'],recursive=False):
                if c.find('table'): continue
                cells.append({'text':c.get_text(' ',strip=True),'tag':c.name,'rowspan':c.get('rowspan','1'),'colspan':c.get('colspan','1')})
            if cells: rows.append(cells)
        if rows: out.append(rows)
    return out

class Collector:
    def __init__(self,root,delay=1.0,session=None):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.delay=delay
        self.s=session or requests.Session(); self.s.headers.update({'User-Agent':'AXIS rating research/1.0 (public JRA archive; sequential access)'})
        self.records={}; self.table_records=[]
    def get(self,url,kind,year):
        if url in self.records:
            rec=self.records[url]; return BeautifulSoup((self.root/rec['raw_path']).read_bytes(),'html.parser') if rec['status']=='saved' else None
        rec={'url':url,'kind':kind,'year':year,'status':'failed','http_status':'','retrieved_at_utc':'','sha256':'','raw_path':'','table_count':0,'error':'','asof_verified':False}
        self.records[url]=rec
        for attempt in range(3):
            try:
                time.sleep(self.delay)
                r=self.s.get(url,timeout=(10,30),allow_redirects=True);rec['http_status']=r.status_code
                if r.status_code in (403,404):
                    rec['error']=f'HTTP {r.status_code}';return None
                r.raise_for_status()
                if clean_url(url,r.url) != url: raise ValueError('unexpected redirect: '+r.url)
                raw=r.content; soup=BeautifulSoup(raw,'html.parser');ts=tables(soup)
                if not ts: raise ValueError('no HTML tables')
                # Raw source is never a verified historical publication version.
                sha=hashlib.sha256(raw).hexdigest(); rel=Path('raw')/urlsplit(url).path.removeprefix('/datafile/ranking/')/sha
                rel=rel.with_suffix('.html');p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
                rec.update(status='saved',retrieved_at_utc=datetime.now(timezone.utc).isoformat(),sha256=sha,raw_path=rel.as_posix(),table_count=len(ts),error='')
                self.table_records.append({'url':url,'sha256':sha,'kind':kind,'year':year,'tables':ts,'headings':[h.get_text(' ',strip=True) for h in soup.find_all(['h1','h2','h3','h4'])]})
                return soup
            except (requests.RequestException,ValueError) as e:
                rec['error']=str(e)
                if attempt<2:time.sleep(2**attempt)
        return None
    def year(self,y,last_month):
        for kind,sub in [('results','jyusyo'),('pre','g1')]:
            idx=BASE+f'{sub}/{y}.html';soup=self.get(idx,kind+'_index',y)
            found=links(soup,idx,kind,y) if soup else []
            if kind=='results':
                required={BASE+f'jyusyo/{y}/{m:02}.html' for m in range(1,last_month+1)}
                found=set(found)|required
                found=[u for u in found if not (m:=re.match(r'(\d{2})(?:[-.]|$)',urlsplit(u).path.rsplit('/',1)[-1])) or int(m[1])<=last_month]
            if soup and not found:
                self.records[idx]['status']='review';self.records[idx]['error']='no matching detail links'
            if kind=='results':
                # Also discover detail links from the monthly lists themselves.
                extra=set()
                for u in sorted(found):
                    page=self.get(u,kind+'_detail',y)
                    if page and re.search(r'/\d{2}\.html$',urlsplit(u).path):
                        extra.update(v for v in links(page,u,kind,y) if re.search(r'-g1\.html$',urlsplit(v).path))
                for u in sorted(extra-set(found)): self.get(u,kind+'_detail',y)
            else:
                for u in sorted(found): self.get(u,kind+'_detail',y)
    def finish(self,start,end,last_month):
        rows=sorted(self.records.values(),key=lambda x:x['url']); fields=list(rows[0])
        with (self.root/'manifest.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
        with (self.root/'tables.jsonl').open('w',encoding='utf-8') as f:
            for r in sorted(self.table_records,key=lambda x:x['url']): f.write(json.dumps(r,ensure_ascii=False)+'\n')
        n=sum(r['status']=='saved' for r in rows)
        summary={'start':start,'end':end,'last_month':last_month,'requested_pages':len(rows),'saved_pages':n,'failed_or_review':len(rows)-n,'asof_verified':0,'master_joined':False,'status':'raw_capture_only' if n==len(rows) else 'partial_raw_capture','note':'Historical publication timestamps and semantic completeness not verified. Never use as strict as-of features.'}
        (self.root/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');return summary

def main():
    p=argparse.ArgumentParser();p.add_argument('--start',type=int,default=2010);p.add_argument('--end',type=int,default=2026);p.add_argument('--last-month',type=int,default=12);p.add_argument('--out',type=Path,default=Path('rating_raw'));p.add_argument('--zip',type=Path,default=Path('RATING_RAW_COLLECTION.zip'));a=p.parse_args()
    now=datetime.now(JST);assert 2010<=a.start<=a.end<=now.year and 1<=a.last_month<=12 and (a.end<now.year or a.last_month<=now.month),'invalid date range'
    if a.out.exists() and any(a.out.iterdir()):p.error('output must be empty; retain old snapshot separately')
    c=Collector(a.out)
    for y in range(a.start,a.end+1):
        c.year(y,a.last_month if y==a.end else 12);print('year finished',y,flush=True)
    summary=c.finish(a.start,a.end,a.last_month)
    with zipfile.ZipFile(a.zip,'w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(a.out.rglob('*')):
            if f.is_file():z.write(f,f.relative_to(a.out))
    print(json.dumps(summary,ensure_ascii=False));return int(summary['failed_or_review']>0)
if __name__=='__main__':raise SystemExit(main())
