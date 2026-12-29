exec(open('docs/research/experiments/EXP-2026-12-025-era2-shortened-name/data/measure.py').read())
import reversed as V
from types import SimpleNamespace as NS
from utils.agent.tools import Tools
from utils.agent.readings import _toks
def built(gs,q,ev):
    """the look-ups of one saved run through the built code: does it speak?"""
    res={p['id']:p.get('content') for t,p in ev if t=='tool_result' and p.get('name')=='resolve_entity'}
    tools={}; n=0
    for t,p in ev:
        if t!='tool_call' or p['id'] not in res: continue
        x=res[p['id']]; a=p.get('arguments') or {}
        if not isinstance(x,dict) or x.get('code') in('repeated_call','invalid_request') or not isinstance(a.get('text'),str) or not a['text'].strip(): continue
        g=a.get('graph') or gs[0]
        if g not in gs: continue
        if g not in tools:
            T=Tools.__new__(Tools); T.for_loop=True; T.question=q; T._shown_longer=set(); T.backend=None; T.name_dataset=g
            T.catalog=NS(labels=lambda:[]); T.handles=NS(put=lambda k,ids,**kw:NS(handle='set:1',kind=k,total=len(ids),ids=ids)); tools[g]=T
        n+=tools[g]._resolve_by_ladder(a['text'],a.get('label')).get('rule')=='L12'
    return n
def compare(name,items):
    c=Counter()
    for gs,q,ev in items:
        d=any(look(x,q,ev,Counter()) for x in gs); b=bool(built(gs,q,ev))
        c['runs']+=1; c['draft']+=d; c['built']+=b; c['both']+=d and b; c['draft only']+=d and not b; c['built only']+=b and not d
        if d!=b and 'private' not in name: print('  differs',name,gs,q[:140],'draft',d,'built',b,flush=True)
    print(name,dict(c),flush=True)
def new(private):
    for rnd in('reports-round1','reports'):
        for d in sorted(glob.glob(f'data-new-graphs/{rnd}/*')):
            g=os.path.basename(d)
            if g=='private-2' or (g=='private-1')!=private: continue
            for f in glob.glob(f'{d}/loop-*/*.sqlite'):
                if '-repeat/' in f: continue
                for r,gg,q,ev in runs_of(f):
                    gg=json.loads(gg) if gg[:1]=='"' else gg
                    yield [gg if (ns.REPO/'data/graphs'/gg).exists() else g],q,ev
def s11():
    for f,ld in V.jobs11():
        if 'heldout' in f or 'heldout' in ld or 'held-out' in f or 'ladder' not in f: continue
        for row in json.load(open(f))['rows']:
            p=ld+'/'+re.sub(r'[^A-Za-z0-9]+','_',row['case_id'])+'.sqlite'
            if row.get('path')=='fast' or not os.path.exists(p): continue
            for r,g,q,ev in runs_of(p):
                gs=json.loads(g) if g[:1] in '"[' else g; yield [gs] if isinstance(gs,str) else gs,q,ev
def s12():
    IT=json.load(open('docs/research/experiments/EXP-2026-12-016-era2-clarify-measurement/data/items.json')); IT=IT if isinstance(IT,list) else IT['items']; U={re.sub(r'[^A-Za-z0-9]+','_',str(i.get('id'))) for i in IT if i.get('part')=='U'}
    for f in glob.glob('/home/bdgr/Agents/Ariadne/.claude/worktrees/era2-step-12-clarify-98c71c/data/step12-logs/023/*/*.sqlite'):
        if os.path.basename(f)[:-7] in U: continue
        for r,g,q,ev in runs_of(f):
            gs=json.loads(g) if g[:1] in '"[' else g; yield [gs] if isinstance(gs,str) else gs,q,ev
for n,i in(('new graphs',new(False)),('private-1',new(True)),('step 12',s12()),('step 11',s11())):
    compare(n,i)
