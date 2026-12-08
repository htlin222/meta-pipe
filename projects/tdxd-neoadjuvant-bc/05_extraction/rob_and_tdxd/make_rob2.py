import csv
L,S,H="Low","Some concerns","High"
rows=[
# trial,pmid,D1,D2,D3,D4,D5,overall,rationale
("DESTINY-Breast11 (T-DXd-THP vs ddAC-THP)","41130363",L,L,L,L,L,L,"IRT 1:1:1 (registry); open-label but pCR by central evaluation (registry); ITT FAS 321/320 all analysed; registered primary endpoint matches report."),
("DESTINY-Breast11 (T-DXd alone vs ddAC-THP)","41130363",S,L,L,L,S,S,"Arm closed early on IDMC advice (Mar 2024); later controls non-concurrent; 43.0% primary vs 51.4% supplementary analysis reported; central pCR."),
("NeoSphere","22153890",L,L,L,S,S,S,"Central dynamic allocation; ITT 417, missing pCR=non-responder (registry); open-label, assessor not stated; primary was breast pCR, tpCR secondary."),
("TRYPHAENA","23704196",S,L,L,S,S,S,"Allocation method not reported in sources read; ITT 73/75/77 (registry); open-label, local assessment presumed; pCR secondary to cardiac-safety endpoint; breast pCR primary-reported."),
("KRISTINE","29175149",L,L,L,S,L,S,"IRS permuted blocks (size 4), stratified; ITT 444; open-label with local pathology review of pCR (paper and registry)."),
("TRAIN-2","30413379",L,L,L,S,L,S,"Central minimisation software; pCR evaluable 418/438 (95%); open-label, pathology assessor not stated in abstract; registered pCR primary."),
("PREDIX HER2","34165503",S,L,L,S,L,S,"Randomisation/concealment not described in abstract (no PMC text); 197/202 evaluable; open-label, assessor not stated; crossover allowed (part of assigned strategy)."),
("PHERGain","34019819",L,L,L,S,S,S,"IRS central blocks of 5, stratified HR; ITT; pCR by local pathologist, open-label; non-comparative design, arm A pCR not primary."),
("neoCARHP","41576297",L,L,L,S,L,S,"Central IRS permuted blocks of 4; mITT 766/774 (99%); locally determined pCR in open-label trial."),
("Neo-peaks (JBCRG20)","31953696",L,L,L,L,L,L,"Minimisation (ER, menopause, T, N, institution); FAS 204/204; pCR by central histopathological review; response-guided switch in arm C is per protocol."),
("WSG-ADAPT-TP","28682681",S,L,S,S,L,S,"Abstract only: allocation method not reported; analysis population per arm unclear; open-label, pathology assessor not stated."),
("WSG-ADAPT-HER2+/HR-","28945833",S,L,L,S,S,S,"5:2 blocks of 21 stratified by centre (predictable, concealment unstated); ITT 92/42; open-label local pathology presumed; primary compared responder subset."),
("WSG-TP-II","37166817",S,L,S,S,L,S,"Abstract only (PMC text empty): allocation method unstated; pCR denominators vs 207 randomised unclear; open-label, assessor not stated."),
("I-SPY2 (Clark 2021)","34741023",S,L,S,S,S,H,"Adaptive randomisation, consent after randomisation, TH control 2010-2015 largely non-concurrent; mITT (treated only); local RCB pathology; Bayesian modelled pCR rates reported."),
("HELEN-006","39612919",L,L,L,S,L,S,"IRS permuted blocks of 4, stratified; mITT 669/689 (97%); open-label, pathology assessor not stated in abstract."),
("LiJJ2025 (SHR-A1811)","40049447",S,L,S,S,S,S,"Abstract only: randomisation method, analysis population and pCR definition not reported; open-label; pyrotinib arm off-network."),
]
with open('rob2.csv','w',newline='') as f:
    w=csv.writer(f); w.writerow(["trial","pmid","D1_randomisation","D2_deviations","D3_missing","D4_measurement","D5_selection","overall","rationale"])
    for r in rows:
        assert len(r[-1].split())<=30,(r[0],len(r[-1].split()))
        w.writerow(r)
print('ok')
