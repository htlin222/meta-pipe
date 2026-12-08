import csv
C=["trial","pmid_source","arm_label","regimen","node","n_randomised","pcr_events","pcr_definition","pcr_pct_reported","bpcr_events","hr_positive_pct","phase","region","stage_or_risk","nma_eligible","exclusion_reason","source_quote","notes","n_pcr_analysed"]
R=[]
def a(*v): 
    assert len(v)==len(C),(v[0],v[2],len(v)); R.append(dict(zip(C,v)))
TPCR="ypT0/is ypN0"
# ---------------- ELIGIBLE ----------------
q="pCR rates were 43.0% (T-DXd, n = 123), 67.3% (T-DXd-THP, n = 216), and 56.3% (ddAC-THP, n = 180)."
db="41130363 (abstract); CT.gov NCT05113251 results (FAS denominators)"
a("DESTINY-Breast11",db,"T-DXd (Arm A)","T-DXd 5.4 mg/kg q3w x8","TDXd",286,123,TPCR+" (ITT)","43.0","","","III","global (18 countries)",">=cT3cN0 or cT0-4cN1-3 (high risk)","yes","",q,"Arm closed early on IDMC recommendation; ddAC-THP comparator includes patients randomised after closure (non-concurrent controls for this contrast). CT.gov: 43.01% of 286.",286)
a("DESTINY-Breast11",db,"T-DXd-THP (Arm B)","T-DXd x4 -> paclitaxel+trastuzumab+pertuzumab x4","TDXd_THP",321,216,TPCR+" (ITT)","67.3","","73.5","III","global (18 countries)",">=cT3cN0 or cT0-4cN1-3 (high risk)","yes","",q,"HR+ % = 236/321 (abstract HR+ subgroup n/N 145/236). CT.gov 67.29% of 321.",321)
a("DESTINY-Breast11",db,"ddAC-THP (Arm C)","ddAC x4 -> paclitaxel+trastuzumab+pertuzumab x4","A_HP",320,180,TPCR+" (ITT)","56.3","","73.4","III","global (18 countries)",">=cT3cN0 or cT0-4cN1-3 (high risk)","yes","",q,"HR+ % = 235/320. CT.gov 56.25% of 320.",320)
q="220 (66·3% [95% CI 61·2-71·4]) patients in the nab-paclitaxel group had a pathological complete response, compared with 194 (57·6% [52·3-62·9])"
a("HELEN-006","39612919 (abstract)","nab-paclitaxel group","nab-paclitaxel weekly + H + P x6 cycles","THP",343,220,TPCR+" (mITT: started treatment)","66.3","","","III","China","stage II-III","yes","",q,"pCR analysed in mITT (332 treated of 343 randomised); ITT analysis not reported.",332)
a("HELEN-006","39612919 (abstract)","docetaxel plus carboplatin group","docetaxel + carboplatin + H + P x6","TCbHP",346,194,TPCR+" (mITT)","57.6","","","III","China","stage II-III","yes","",q,"mITT 337 of 346 randomised.",337)
q="pathological complete response was achieved by 99 (44·4%) of 223 patients ... and 123 (55·7%) of 221 patients"
a("KRISTINE","29175149 (abstract)","T-DM1 + pertuzumab","T-DM1 + pertuzumab x6","TDM1P",223,99,TPCR+" (ITT, local)","44.4","","","III","global","stage II-III, >2 cm","yes","",q,"",223)
a("KRISTINE","29175149 (abstract)","TCH + pertuzumab","docetaxel + carboplatin + H + P x6","TCbHP",221,123,TPCR+" (ITT, local)","55.7","","","III","global","stage II-III, >2 cm","yes","",q,"",221)
q="The pCR rate was 63.2% for mono-SHR-A1811 ... and 64.4% for PCbHP"
a("LiJJ2025 (SHR-A1811)","40049447 (abstract)","mono-SHR-A1811","SHR-A1811 (trastuzumab rezetecan) monotherapy 24 wk","SHRA1811",87,55,"pCR (definition not stated in abstract)","63.2","","~45 (overall)","II","China","stage II-III (70% stage III)","yes","",q,"events derived from % (0.632*87=54.98); denominator assumed = randomised; full text (Ann Oncol) not accessible to confirm ITT/definition.",87)
a("LiJJ2025 (SHR-A1811)","40049447 (abstract)","SHR-A1811 plus pyrotinib","SHR-A1811 + pyrotinib","NONE",88,55,"pCR (definition not stated in abstract)","62.5","","~45 (overall)","II","China","stage II-III","no (arm dropped)","pyrotinib arm maps to no node",q.replace("63.2% for mono-SHR-A1811","62.5% for SHR-A1811 plus pyrotinib") if False else "62.5% for SHR-A1811 plus pyrotinib (44.7% for HR positive and 76% for HR negative)","events derived from % (0.625*88=55.0).",88)
a("LiJJ2025 (SHR-A1811)","40049447 (abstract)","PCbHP","nab-paclitaxel + carboplatin + H + P","TCbHP",90,58,"pCR (definition not stated in abstract)","64.4","","~45 (overall)","II","China","stage II-III","yes","",q,"events derived from % (0.644*90=57.96).",90)
q="CpCR 29 (56.9%) 37 (71.2%) 58 (57.4%) [Table 2, groups A, B, C; full analysis set N = 204]"
src="31953696 (PMC7031180 full text, Table 2)"
a("Neo-peaks (JBCRG20)",src,"Group A","TCbHP x6","TCbHP",51,29,"comprehensive pCR ypT0/Tis ypN0 (central review)","56.9",29,"58.8 (ER+)","II","Japan","cT1c-T3, cN0-1","yes","",q,"bpCR = CpCR (table footnote: no node-positive patient achieved CpCR, so breast-only rate identical).",51)
a("Neo-peaks (JBCRG20)",src,"Group B","TCbHP x4 -> T-DM1+P x4","NONE",52,37,"comprehensive pCR ypT0/Tis ypN0","71.2",37,"55.8 (ER+)","II","Japan","cT1c-T3, cN0-1","no (arm dropped)","sequence TCbHP->T-DM1+P maps to no node",q,"",52)
a("Neo-peaks (JBCRG20)",src,"Group C (response-guided)","T-DM1+P x4 (+ET if ER+); responders +2 cycles, non-responders (21) switched to FEC x4","TDM1P",101,58,"comprehensive pCR ypT0/Tis ypN0","57.4",58,"58.4 (ER+)","II","Japan","cT1c-T3, cN0-1","yes","",q,"Response-adaptive: mapped by initial regimen (as for PHERGain); 21/101 got FEC; concurrent endocrine therapy in ER+. Randomised 1:1:2.",101)
q="pCR ypT0/is ypN0 ... 23 (21.5%) 42 (39.3%) 12 (11.2%) 17 (17.7%) [FDA Perjeta label Table 9, ITT]"
src="22153890 (abstract, bpCR); FDA PERJETA label Table 9 (tpCR); CT.gov NCT00545688"
a("NeoSphere",src,"Group A","trastuzumab + docetaxel x4","TH",107,23,TPCR+" (ITT)","21.5",31,"46.7","II","global","operable, locally advanced or inflammatory","yes","",q,"Primary endpoint was breast pCR (31/107). tpCR events from FDA label; CT.gov 'pCR and negative nodes' 21.5% concordant. HR+ 50/107 (CT.gov).",107)
a("NeoSphere",src,"Group B","pertuzumab + trastuzumab + docetaxel x4","THP",107,42,TPCR+" (ITT)","39.3",49,"46.7","II","global","operable, locally advanced or inflammatory","yes","",q,"HR+ 50/107.",107)
a("NeoSphere",src,"Group C","pertuzumab + trastuzumab x4 (no chemo)","HP",107,12,TPCR+" (ITT)","11.2",18,"47.7","II","global","operable, locally advanced or inflammatory","yes","",q,"HR+ 51/107 (1 unknown).",107)
a("NeoSphere",src,"Group D","pertuzumab + docetaxel x4","TP",96,17,TPCR+" (ITT)","17.7",23,"47.9","II","global","operable, locally advanced or inflammatory","yes","",q,"HR+ 46/96.",96)
q="total pathologic complete response rates were 39.3% (86 of 219) in the pertuzumab group and 21.8% (24 of 110) in the placebo group"
a("PEONY","31647503 (abstract)","pertuzumab group","pertuzumab + trastuzumab + docetaxel x4","THP",219,86,TPCR+" (IRC, ITT)","39.3","","","III","Asia","early (T2-3 N0-1) or locally advanced, >2 cm","yes","",q,"2:1 randomisation; double-blind placebo.",219)
a("PEONY","31647503 (abstract)","placebo group","placebo + trastuzumab + docetaxel x4","TH",110,24,TPCR+" (IRC, ITT)","21.8","","","III","Asia","early or locally advanced, >2 cm","yes","",q,"",110)
q="pCR rates based on treatment | Overall | 151 | 42 ... Group A | 50 | 70 ... Group B | 101 | 35 [Table 1, full trial population]"
src="38995291 (PMC11393543 Table 1, full population N=356); 34019819 (abstract: 71 vs 285 randomised; 86/227 PET-responders)"
a("PHERGain",src,"Group A","docetaxel + carboplatin + H(SC) + P x6","TCbHP",71,50,TPCR+" (local)","70",'',"66 (overall)","II","Europe","stage I-IIIA, >=1.5 cm","yes","",q,"1:4 randomisation, non-comparative design. Group-level pCR taken from HER2DX companion Table 1 (full-trial columns); primary Lancet Oncol paper not accessible. Denominator assumed ITT (71).",71)
a("PHERGain",src,"Group B","HP (+ET if HR+) x2 then PET-adapted: responders HP x6 more; non-responders (58) switched to TCHP x6","HP",285,101,TPCR+" (local)","35",'',"66 (overall)","II","Europe","stage I-IIIA, >=1.5 cm","yes","",q,"Mapped by initial regimen (ITT) per eligibility rules; 58/285 PET non-responders received TCHP; 86/227 responders pCR matches primary paper. Strongly biased toward HP+chemo.",285)
q="Pathologic complete response was achieved in 45 patients in the standard group (45.5% ...) and 43 patients in the investigational group (43.9%"
src="34165503 (abstract + PMC8227457 full text)"
a("PREDIX HER2",src,"Standard (DTP)","docetaxel + trastuzumab + pertuzumab x6","THP",103,45,"ypT0/Tis ypN0","45.5","","66.7 (66/99)","II","Sweden","tumour >20 mm and/or node-positive","yes","",q,"202 randomised; 99 analysed in standard arm (4 excluded: 2 consent withdrawal, 2 disseminated disease); n_randomised 103 derived (202-99-98 exclusions allocation per full text). Crossover allowed.",99)
a("PREDIX HER2",src,"Investigational (T-DM1)","T-DM1 x6","TDM1",99,43,"ypT0/Tis ypN0","43.9","","60.2 (59/98)","II","Sweden","tumour >20 mm and/or node-positive","yes","",q,"98 analysed (1 withdrew consent after neoadjuvant treatment); n_randomised 99 derived.",98)
q="A pathological complete response was recorded in 141 (67%, 95% CI 60-73) of 212 patients in the anthracycline group and in 140 (68%"
a("TRAIN-2","30413379 (abstract)","anthracycline group","FEC-T+P x3 -> paclitaxel + carboplatin + H + P x6","A_HP",219,141,TPCR+" (evaluable)","67","","58.2 (overall HR+)","III","Netherlands","stage II-III","yes","",q,"Analysed in evaluable population 212/219 (7 not evaluable); ITT-conservative would be 141/219.",212)
a("TRAIN-2","30413379 (abstract)","non-anthracycline group","paclitaxel + carboplatin + H + P x9","TCbHP",219,140,TPCR+" (evaluable)","68","","58.2 (overall HR+)","III","Netherlands","stage II-III","yes","",q,"206/219 evaluable (13 not evaluable).",206)
q="The pCR (ypT0/is ypN0) rates were 56.2% ..., 54.7% ..., and 63.6% ... [FDA PERJETA label, TRYPHAENA]"
src="23704196 (abstract, bpCR); FDA PERJETA label (tpCR %); CT.gov NCT00976989 (ITT N, bpCR %)"
a("TRYPHAENA",src,"Arm A","FEC+H+P x3 -> docetaxel+H+P x3","A_HP",73,41,TPCR+" (FDA label)","56.2",45,"~50","II","global","operable, locally advanced or inflammatory","yes","",q,"events derived from % x ITT N (0.562*73=41.0). CONFLICT: primary Ann Oncol 2013 reportedly gives tpCR 50.7% (37/73) - seen only as secondary citation in Neo-peaks paper; FDA set sums to 131/225 = JNCI companion overall pCR 131 (58.2%). bpCR derived 61.6%*73.",73)
a("TRYPHAENA",src,"Arm B","FEC x3 -> docetaxel+H+P x3","A_HP",75,41,TPCR+" (FDA label)","54.7",43,"~50","II","global","operable, locally advanced or inflammatory","yes","",q,"0.547*75=41.0. Alt publication value 45.3% (34/75). Same node as Arm A (concurrent vs sequential anthracycline) - pool A+B for NMA (82/148 FDA; 71/148 alt).",75)
a("TRYPHAENA",src,"Arm C","docetaxel + carboplatin + H + P x6","TCbHP",77,49,TPCR+" (FDA label)","63.6",51,"~50","II","global","operable, locally advanced or inflammatory","yes","",q,"0.636*77=48.97. Alt publication value 51.9% (40/77).",77)
q="The pCR rate in the T + P+pac arm was 90.5%, compared with 36.3% in the T + P arm as a whole."
src="28945833 (abstract); 35405088 (randomised N)"
a("WSG-ADAPT-HER2+/HR-",src,"T + P","trastuzumab + pertuzumab x12 wk","HP",92,33,TPCR+" (ypT0 ypN0 per 2023 companion)","36.3","","0","II","Germany","cT1-T4c cN0-3, HR-negative","yes","",q,"events derived from %: 33/92=35.9% and 34/92=37.0% do not give 36.3%; 33/91=36.3% suggests 91 evaluable. Uncertain (33 vs 34). Full text not accessible.",91)
a("WSG-ADAPT-HER2+/HR-",src,"T + P + pac","trastuzumab + pertuzumab + weekly paclitaxel x12 wk","THP",42,38,TPCR+"","90.5","","0","II","Germany","cT1-T4c cN0-3, HR-negative","yes","",q,"events derived from % (38/42=90.5%). 5:2 randomisation.",42)
q="The pCR rate (ypT0/is, ypN0) of 23.7% (95% CI, 15.7%-33.4%) in the ET plus trastuzumab and pertuzumab arm"
src="37166817 (abstract + PMC10176180 full text)"
a("WSG-TP-II",src,"ET + trastuzumab + pertuzumab","endocrine therapy + H + P x12 wk","HP",100,23,TPCR+" (local)","23.7",26,"100","II","Germany","HR+/HER2+ EBC (58% cT2-4)","yes","",q,"pCR data available for 97/100; events derived (23/97=23.7%). bpCR 26.8% of 97 -> 26.",97)
a("WSG-TP-II",src,"paclitaxel + trastuzumab + pertuzumab","weekly paclitaxel + H + P x12 wk","THP",107,57,TPCR+" (local)","56.4",63,"100","II","Germany","HR+/HER2+ EBC","yes","",q.replace("23.7% (95% CI, 15.7%-33.4%) in the ET","56.4% (95% CI, 46.2%-66.3%) in the paclitaxel"),"pCR data for 101/107; events derived (57/101=56.4%). bpCR 61.2% of 103 -> 63.",101)
q="pCR was achieved in 245 (64.1% [95% CI, 59.1 to 69.0]) patients in the THP group and 253 (65.9% [60.9-70.6]) in the TCbHP group"
src="41576297 (abstract + PMC13258097 full text)"
a("neoCARHP",src,"THP","taxane (docetaxel/paclitaxel/nab-paclitaxel) + H + P x6","THP",387,245,TPCR+" (mITT)","64.1","","62.8","III","China","stage II-III","yes","",q,"774 randomised, 387 per group (full text); mITT 382. ITT not reported.",382)
a("neoCARHP",src,"TCbHP","taxane + carboplatin + H + P x6","TCbHP",387,253,TPCR+" (mITT)","65.9","","62.5","III","China","stage II-III","yes","",q,"mITT 384 of 387.",384)
# ---------------- NOT ELIGIBLE ----------------
q="19 patients (65.5%) in the TP-A group and 16 patients (55.2%) in the TP group"
a("ABCSG-52/ATHENE","39820125 (abstract)","TP-A","H+P+atezolizumab x2 -> TP-A + epirubicin x4","NONE",29,19,"pCR (primary)","65.5","","","II","Austria","early HER2+","no","both arms contain atezolizumab (no node)",q,"29/arm from 58 randomised 1:1.",29)
a("ABCSG-52/ATHENE","39820125 (abstract)","TP","H+P x2 -> TP-A + epirubicin x4","NONE",29,16,"pCR (primary)","55.2","","","II","Austria","early HER2+","no","both arms contain atezolizumab (no node)",q,"",29)
q="tpCR rates were 55.6% for PH FDC SC vs. 56.4% for P + H IV."
for arm,p in [("PH FDC SC","55.6"),("P + H IV","56.4")]:
    a("FDChina","42098463 (abstract)",arm,"AC x4 -> docetaxel + P + H (SC or IV)","A_HP","","", "tpCR",p,"","","III","China","eBC","no","route (SC vs IV) trial; both arms same node",q,"N per arm not in abstract.","")
q="Patients received eight neoadjuvant chemotherapy + P IV + H IV cycles or PH FDC SC"
for arm,n in [("P + H IV",252),("PH FDC SC",248)]:
    a("FeDeriCa","33357420; 42537585 (abstracts)",arm,"investigator-chosen anthracycline/taxane chemo + P + H","A_HP",n,"","tpCR (secondary)","","","","III","global","stage II-IIIC","no","route (SC vs IV) trial",q,"pCR numbers not in abstracts.","")
q="pCR rate with iddEPC was 48.3%, with PM(Cb) 48.0%"
for arm in ["iddEPC (+HP in HER2+)","PM(Cb) (+HP in HER2+)"]:
    a("GeparOcto","30528802 (abstract)",arm,arm,"A_HP","","","ypT0/is ypN0 (all subtypes)","","","","III","Germany","high-risk EBC, 40% HER2+","no","both arms anthracycline+HP (same node); mixed HER2+/HER2- population",q,"HER2+ subgroup pCR per arm not in abstract.","")
q="Pathological complete response occurred more frequently in the nab-paclitaxel group (233 [38%...]) than in the solvent-based paclitaxel group (174 [29%"
for arm in ["nab-paclitaxel -> EC (+HP if HER2+)","sb-paclitaxel -> EC (+HP if HER2+)"]:
    a("GeparSepto","26869049; 27831502 (abstracts)",arm,arm,"A_HP","","","ypT0 ypN0","","","","III","Germany","all subtypes; HER2+ n=396","no","nab- vs sb-paclitaxel, same node (explicit exclusion)",q,"HER2+ per-arm only by HR subgroup (Pac 66.7%/49.7%, nab 74.6%/56.4%).","")
q="The pCR (ypT0 ypN0) rate was 41.0% ... with denosumab vs 42.8% ... without denosumab"
for arm in ["denosumab / nab-P schedules (+ABP980+P in HER2+)","no denosumab"]:
    a("GeparX","35588050 (abstract)",arm,"nab-paclitaxel -> EC; HER2+: trastuzumab biosimilar + pertuzumab","A_HP","","","ypT0 ypN0 (all subtypes)","","","","IIb","Germany","primary BC all subtypes","no","2x2 factorial denosumab/nab-schedule; all HER2+ arms same node",q,"","")
q="pCR was achieved in 186 patients (63.1%...) in the nab-PHPy group and 174 patients (59.2%...) in the TCHP group"
a("HELEN HER-013","10.1200/JCO.2026.44.16_suppl.509 (abstract)","nab-PHPy","nab-paclitaxel + trastuzumab + pyrotinib x6","NONE","","186",TPCR+" (mITT)","63.1","","","III","China","stage II-III","no","pyrotinib arm no node; only 1 arm maps",q,"610 randomised; mITT 295.",295)
a("HELEN HER-013","10.1200/JCO.2026.44.16_suppl.509 (abstract)","TCHP","docetaxel + carboplatin + H + P x6","TCbHP","","174",TPCR+" (mITT)","59.2","","","III","China","stage II-III","no","only 1 arm maps",q,"mITT 294.",294)
q="randomized 1:1 to neoadjuvant TCHP for 6 cycles + placebo (n = 30) or metformin (n = 31)"
a("HERMET","10.1200/JCO.2026.44.16_suppl.e12519 (abstract)","TCHP + placebo","TCHP x6 + placebo","TCbHP",30,"","pCR breast+axilla","","","","II","US (single centre)","operable HER2+","no","metformin arm no node; only 1 arm maps",q,"only overall pCR 30/61 reported.","")
a("HERMET","10.1200/JCO.2026.44.16_suppl.e12519 (abstract)","TCHP + metformin","TCHP x6 + metformin","NONE",31,"","pCR breast+axilla","","","","II","US (single centre)","operable HER2+","no","metformin (no node)",q,"","")
q="BICR-assessed tpCR rates [95% confidence interval (CI)] were 46.3% (41.6%-51%) and 45.8% (41.2%-50.5%)"
a("HLX11","42714872 (abstract)","HLX11","pertuzumab biosimilar + H + docetaxel x4","THP",454,210,"tpCR (BICR)","46.3","","0 (HR-negative only)","III","global/China","HR-neg early or LA","no","biosimilar trial",q,"derived from %.",454)
a("HLX11","42714872 (abstract)","EU-pertuzumab","pertuzumab + H + docetaxel x4","THP",454,208,"tpCR (BICR)","45.8","","0","III","global/China","HR-neg early or LA","no","biosimilar trial",q,"derived from %.",454)
q="The tpCR rate was 65.5% ... in the TPPy group, and 60.4% ... in the TP group"
a("HuangJ2026 (TPPy)","41556040 (abstract)","TPPy","nab-paclitaxel + H + P + pyrotinib 12 wk","NONE",55,36,"tpCR ypT0/isN0","65.5","","","II","China","stage II-III","no","pyrotinib arm no node; only 1 arm maps",q,"108 treated of 109 enrolled; derived from %.",55)
a("HuangJ2026 (TPPy)","41556040 (abstract)","TP","nab-paclitaxel + H + P 12 wk","THP",53,32,"tpCR ypT0/isN0","60.4","","","II","China","stage II-III","no","only 1 arm maps",q,"derived from %.",53)
q="predicted pCR rates are 63%, 72% and 33% for T-DM1/P (n = 52), THP (n = 45) and TH (n = 31) respectively"
for arm,reg,n,p in [("T-DM1/P","T-DM1 + pertuzumab -> AC",52,"63 (Bayesian predicted)"),("THP","paclitaxel + H + P -> AC",45,"72 (Bayesian predicted)"),("TH (control)","paclitaxel + H -> AC",31,"33 (Bayesian predicted)")]:
    a("I-SPY2","34741023 (PMC8571284 full text)",arm,reg,"NONE (all arms followed by AC)",n,"",TPCR+" (mITT)",p,"","","II (adaptive platform)","US","stage II/III >2.5 cm","no","all arms followed by AC (no node for TDM1P->AC / TH->AC); only Bayesian model-predicted pCR, no raw counts; THP arm partly non-randomised (converted to control)",q,"Possible sensitivity analysis only: THP->AC ~A_HP; raw counts not located.",n)
q="I-SPY2.2 ... enrolled patients with high-risk stage II/III ERBB2-negative EBC"
a("I-SPY2.2","42911610 (abstract)","RT-DXd / control","rilvegostomig + T-DXd vs control","NONE","","","pCR","","","","II","US","HER2-negative","no","HER2-negative trial",q,"","")
q="pCR rates in the placebo and atezolizumab groups in the ITT populations were 62.7% (n = 143/228) and 62.4% (n = 141/226)"
a("IMpassion050","35763704 (abstract)","placebo","ddAC -> paclitaxel + P + H + placebo","A_HP",228,143,TPCR+" (ITT)","62.7","","","III","global","T2-4 N1-3","no","atezolizumab arm no node; only 1 arm maps",q,"",228)
a("IMpassion050","35763704 (abstract)","atezolizumab","ddAC -> paclitaxel + P + H + atezolizumab","NONE",226,141,TPCR+" (ITT)","62.4","","","III","global","T2-4 N1-3","no","atezolizumab (no node)",q,"",226)
q="Pathological complete response was obtained by 20/31 pts (64.5%...) in arm A and 19/32 pts (59.4%...) in arm B"
a("Immun-HER","38016718 (abstract)","Arm A (IV trastuzumab)","FEC x3 -> docetaxel + P + H IV x4","A_HP",31,20,"pCR","64.5","","","II","Italy","T2-T4d","no","route (SC vs IV) trial; same node",q,"",31)
a("Immun-HER","38016718 (abstract)","Arm B (SC trastuzumab)","FEC x3 -> docetaxel + P + H SC x4","A_HP",32,19,"pCR","59.4","","","II","Italy","T2-T4d","no","route trial",q,"",32)
q="The tpCR rate was significantly higher in the investigational group than the control group (164 patients [62.4%] vs 132 patients [51.2%]"
a("LiJ2026 (anbenitamab)","42690668 (abstract)","investigational","anbenitamab + HB1801 (+/- carboplatin)","NONE",263,164,"tpCR (BIRC)","62.4","","","III","China","stage II-III","no","anbenitamab arm no node",q,"",263)
a("LiJ2026 (anbenitamab)","42690668 (abstract)","control","docetaxel + H + P +/- carboplatin","THP/TCbHP mixed",258,132,"tpCR (BIRC)","51.2","","","III","China","stage II-III","no","only 1 mapped arm (mixed THP/TCbHP)",q,"",258)
q="The PLD-based concurrent group achieved a higher pathological complete response (pCR) rate (67.5% vs. 48.7%"
a("METIS","42967914; XiaW2024 ASCO abstract","PLD-containing concurrent","PLD + C + HP x4 -> taxane + HP x4","A_HP",80,54,"tpCR (investigator, ITT)","67.5","","","II","China","stage II-III","no","concurrent vs sequential anthracycline - same node",q,"derived from %.",80)
a("METIS","42967914; XiaW2024 ASCO abstract","epirubicin-containing sequential","EC x4 -> taxane + HP x4","A_HP",76,37,"tpCR (investigator, ITT)","48.7","","","II","China","stage II-III","no","same node",q,"derived from %.",76)
q="pCR was achieved in 70.6% (48/68) of patients receiving ARX788 plus pyrotinib, compared to 51.5% (35/68) in the TCbHP group"
a("MUKDEN 06","40593759 (abstract)","ARX788 + pyrotinib","ARX788 + pyrotinib","NONE",68,48,TPCR+" (ITT)","70.6","","","IIb","China","early or LA","no","ARX788 arm no node",q,"",68)
a("MUKDEN 06","40593759 (abstract)","TCbHP","docetaxel + carboplatin + H + P","TCbHP",68,35,TPCR+" (ITT)","51.5","","","IIb","China","early or LA","no","only 1 arm maps",q,"",68)
q="tpCR rates were 46.7% (95% CI, 21.3-73.4) with DVPT and 18.8% (95% CI, 4.0-45.6) with DVP"
a("MaL2026 (disitamab vedotin)","43131958 (abstract)","DVPT","disitamab vedotin + P + toripalimab","NONE",15,7,"tpCR ypT0/isN0 (ITT)","46.7","7","","II","China","HER2+ EBC","no","neither arm maps",q,"derived from %; bpCR identical.",15)
a("MaL2026 (disitamab vedotin)","43131958 (abstract)","DVP","disitamab vedotin + P","NONE",16,3,"tpCR ypT0/isN0 (ITT)","18.8","3","","II","China","HER2+ EBC","no","neither arm maps",q,"derived from %.",16)
q="bpCR rate in the per-protocol population was 67.62% in the P013 and 71.57% in the reference drug groups"
a("P013","36071409 (abstract)","P013 / Perjeta","biosimilar vs reference pertuzumab + TCH","TCbHP","","","bpCR (PP)","","","","III","Iran","HER2+","no","biosimilar trial",q,"214 randomised.","")
q="pCR rates were 75.0% with BCD-178 and 72.2% with OP"
a("PREFER","10.1200/JCO.2026.44.16_suppl.613 (abstract)","BCD-178","biosimilar pertuzumab + TCH","TCbHP",201,151,TPCR+" (central)","75.0","","0","III","international (Russia-led)","stage II-III HR-neg","no","biosimilar trial",q,"derived from %.",201)
a("PREFER","10.1200/JCO.2026.44.16_suppl.613 (abstract)","originator pertuzumab","pertuzumab + TCH","TCbHP",197,142,TPCR+" (central)","72.2","","0","III","international","stage II-III HR-neg","no","biosimilar trial",q,"derived from %.",197)
q="The tpCR rates were comparable in the QL1209 (109/255, 42.75%...) and pertuzumab (117/259, 45.17%...) groups"
a("QL1209","38906970 (abstract)","QL1209","biosimilar pertuzumab + H + docetaxel x4","THP",257,109,"tpCR","42.75","","0","III","China","HR-neg early/LA","no","biosimilar trial",q,"",255)
a("QL1209","38906970 (abstract)","pertuzumab","pertuzumab + H + docetaxel x4","THP",259,117,"tpCR","45.17","","0","III","China","HR-neg early/LA","no","biosimilar trial",q,"",259)
a("SwainSM2022 (pooled)","36291835","pooled","patient-level pooled analysis of 5 trials","NONE","","","","","","","pooled","global","","no","pooled analysis, not a trial","Patients with pCR had decreased risk of an EFS event","","")
q="The proportion of patients with RCB 0 or I was higher in the experimental arm (100% vs. 62.5%"
a("TEAL","31477168 (abstract)","T-DM1 + lapatinib + nab-paclitaxel","T-DM1 + lapatinib + nab-paclitaxel","NONE","","","RCB 0-I primary","","","","II","US","early HER2+","no","experimental arm no node; pCR not in abstract",q,"30 evaluable.","")
a("TEAL","31477168 (abstract)","trastuzumab + pertuzumab + paclitaxel","H + P -> paclitaxel + H + P","THP","","","RCB 0-I primary","","","","II","US","early HER2+","no","only 1 arm maps",q,"","")
q="The pCR rate was 32.9% ... in the paclitaxel + HP group and 33.3% ... in the palbociclib + letrozole + HP group."
a("TOUCH","41109527 (abstract)","paclitaxel + HP","weekly paclitaxel + H + P 16 wk","THP",74,24,"ypT0N0 or ypTisN0","32.9","","100","II","global (IBCSG)","postmenopausal HR+/HER2+, cT>1 cm cN0-1","no","palbociclib arm no node; only 1 arm maps",q,"derived: 24/73=32.9% (treated population 73).",73)
a("TOUCH","41109527 (abstract)","palbociclib + letrozole + HP","palbociclib + letrozole + H + P","NONE",73,24,"ypT0N0 or ypTisN0","33.3","","100","II","global (IBCSG)","postmenopausal HR+/HER2+","no","palbociclib (no node)",q,"derived: 24/72.",72)
q="The IRC-assessed tpCR was 58.9% with TQB2440 and 58.1% with the reference pertuzumab."
a("TQB2440","41401771 (abstract)","TQB2440","biosimilar pertuzumab + H + docetaxel x4","THP",207,122,"tpCR (IRC)","58.9","","0","III","China","HR-neg early/LA","no","biosimilar trial",q,"derived from %.",207)
a("TQB2440","41401771 (abstract)","reference pertuzumab","pertuzumab + H + docetaxel x4","THP",205,119,"tpCR (IRC)","58.1","","0","III","China","HR-neg early/LA","no","biosimilar trial",q,"derived from %.",205)
a("WSG-ADAPT (imaging companions)","34166854; GraeserM2021 IJC","n/a","imaging substudies of ADAPT subtrials","NONE","","","","","","","II","Germany","","no","companion analyses (no separate trial)","","","")
q="pCR was observed in 41.0% of patients treated with T-DM1, 41.5% of patients treated with T-DM1 and ET, and 15.1% with trastuzumab and ET"
for arm,node,p in [("T-DM1","TDM1","41.0"),("T-DM1 + ET","TDM1","41.5"),("trastuzumab + ET","NONE","15.1")]:
    a("WSG-ADAPT-TP","28682681 (abstract)",arm,arm+" x12 wk","%s"%node,"","",TPCR,p,"","100","II","Germany","HR+/HER2+ stage I-III","no","after dropping H+ET (no node) both remaining arms are TDM1 (single node)",q,"per-arm N not in abstract (375 total, 1:1:1).","")
q="The experimental group had 65.9% of pCR, significantly higher than 42.9% in the control group"
a("YuX2024 (PTC-guided)","10.1200/JCO.2024.42.16_suppl.581","PTC-guided","regimen chosen by PTC assay (EC-THP/TCbHP/THPy)","NONE",44,29,"pCR","65.9","","","II","China","HER2+ EBC","no","strategy trial; arms not regimen-defined",q,"derived from %.",44)
a("YuX2024 (PTC-guided)","10.1200/JCO.2024.42.16_suppl.581","physician's choice","physician's choice","NONE",42,18,"pCR","42.9","","","II","China","HER2+ EBC","no","strategy trial",q,"derived from %.",42)
q="The pCR was recorded in 25 of 67 patients [37.3%...] in the EC-TH group and in 38 of 68 patients (55.9%...) in the TCH group"
a("neoCARH","33959195 (abstract)","EC-TH","EC -> docetaxel + trastuzumab (no pertuzumab)","NONE","","25",TPCR+" (evaluable)","37.3","","","II","China","stage II-IIIC","no","no pertuzumab: EC-TH and TCH map to no node (A_HP/TCbHP require pertuzumab); flag for adjudication (TCH could be lumped with TH)",q,"140 randomised, 135 evaluable.",67)
a("neoCARH","33959195 (abstract)","TCH","docetaxel + carboplatin + trastuzumab","NONE (TH?)","","38",TPCR+" (evaluable)","55.9","","","II","China","stage II-IIIC","no","see above",q,"",68)
with open('/home/user/meta-pipe/projects/tdxd-neoadjuvant-bc/05_extraction/extractor_1/arms.csv','w',newline='') as f:
    w=csv.DictWriter(f,C); w.writeheader(); w.writerows(R)
print(len(R),'rows')
for r in R:
    if r['nma_eligible']=='yes': print(r['trial'],r['node'],r['pcr_events'],'/',r['n_randomised'],'analysed',r['n_pcr_analysed'])
