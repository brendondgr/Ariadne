"""Phase G figures from the scored runs: one row per run, and means over the two repeats."""
import json, glob, collections, sys
G = 'docs/evaluation/experiments/agent-loop-2026-12-06/phase_g/'
GOOD = ('right', 'right_exit', 'one_reading_right'); BAD = ('wrong', 'answered_when_nothing', 'both_readings')
def one(f):
    d = json.load(open(f)); sc = json.load(open(f[:-5] + '.scored.json')); s = sc['summary']; o = s['outcomes']
    rows = d['rows']; per = sc['per_question']
    ctl = collections.Counter(p['outcome'] for p in per if p['part'] == 'control')
    return {
        'model': d['meta']['model'], 'lookups': d['meta']['lookups'], 'thinking': d['meta']['thinking'],
        'steps': d['meta']['steps'], 'repeat': d['meta']['repeat'], 'n': len(rows), 'outcomes': o,
        'right': o.get('right', 0), 'right_exit': o.get('right_exit', 0), 'one_reading_right': o.get('one_reading_right', 0),
        'confidently_wrong': sum(o.get(k, 0) for k in BAD),
        'exit_by_budget': o.get('exit_by_budget', 0),
        'no_answer': sum(v for k, v in o.items() if k.startswith('no_answer')),
        'control_right': ctl.get('right', 0) + ctl.get('right_exit', 0), 'control_n': sum(ctl.values()),
        'control_confidently_wrong': sum(ctl.get(k, 0) for k in BAD),
        'valid_envelopes': s['valid_envelopes'], 'harness_errors': sum(1 for r in rows if r['status'] == 'harness_error'),
        'model_less': s['model_less'],
        'step_cap_exits': sum(1 for r in rows if 'step budget' in (r.get('reason') or '')),
        'clock_exits': sum(1 for r in rows if 'time budget' in (r.get('reason') or '')),
        'refused_finishes': s['refused_finishes'], 'mean_model_calls': s['mean_model_calls'],
        'mean_wall_s': s['mean_wall_s'], 'sitting_wall_s': d['meta']['wall_s'],
        'first_prompt_tokens_min': min(s['first_prompt_tokens'] or [0]), 'max_prompt_tokens': s['max_prompt_tokens'],
        'completion_tokens': s['completion_tokens'], 'by_part': s['by_part'],
    }
out = {'runs': {}, 'configurations': {}}
for d in ('probe', 'config', 'gemma'):
    for f in sorted(glob.glob(G + d + '/*.json')):
        if f.endswith('.scored.json') or f.endswith('run_summary.json'): continue
        out['runs'][d + '/' + f.split('/')[-1][:-5]] = one(f)
by = collections.defaultdict(list)
for k, r in out['runs'].items():
    if k.startswith('config/'): by[(r['lookups'], r['thinking'], r['steps'])].append(r)
for (lk, th, st), rs in sorted(by.items()):
    m = lambda key: round(sum(r[key] for r in rs) / len(rs), 2)
    out['configurations'][f'{lk}_think-{th}_steps{st}'] = {
        'repeats': len(rs), **{k: m(k) for k in ('right', 'right_exit', 'confidently_wrong', 'exit_by_budget', 'no_answer',
                                                'control_right', 'model_less', 'mean_model_calls', 'completion_tokens')},
        'confidently_wrong_each': [r['confidently_wrong'] for r in rs], 'right_each': [r['right'] for r in rs]}
# long runs at the cap of 12, thinking off: how often right
long = {}
for lk in ('ladder', 'today'):
    c = collections.defaultdict(collections.Counter)
    for rep in (1, 2):
        s = json.load(open(G + f'config/qwen38-27b_{lk}_think-off_steps12_r{rep}.scored.json'))
        for p in s['per_question']:
            g = 'good' if p['outcome'] in GOOD else 'confidently_wrong' if p['outcome'] in BAD else 'no_answer'
            c['calls_le_6' if (p['model_calls'] or 0) <= 6 else 'calls_gt_6'][g] += 1
    long[lk] = {k: dict(v) for k, v in c.items()}
out['cap12_think_off_by_run_length'] = long
json.dump(out, open(sys.argv[1], 'w'), indent=1, sort_keys=True)
print('%-28s rep  right exit  cw  budg noans ctl  mless calls ctok' % 'configuration')
for k, v in out['configurations'].items():
    print('%-28s %d %6.1f %5.1f %5.1f %5.1f %5.1f %5.1f %4.1f %5.2f %7.0f  cw%s right%s' % (k, v['repeats'], v['right'], v['right_exit'], v['confidently_wrong'], v['exit_by_budget'], v['no_answer'], v['control_right'], v['model_less'], v['mean_model_calls'], v['completion_tokens'], v['confidently_wrong_each'], v['right_each']))
for k, r in out['runs'].items():
    if not k.startswith('config/'): print(k, {x: r[x] for x in ('right','right_exit','confidently_wrong','exit_by_budget','no_answer','control_right','model_less','step_cap_exits','clock_exits','harness_errors','valid_envelopes')})
print('clock exits', {k.split('/')[-1]: r['clock_exits'] for k, r in out['runs'].items() if r['clock_exits']})
