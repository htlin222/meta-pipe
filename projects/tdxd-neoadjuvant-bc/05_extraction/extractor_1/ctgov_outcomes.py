import json,sys
d=json.load(open(sys.argv[1]))
rs=d['resultsSection']
groups={}
for g in rs['participantFlowModule']['groups']: print('FLOW',g['id'],g['title'])
for p in rs['participantFlowModule']['periods'][:1]:
    for m in p['milestones']:
        print('MS',m['type'],[(a['groupId'],a.get('numSubjects')) for a in m['achievements']])
for om in rs['outcomeMeasuresModule']['outcomeMeasures']:
    t=om['title']
    if 'omplete' not in t and 'pCR' not in t: continue
    print('\n##',om['type'],t,'|',om.get('unitOfMeasure'),'|',om.get('populationDescription','')[:300])
    gt={g['id']:g['title'] for g in om['groups']}
    for den in om.get('denoms',[]):
        print(' DENOM',[(gt[c['groupId']],c['value']) for c in den['counts']])
    for cl in om.get('classes',[]):
        for cat in cl.get('categories',[]):
            print(' ',cl.get('title',''),cat.get('title',''),[(gt[m['groupId']],m.get('value')) for m in cat['measurements']])
