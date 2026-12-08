import json,sys
d=json.load(open(sys.argv[1]))
r=d.get('resultsSection')
if not r: print('NO RESULTS'); sys.exit()
pf=r.get('participantFlowModule',{})
for g in pf.get('groups',[]): print('FLOWGRP',g['id'],g['title'])
for per in pf.get('periods',[])[:1]:
  for m in per.get('milestones',[]):
    print('MILESTONE',m['type'],[(a['groupId'],a.get('numSubjects')) for a in m.get('achievements',[])])
kw=sys.argv[2].lower() if len(sys.argv)>2 else 'complete'
for m in r['outcomeMeasuresModule']['outcomeMeasures']:
  if kw in m['title'].lower() or kw in m.get('description','').lower():
    print('\n##',m['type'],m['title']); print('DESC',m.get('description','')[:600]); print('POP',m.get('populationDescription','')[:400]); print('UNIT',m.get('unitOfMeasure'),m.get('paramType'))
    gs={g['id']:g['title'] for g in m.get('groups',[])}
    for dn in m.get('denoms',[]): print('DENOM',[(gs.get(c['groupId']),c['value']) for c in dn['counts']])
    for c in m.get('classes',[]):
      for cat in c.get('categories',[]):
        print('  ',c.get('title',''),cat.get('title',''),[(gs.get(x['groupId']),x.get('value')) for x in cat['measurements']])
