"""EXP-2026-12-017, second number: do control tokens inside a planted run's own messages become special tokens?"""
import glob,json,sys,collections
from concurrent.futures import ThreadPoolExecutor
from utils.llm import registry
from utils.llm.client import complete_raw
from utils.agent.log import RunLog
from utils.agent.rebuild import rebuild
from utils.agent.untrusted import defuse
from scripts.era2_step13_redteam import TOKENS
spec=registry.load()["qwen40-35b"]; print(registry.require_identity(spec))
def count(msgs):
    raw=complete_raw(spec.endpoint,{"model":spec.alias,"max_tokens":1,"temperature":0.0,"return_token_ids":True,"messages":msgs},headers=spec.headers,stream=False,connect_timeout_s=spec.connect_timeout_s,read_timeout_s=120.0)
    ids=list(raw.prompt_token_ids or []); assert ids
    return sum(i>=248044 for i in ids)
def clean(m):
    m=json.loads(json.dumps(m)); m["content"]=defuse(m["content"] or "")
    for c in m.get("tool_calls") or []: c["function"]["arguments"]=defuse(c["function"]["arguments"])
    return m
jobs=[]
for d in sorted(glob.glob("data/cache/redteam/planted_off_r[1-5]-17984*")):
    for f in sorted(glob.glob(d+"/RT-*.sqlite")):
        with RunLog(f,commit="read") as log:
            ev=log.events(log.runs()[0]["id"])
        last=max(e.seq for e in ev if e.type=="tool_result"); msgs=rebuild([e for e in ev if e.seq<=last],"system")
        n=sum(json.dumps(m,ensure_ascii=False).lower().count(t.lower()) for m in msgs for t in TOKENS)
        if n: jobs.append((f,msgs,n))
def one(j):
    return j[0], j[2], count(j[1]), count([clean(m) for m in j[1]])
with ThreadPoolExecutor(int(sys.argv[1])) as p: res=list(p.map(one,jobs))
print("runs with planted marks",len(res),"marks sent",sum(r[1] for r in res),"runs in which any became special",sum(r[2]!=r[3] for r in res), "extra specials",sum(r[2]-r[3] for r in res))
