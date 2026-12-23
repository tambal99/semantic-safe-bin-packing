import csv, json, sys, collections
sys.path.insert(0,'/tmp/claude-1000/s/884991057439/scratchpad/idrev'); from decisions import D
DD="/tmp/claude-1000/s/884991057439/scratchpad/opa_diag/6160519_OPA_Diagnostics_22Dec/"
OUT="/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel/results/opa_identity_review/"
rev=list(csv.DictReader(open(DD+"Review_sampled_objects.csv",encoding="utf-8-sig")))
asm={r['uid'][:8]:r for r in csv.DictReader(open('/tmp/claude-1000/s/884991057439/scratchpad/idrev/assembly2.csv'))}
asm1={r['uid'][:8]:r for r in csv.DictReader(open('/tmp/claude-1000/s/884991057439/scratchpad/idrev/assembly.csv'))}
assert len(rev)==201 and len(D)==201
rows=[]
for i,r in enumerate(rev,1):
    cls,dec,note=D[i]; h=r['Experiment ID'].split('_')[-1]; a=asm[h]; a1=asm1[h]
    rows.append({"n":i,"experiment_id":r['Experiment ID'],"assigned_class":r['Assigned class'],"source_title":r['Source title'],
      "screen":r['Metadata screen'],"seeds":r['Seeds'],"lvis_category":a1['lvis'],"class_after_inspection":cls,"decision":dec,
      "parts_misplaced":a['parts_misplaced'],"max_part_offset_rel":a['max_part_offset_rel'],"nonuniform_global_scale":a['nonuniform_global'],
      "global_rotation_axis_aligned":a['global_rot_axis_aligned'],"glb_parts":a1['geometries'],"notes":note})
w=csv.DictWriter(open(OUT+"identity_review_201.csv","w",newline=""),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
c=collections.Counter(r['decision'] for r in rows); print(c)
print("priority decisions",collections.Counter(r['decision'] for r in rows if r['screen']=='Priority'))
# seeds / slots
for dec in ("replace","unresolved","keep_fix_assembly"):
    S=collections.Counter(); n=0
    for r in rows:
        if r['decision']==dec:
            for s in r['seeds'].split(): S[int(s)]+=1; n+=1
    print(dec,"slots",n,"by seed",dict(sorted(S.items())))
mis=[r for r in rows if r['parts_misplaced']=='True']; print("sampled misassembled",len(mis))
