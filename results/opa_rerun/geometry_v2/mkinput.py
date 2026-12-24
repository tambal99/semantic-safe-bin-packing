import json,glob,sys
out=[]
for f in sorted(glob.glob(sys.argv[1]+"/opa_*/OPA_Full_Stress_raw.jsonl")):
    for l in open(f):
        d=json.loads(l)
        if not d["config"].startswith("REF5"): out.append(d)
out.sort(key=lambda d:(d["seed"],d["config"]))
with open(sys.argv[2],"w") as g:
    for d in out: g.write(json.dumps(d)+"\n")
print(len(out))
