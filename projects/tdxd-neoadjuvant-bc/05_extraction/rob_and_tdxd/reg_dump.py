import json,sys
d=json.load(open(sys.argv[1]))
r=d.get('resultsSection',{})
for om in r.get('outcomeMeasuresModule',{}).get('outcomeMeasures',[]):
    print('##',om.get('title'),'|',om.get('paramType'),'|',om.get('unitOfMeasure'),'|',om.get('timeFrame','')[:200])
    print('  desc:',om.get('description','')[:600])
    print('  pop:',om.get('populationDescription','')[:400])
    g={x['id']:x['title'] for x in om.get('groups',[])}
    for dn in om.get('denoms',[]): print('  N:',[(g.get(c['groupId']),c['value']) for c in dn['counts']])
    for c in om.get('classes',[]) or []:
        for cat in c.get('categories',[]):
            print('  ',c.get('title',''),cat.get('title',''),[(g.get(m['groupId']),m.get('value'),m.get('lowerLimit'),m.get('upperLimit'),m.get('comment','')[:100]) for m in cat['measurements']])
    for a in om.get('analyses',[]) or []:
        print('  analysis:',a.get('statisticalMethod'),a.get('paramType'),a.get('paramValue'),a.get('ciLowerLimit'),a.get('ciUpperLimit'),a.get('pValue'),a.get('groupIds'))
ae=r.get('adverseEventsModule',{})
if ae:
    print('## AE timeframe',ae.get('timeFrame'),ae.get('description','')[:300])
    for eg in ae.get('eventGroups',[]): print('  ',eg['title'],'deaths',eg.get('deathsNumAffected'),'/',eg.get('deathsNumAtRisk'),'serious',eg.get('seriousNumAffected'),'/',eg.get('seriousNumAtRisk'),'other',eg.get('otherNumAffected'))
    if len(sys.argv)>2:
        kw=sys.argv[2].lower()
        for k in ('seriousEvents','otherEvents'):
            for e in ae.get(k,[]):
                if any(w in e['term'].lower() for w in kw.split(',')):
                    print('  ',k,e['term'],[(s['groupId'],s.get('numAffected'),s.get('numAtRisk')) for s in e['stats']])
