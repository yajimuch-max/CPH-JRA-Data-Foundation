import tempfile, hashlib, json
from pathlib import Path
from collect_rating import Collector, BASE, links, tables
from bs4 import BeautifulSoup
class Response:
    def __init__(self,url,html,status=200):self.url=url;self.content=html.encode();self.status_code=status
    def raise_for_status(self):assert self.status_code==200
class Session:
    def __init__(self):self.headers={};self.calls=[]
    def get(self,url,**kwargs):
        self.calls.append(url)
        if url.endswith('g1/2025.html'):return Response(url,'<table><tr><td><a href="2025/feb.html">G1</a><a href="https://example.org/no.html">bad</a></td></tr></table>')
        if url.endswith('jyusyo/2025.html'):return Response(url,'<table><tr><td><a href="2025/02-g1.html#one">1</a><a href="2025/02-g1.html#two">2</a><a href="2025/03.html">future</a></td></tr></table>')
        return Response(url,'<table><tr><td rowspan="2">馬</td><td>120</td></tr></table>')
with tempfile.TemporaryDirectory() as d:
    s=Session();c=Collector(d,delay=0,session=s);c.year(2025,2);r=c.finish(2025,2025,2)
    assert r['saved_pages']==6 and r['failed_or_review']==0 and r['asof_verified']==0
    assert len(s.calls)==len(set(s.calls))==6
    assert not any('03.html' in x for x in s.calls)
    for rec in c.records.values():assert hashlib.sha256((Path(d)/rec['raw_path']).read_bytes()).hexdigest()==rec['sha256']
    assert len((Path(d)/'tables.jsonl').read_text().splitlines())==6
    assert tables(BeautifulSoup('<table><tr><td colspan="2">test</td></tr></table>','html.parser'))[0][0][0]['colspan']=='2'
print('PASS: mock collection, monthly cutoff, same-page deduplication, link scope, hashes, table spans')
