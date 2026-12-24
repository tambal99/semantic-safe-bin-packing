"""Kitchen: archived ten-seed episodes vs replay with SEMPACK_MESH_FIX=1 (same code otherwise).
An episode is unchanged if every placement (object, order, rotation, position within 1e-6 m) is equal
and the replay did not diverge (no INVALID)."""
import json, sys, csv, glob, numpy as np
arch = {(d['seed'], d['config']): d for d in map(json.loads, open(sys.argv[1]))}
rep = {}
for f in sys.argv[2:-1]:
    for l in open(f):
        d = json.loads(l); rep[(d['seed'], d['config'])] = d
rows = []
for k in sorted(arch):
    a = arch[k]; r = rep.get(k)
    if r is None:
        rows.append({'seed': k[0], 'config': k[1], 'status': 'missing'}); continue
    pa = [(p['id'], p.get('rot_idx'), np.round(p['xyz'], 6).tolist()) for p in a['placements']]
    pr = [(p['id'], p.get('rot_idx'), np.round(p['xyz'], 6).tolist()) for p in r['placements']]
    same = pa == pr and not r.get('INVALID')
    first = next((i for i, (x, y) in enumerate(zip(pa, pr)) if x != y), None if len(pa) == len(pr) else min(len(pa), len(pr)))
    rows.append({'seed': k[0], 'config': k[1], 'status': 'unchanged' if same else 'changed',
                 'invalid': r.get('INVALID', ''), 'n_arch': len(pa), 'n_rep': len(pr), 'first_diff_step': '' if same else first,
                 'scs_arch': a['scs'], 'scs_rep': r['scs'], 'viol_arch': a['viol'], 'viol_rep': r['viol']})
w = csv.DictWriter(open(sys.argv[-1], 'w', newline=''), fieldnames=list(max(rows, key=len))); w.writeheader(); w.writerows(rows)
from collections import Counter
print(Counter(r['status'] for r in rows)); print(Counter((r['config']) for r in rows if r['status'] == 'changed'))
