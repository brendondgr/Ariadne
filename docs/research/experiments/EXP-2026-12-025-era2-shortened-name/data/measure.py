"""EXP-2026-12-025, before any code: which saved runs would the shortened-name rule touch? No model, no store.
Private graph: counts only."""
import glob,json,os,re,sqlite3,sys,tempfile
from collections import Counter,defaultdict
from pathlib import Path
sys.path.insert(0,'.'); sys.path.insert(0,os.path.expanduser('~/.config/Claude/side-session-notes/local_ae6997c2-df80-478c-ad90-2346d4439339/step14-reversed-link'))
from utils.specialists.schema import namesearch as ns
from utils.specialists.resolve import ladder as L
here=Path('.').resolve(); tmp=Path(tempfile.mkdtemp())
(tmp/'data/graphs').mkdir(parents=True)
for p in [*(here/'data/graphs').iterdir(),*(here/'data-new-graphs/graphs').iterdir()]:
    t=tmp/'data/graphs'/p.name
    if not t.exists() and p.name!='private-2': t.symlink_to(p.resolve())
ns.REPO=tmp
W=L._WORD_RE
def spans(words,ds):
    ix=L.exact_index(ds); out=defaultdict(set)
    for n,w in enumerate(words):
        for i in ix.first.get(w,()):
            e=ix.entries[i]
            if tuple(words[n:n+len(e.words)])==e.words and len(e.words)>1: out[(n,n+len(e.words))].add(e.entity_id)
    return out
memo={}
def speaks(ds,question,name,eid):
    k=(ds,question,name,eid)
    if k not in memo: memo[k]=_speaks(*k)
    return memo[k]
def _speaks(ds,question,name,eid):
    q=W.findall(question.lower()); m=W.findall(name.lower()); 
    at=[i for i in range(len(q)-len(m)+1) if q[i:i+len(m)]==m] if m else []
    if not at: return None
    sp=[(a,b,ids) for (a,b),ids in spans(q,ds).items() if b-a>len(m)]
    found=set()
    for i in at:
        c=[(b-a,ids) for a,b,ids in sp if a<=i and i+len(m)<=b]
        if not c: return None
        top=max(x for x,_ in c); ids=set().union(*(s for x,s in c if x==top))
        if eid in ids or any(eid in s for _,s in c): return None
        found|=ids
    return found
def runs_of(f):
    db=sqlite3.connect(f'file:{f}?mode=ro&immutable=1',uri=True)
    ev=defaultdict(list)
    for r,t,p in db.execute("select run_id,type,payload from events where type in('tool_call','tool_result','clarification') order by run_id,seq"): ev[r].append((t,json.loads(p)))
    for r,g,q in db.execute('select id,graph,question from runs'): yield r,g,q,ev[r]
def look(g,q,ev,c):
    """(spoke on a found look-up, spoke on another status)"""
    a={p['id']:p.get('arguments') or {} for t,p in ev if t=='tool_call'}; hit=[]
    for t,p in ev:
        if t!='tool_result' or p.get('name')!='resolve_entity': continue
        x=p.get('content'); c['look-ups']+=1
        if not isinstance(x,dict) or x.get('status')!='found' or not x.get('candidates'): continue
        k=x['candidates'][0]
        if k.get('how') not in('name','alias'): continue
        c['found by name']+=1
        s=speaks(g,q,str(k.get('matched') or k.get('name')),str(k['id']))
        if s: hit.append((k,s,a.get(p['id'],{}))); c['look-ups touched']+=1
    return hit
