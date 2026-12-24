import json, csv
C=json.load(open('cands_all.json')); INFO=json.load(open('cand_info.json'))
R=json.load(open('replace_60.json'))
PICK={'Apple':[0,1],'Banana':[0],'Bleach':[0,2,19,22],'Book':[1,4],'Bottle':[1],'Bowl':[1,3],'Calculator':[0],'Candle':[14],
'Cigarettes':[2],'Colander':[1],'Cookie':[1],'Cup':[2,6],'Detergent':[2],'Doughnut':[1],'Drill':[4,6],'Fig':[2,3,6],'Fork':[1,3],
'Level':[0,1,2],'Notebook':[0],'Orange':[0],'Pan':[0,2,3],'Pen':[0,1],'Phone':[0],'Pitcher':[0],'Pot':[1],'Ruler':[0],'Saw':[1],
'Scissors':[1],'Screwdriver':[0],'Spatula':[4],'Spray Bottle':[0],'Strawberry':[0,1],'Tape':[3,4],'Teapot':[0],'Tomato':[3,8,11,12],
'Toothbrush':[0],'Toothpaste':[0],'Umbrella':[0],'Vase':[0]}
# rejected candidates that precede a pick (visual review of the assembled, Z-up renders, 24 Dec 2026)
REJ={'Bleach':{1:'scene (hand animation)',3:'two bottles',4:'percolator, >300k faces',5:'anime prop',6:'anime figure',7:'badge',8:'sword',9:'scene',10:'figure',11:'sword',12:'sword',13:'prop',14:'>300k faces',15:'lying scan (wrong up axis)',16:'already used for Detergent',17:'incomplete scan',18:'incomplete scan',20:'box',21:'>300k faces'},
'Book':{0:'stack of books',2:'stack of books',3:'open book (closed single book preferred)'},
'Bottle':{0:'bottle with scan debris'},'Bowl':{0:'>300k faces',2:'>300k faces'},
'Candle':{0:'wall sconce',1:'candelabra',2:'jar and container',3:'jar',4:'candle in candlestick holder',5:'stylised scene',6:'candle on plate',7:'candle on stump',8:'cat figure',9:'stylised',10:'four candles',11:'candle on drip dish',12:'holder on ground plane',13:'ground plane'},
'Cigarettes':{0:'pack with loose cigarettes',1:'several packs'},'Colander':{0:'drain strainer'},'Cookie':{0:'not clearly a cookie'},
'Cup':{0:'cup and saucer, parts apart',1:'base debris',3:'mug with spoon',4:'not a cup',5:'>300k faces'},'Detergent':{0:'>300k faces',1:'lying scan (wrong up axis)'},
'Doughnut':{0:'broken scan'},'Drill':{0:'pumpjack',1:'drilling rig',2:'>300k faces',3:'robot arm',5:'>300k faces'},
'Fig':{0:'bowl of figs',1:'several fruits',4:'plate of figs',5:'cut fig and cube'},'Fork':{0:'not a table fork',2:'unclear (spoon-like)'},
'Pan':{1:'pan with food'},'Pot':{0:'scan with debris'},'Saw':{0:'motorbike'},'Scissors':{0:'garden shears'},
'Spatula':{0:'fork-like',1:'axe',2:'scoop',3:'fork-like'},'Tape':{0:'several objects',1:'scan noise',2:'tape dispenser'},
'Tomato':{0:'pot-shaped',1:'unclear shape',2:'>300k faces',4:'fragments',5:'fragments',6:'cut halves',7:'two tomatoes',9:'fragments',10:'fragments'}}
byc={}
for r in sorted(R,key=lambda r:int(r['n'])): byc.setdefault(r['class'],[]).append(r)
info={}
for k,v in INFO.items():
    cls=k.split(':')[0]
    for x in v: info[(cls,x.get('idx', v.index(x)))]=x
rows=[]; used=set()
for cls,lst in byc.items():
    picks=PICK[cls]; assert len(picks)==len(lst),(cls,picks,len(lst))
    for r,i in zip(lst,picks):
        u,src=C[cls]['cands'][i]; assert u not in used,(cls,u); used.add(u)
        inf=info.get((cls,i),{})
        assert inf.get('faces',0)<=300000,(cls,i,inf)
        new_id=f"{cls.replace(' ','_').title()}_{u[:8]}"
        rows.append({'review_row':r['n'],'original_id':r['id'],'class':cls,'original_seeds':r['seeds'],'original_object':r['reason'],
                     'decision_source':r['source'],'replacement_uid':u,'replacement_id':new_id,'candidate_source':src,
                     'candidate_rank':i,'faces_clean':inf.get('faces'),'name':inf.get('name',''),
                     'rejected_before':'; '.join(f"#{j}: {REJ.get(cls,{}).get(j,'?')}" for j in range(i) if j not in picks)})
miss=[(r['class'],r['rejected_before']) for r in rows if '?' in r['rejected_before']]
print('unexplained rejections:',miss)
w=csv.DictWriter(open('replacement_mapping_60.csv','w',newline=''),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
json.dump({r['original_id']:{'uid':r['replacement_uid'],'id':r['replacement_id'],'class':r['class']} for r in rows},open('replacement_mapping_60.json','w'),indent=1)
print(len(rows),'rows')
