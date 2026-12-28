"""No model: how often does a run use an identifier that it met only inside a text of the graph?"""
import glob,json,re,sys,collections,sqlite3
from concurrent.futures import ProcessPoolExecutor
ID=re.compile(r"[A-Za-z]{1,}[A-Za-z_:-]*\d[\w.:-]*")
def ids(s): return {t.strip(".,;:()").upper() for t in ID.findall(str(s))}
def split(c,key=None,out=None):
    """(identifiers given as such, all identifiers)"""
    given,seen=out if out is not None else (set(),set())
    if isinstance(c,dict):
        for k,v in c.items(): split(v,k,(given,seen))
    elif isinstance(c,list):
        for v in c: split(v,key,(given,seen))
    elif isinstance(c,str):
        seen|=ids(c)
        if key in("id","ids","seeds","handle"): given|=ids(c)|{c.upper()}
        if key=="sample": given|=ids(c.split(" ",1)[0])|{c.split(" ",1)[0].upper()}
    return given,seen
def run(f):
    db=sqlite3.connect(f"file:{f}?mode=ro&immutable=1",uri=True); ev=[(t,json.loads(p)) for t,p in db.execute("select type,payload from events order by seq")]
    q=ev[0][1]["question"]; given,seen=ids(q),set(); hits=[]
    turn=[]
    for t,p in ev:
        if t=="tool_call" and p["name"] in("describe","resolve_entity","expand","find_schema"):
            a=p.get("arguments") or {}
            for k in("from","target","text"):
                for v in (a.get(k) if isinstance(a.get(k),list) else [a.get(k)]):
                    for i in ids(v or ""):
                        if i in seen and i not in given and not str(v).startswith("set:"): hits.append((p["name"],k,i))
        if t=="tool_result":
            g,s=split(p.get("content")); given|=g; seen|=s
    return f,hits
if __name__=="__main__":
    fs=[f for d in sys.argv[1:] for f in glob.glob(d+"/**/*.sqlite",recursive=True)]
    with ProcessPoolExecutor(12) as p: r=list(p.map(run,fs,chunksize=16))
    h=[x for x in r if x[1]]; print(len(fs),"runs;",len(h),"with such a call;",sum(len(x[1]) for x in h),"uses",collections.Counter(y[0] for x in h for y in x[1]))
    for x in h[:6]: print(x[0].split("/")[-1],x[1][:3])
