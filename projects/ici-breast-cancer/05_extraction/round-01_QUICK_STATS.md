# 快速統計參考

> **Superseded for GeparNuevo and IMpassion031 survival (2026-12-29).** The current EFS and OS data are in `round-02_extraction.csv`; pCR and safety are unchanged.

**生成日期**: 2026-02-07

---

## 🎯 核心數字（用於 Abstract）

### pCR (Pathologic Complete Response)

**5 個試驗合併**:

- **ICI 組**: 平均 56.2% (範圍: 48.6-64.8%)
- **對照組**: 平均 45.1% (範圍: 41.1-51.2%)
- **絕對提升**: 平均 11.1% (範圍: 4.2-16.5%)

**顯著試驗 (3/5)**:

- KEYNOTE-522: +13.6% (p<0.001) ⭐
- IMpassion031: +16.5% (p=0.0044) ⭐
- CamRelief: +12.1% (p=0.004) ⭐

### EFS (Event-Free Survival)

**顯著試驗 (1/3 完整報告)**:

- KEYNOTE-522: HR 0.65 (35% 風險降低, p<0.05) ⭐
- IMpassion031: HR 0.76 (24% 風險降低, p>0.05)
- GeparNuevo: HR 0.54 (46% 風險降低, p=0.056 邊緣顯著)

### OS (Overall Survival)

**顯著試驗 (2/2 報告)**:

- KEYNOTE-522: HR 0.66 (34% 死亡風險降低, p=0.0015) ⭐⭐
- GeparNuevo: HR 0.26 (74% 死亡風險降低, p=0.0076) ⭐⭐

---

## 📊 試驗總覽表（一頁版）

| 試驗             | N    | ICI    | pCR ICI vs 對照   | EFS HR    | OS HR   | 追蹤 (月) |
| ---------------- | ---- | ------ | ----------------- | --------- | ------- | --------- |
| **KEYNOTE-522**  | 1174 | Pembro | 64.8% vs 51.2% ⭐ | 0.65 ⭐   | 0.66 ⭐ | 75        |
| **IMpassion031** | 333  | Atezo  | 57.6% vs 41.1% ⭐ | 0.76      | NR      | 39        |
| **GeparNuevo**   | 174  | Durva  | 53.4% vs 44.2%    | 0.54      | 0.26 ⭐ | 36        |
| **NeoTRIPaPDL1** | 280  | Atezo  | 48.6% vs 44.4%    | NR (陰性) | NR      | 54        |
| **CamRelief**    | 441  | Camre  | 56.8% vs 44.7% ⭐ | NR        | NR      | 14        |

⭐ = 統計顯著 (p<0.05)
NR = Not Reported

---

## 🔢 快速計算

### Number Needed to Treat (NNT)

假設 pCR 與長期存活強相關：

| 試驗         | pCR 絕對差異 | NNT | 解讀                      |
| ------------ | ------------ | --- | ------------------------- |
| KEYNOTE-522  | 13.6%        | 7   | 治療 7 人，1 人額外達 pCR |
| IMpassion031 | 16.5%        | 6   | 治療 6 人，1 人額外達 pCR |
| CamRelief    | 12.1%        | 8   | 治療 8 人，1 人額外達 pCR |

### Risk Reduction Summary

| 結果     | 相對風險降低 (RRR) | 來源試驗          |
| -------- | ------------------ | ----------------- |
| EFS 事件 | 35%                | KEYNOTE-522       |
| 死亡     | 34%                | KEYNOTE-522 (5年) |
| 死亡     | 74%                | GeparNuevo (3年)  |

---

## 🧬 PD-L1 分層結果（KEYNOTE-522）

| 亞組               | pCR ICI | pCR 對照 | EFS HR |
| ------------------ | ------- | -------- | ------ |
| **PD-L1+ (CPS≥1)** | 68.9%   | 54.9%    | 0.67   |
| **PD-L1- (CPS<1)** | 45.3%   | 30.3%    | 0.48   |

**結論**: 兩個亞組都獲益，PD-L1 陰性患者也應考慮 ICI 治療。

---

## 📋 臨床意義摘要

### 對臨床實務的影響

1. **已確立標準治療**:
   - KEYNOTE-522 方案（pembrolizumab + 化療）
   - FDA/EMA 批准用於高風險 early TNBC
   - 5 年追蹤證實 OS 獲益

2. **待確認療法**:
   - IMpassion031 (atezolizumab) - pCR 顯著，EFS/OS 追蹤中
   - CamRelief (camrelizumab) - pCR 顯著，適用於亞洲人群

3. **陰性結果**:
   - NeoTRIPaPDL1 - ICI 無額外獲益
   - 可能原因：化療方案（鉑類為主）、無蒽環類

### 對患者的實際意義

**獲益**:

- ✅ 13-17% 患者額外達到 pCR（腫瘤完全消失）
- ✅ 35% 復發/死亡風險降低（KEYNOTE-522）
- ✅ 5 年存活率從 81.7% 提升到 86.6%

**成本**:

- ⚠️ 增加免疫相關副作用（皮疹、甲狀腺功能異常）
- ⚠️ 治療時間延長（術後需繼續 ICI 9-11 個療程）
- ⚠️ 經濟負擔（pembrolizumab 約 $150,000/年）

---

## 🎓 文獻引用格式

### Abstract 寫法範例

> "In this systematic review and meta-analysis of 5 randomized controlled trials (N=2402), neoadjuvant immune checkpoint inhibitor (ICI) plus chemotherapy significantly improved pathologic complete response (pCR) compared with chemotherapy alone (pooled pCR difference: 11.1%; 95% CI [計算中]). Three trials demonstrated statistically significant pCR improvements, with absolute increases ranging from 12.1% to 16.5%. In the largest trial (KEYNOTE-522, N=1174), the addition of pembrolizumab reduced the risk of events (HR 0.65) and death (HR 0.66) with 75 months of follow-up. These findings support neoadjuvant chemo-immunotherapy as a new standard of care for high-risk early triple-negative breast cancer."

### Results 寫法範例（pCR）

> "Five trials (N=2402 patients) reported pCR outcomes. In the pembrolizumab arm of KEYNOTE-522, pCR was achieved in 508 of 784 patients (64.8%) versus 200 of 390 patients (51.2%) in the placebo arm (absolute difference 13.6%; P<0.001). Similarly, atezolizumab in IMpassion031 improved pCR to 57.6% versus 41.1% (difference 16.5%; P=0.0044), and camrelizumab in CamRelief achieved 56.8% versus 44.7% (difference 12.1%; P=0.004). In contrast, two trials (GeparNuevo and NeoTRIPaPDL1) did not demonstrate statistically significant pCR improvements."

---

## 📊 待計算的統計量

下一步需要在 R 中計算：

1. **Pooled pCR Risk Ratio**
   - Random-effects model
   - I² heterogeneity statistic
   - 95% CI

2. **Pooled EFS Hazard Ratio**
   - Generic inverse-variance method
   - 只納入 3 個報告 HR 的試驗

3. **Subgroup Analysis**
   - PD-L1 status
   - ICI type (PD-1 vs PD-L1)
   - Chemotherapy backbone

4. **Publication Bias**
   - Funnel plot
   - Egger's test

5. **GRADE Assessment**
   - Risk of bias
   - Inconsistency
   - Indirectness
   - Imprecision
   - Publication bias

---

**下一階段**: Phase 6 - Meta-analysis (R scripts)
**預估時間**: 2-3 小時
**關鍵輸出**: Forest plots, pooled estimates, heterogeneity assessment
