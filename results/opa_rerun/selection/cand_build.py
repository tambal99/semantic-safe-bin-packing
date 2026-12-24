import json, csv, gzip, sys, collections
REPO="/home/ulugbek/Documents/ulugbek/semantic-safe-bin-packing-relabel"
man=json.load(open(REPO+'/data/annotations/dataset_manifest.json'))['OPA-Full-Stress']['objects']
used={o['objaverse_uid'] for o in man}
lvis=json.load(gzip.open('/home/ulugbek/.objaverse/hf-objaverse-v1/lvis-annotations.json.gz'))
R=list(csv.DictReader(open(REPO+'/results/opa_identity_review/identity_review_201.csv')))
extra=set("Tomato_0419bd83 Candle_d9f66a5f Doughnut_f454bca8 Phone_ea423c67 Pitcher_f6680a5a Screwdriver_c31402b4 Tape_2159e8b2 Umbrella_f21a2fe1 Book_02230deb Colander_e650fec4 Cup_8a74ad02 Detergent_811e2e25 Pan_3b897495 Pen_0e57a865 Spatula_956a499a Spray_Bottle_dbf5eb75 Tape_c5c52334 Teapot_917ca243".split())
rep=[r for r in R if r['decision']=='replace' or r['experiment_id'] in extra]
need=collections.Counter(r['assigned_class'] for r in rep)
LV={'Apple':['apple'],'Banana':['banana'],'Book':['book'],'Bottle':['bottle'],'Bowl':['bowl'],'Calculator':['calculator'],
 'Candle':['candle'],'Colander':['colander'],'Cookie':['cookie'],'Cup':['cup'],'Detergent':['detergent'],'Doughnut':['doughnut'],
 'Drill':['drill'],'Fig':['fig_(fruit)'],'Fork':['fork'],'Notebook':['notebook'],'Orange':['orange_(fruit)'],
 'Pan':['frying_pan','pan_(for_cooking)'],'Pen':['pen'],'Phone':['cellular_telephone','telephone'],'Pitcher':['pitcher_(vessel_for_liquid)'],
 'Pot':['pot','saucepan'],'Scissors':['scissors'],'Screwdriver':['screwdriver'],'Spatula':['spatula'],'Strawberry':['strawberry'],
 'Tape':['tape_(sticky_cloth_or_paper)','duct_tape'],'Teapot':['teapot'],'Tomato':['tomato'],'Toothbrush':['toothbrush'],
 'Toothpaste':['toothpaste'],'Umbrella':['umbrella'],'Vase':['vase']}
SF=json.load(open('sketchfab_candidates.json'))
SFK={'Bleach':'bleach','Cigarettes':'cigarettes','Level':'level','Ruler':'ruler','Saw':'saw','Spray Bottle':'spray bottle'}
cands={}
for cls,n in sorted(need.items()):
    lst=[]
    if cls in SFK: lst+= [(u,'sketchfab:'+nm) for u,nm in SF[SFK[cls]]]
    if cls=='Bleach': lst+= [(u,'lvis:detergent') for u in sorted(lvis['detergent'])]
    for cat in LV.get(cls,[]): lst+= [(u,'lvis:'+cat) for u in sorted(lvis[cat])]
    seen=set(); L=[]
    for u,src in lst:
        if u in used or u in seen: continue
        seen.add(u); L.append((u,src))
    cands[cls]={'need':n,'cands':L}
    print(cls,n,len(L))
json.dump(cands,open('cands_all.json','w'),indent=1)
json.dump([{'n':r['n'],'id':r['experiment_id'],'class':r['assigned_class'],'seeds':r['seeds'],'reason':r['class_after_inspection'],
            'source':'ibragim_unresolved_decision' if r['experiment_id'] in extra else 'review_replace'} for r in rep],open('replace_60.json','w'),indent=1)
