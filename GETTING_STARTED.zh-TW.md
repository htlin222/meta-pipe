# meta-pipe 快速上手

[English](GETTING_STARTED.md)

建立第一個系統性文獻回顧專案，查核是否已有團隊研究相同問題，再依流程完成分析與稿件準備。你可以用程式代理協助執行，也能在終端機逐步操作。

![研究流程從選題與計畫書開始，依序完成檢索、篩選、資料萃取、分析、稿件與投稿檢核](docs/assets/getting-started/pipeline-zh.png)

| 從這裡開始 | 你要做的事 |
| --- | --- |
| [設定環境](#1-設定環境) | 安裝依賴並設定檢索憑證 |
| [建立專案](#2-建立專案並寫下研究問題) | 建立工作區並記錄回顧問題 |
| [執行流程](#3-查核選題並執行流程) | 請代理執行，或自行進行選題查核 |
| [試跑範例](#4-試跑範例) | 預覽篩選指南與網絡統合分析圖表 |

## 1. 設定環境

在本機 clone 的 repo 根目錄執行安裝與驗證。

```bash
bash setup.sh
bash verify_environment.sh
```

Python 工具使用 `uv`，統計分析使用 R，稿件由 Quarto 渲染。若要跑貝氏網絡統合分析，請安裝 JAGS。系統先決條件與疑難排解見[環境設定指南](ENVIRONMENT_QUICK_START.md)。

### 設定 API 金鑰

若可在本機編輯工作區，請以範本建立 `.env`，並保留既有檔案。

```bash
if [ ! -f .env ]; then cp .env.example .env; fi
```

填入 `PUBMED_API_KEY`。金鑰範本僅要求這一項。Stage 02 的文獻檢索至少使用 PubMed 與 Scopus。若要自動取得 Scopus 結果，請另外設定存取權限。本機管理的憑證可用 1Password 的 `op://` 參照。[API 設定指南](ma-search-bibliography/references/api-setup.md)

若無法在雲端工作區編輯 `.env`，可在自己的裝置填寫[空白金鑰範本](tooling/setup/metapipe_api_keys.csv)，建議壓縮成 `metapipe_api_keys.zip` 後上傳。附上以下指令印出的訊息。上傳檔由匯入工具處理，僅回報金鑰名稱與狀態。

```bash
uv run tooling/python/import_keys_csv.py prompt
```

![雲端金鑰流程：填寫範本、以指定檔名上傳 ZIP，匯入工具寫入 .env 並僅回報金鑰名稱與狀態](docs/assets/getting-started/cloud-zh.png)

## 2. 建立專案並寫下研究問題

```bash
uv run tooling/python/init_project.py --name my-meta-analysis
```

編輯 `projects/my-meta-analysis/TOPIC.txt`。若已確定，請寫下族群、介入或暴露、比較組、結局及納入的研究設計。還在選題時，可對程式代理說 **「幫我發想一個題目」**。

## 3. 查核選題並執行流程

**使用代理。** 在程式代理中開啟 repo，輸入 **`Start project my-meta-analysis`**。代理會依 [AGENTS.md](AGENTS.md) 先查核既有回顧與評估可行性，再草擬計畫書。

**使用終端機。** 複製候選題目範本，依 `TOPIC.txt` 的研究問題調整。工具會檢索 PROSPERO、INPLASY、OSF Registries 與 PubMed 的近期回顧，並將跨平台重複註冊歸為同一筆。

```bash
cp ma-topic-intake/references/competitor-scan-candidates.example.yaml \
  projects/my-meta-analysis/01_protocol/candidates.yaml
# 先編輯 candidates.yaml，再執行選題查核。
uv run --project tooling/python ma-topic-intake/scripts/topic_competitor_scan.py \
  --candidates projects/my-meta-analysis/01_protocol/candidates.yaml \
  --project my-meta-analysis
```

![選題查核先確認 PROSPERO、INPLASY、OSF 和 PubMed 的檢索完整，再審查標記文獻與確認新穎性、可行性。檢索失敗或不完整時回報 UNKNOWN](docs/assets/getting-started/topic-zh.png)

開啟專案內的 `01_protocol/competitor-scan/report.md` 並審閱標記文獻。`GO` 表示通過自動查核。`PENDING_REVIEW` 表示仍有紀錄或可行性問題待釐清。若收到 `UNKNOWN`，請排除檢索失敗、不完整或未驗證的原因後再跑。完成可行性評估後再草擬計畫書。[選題流程與判定規則](ma-topic-intake/SKILL.md)

### 找到下一個階段

各階段指南列有指令及驗證方式。下表產物路徑以專案資料夾為起點。

| 階段 | 指南 | 可核對的產物 |
| --- | --- | --- |
| 00 | [選題](ma-topic-intake/SKILL.md) | `TOPIC.txt`、`01_protocol/competitor-scan/report.md` |
| 01–02 | [計畫書與檢索](ma-search-bibliography/SKILL.md) | `01_protocol/pico.yaml`、`02_search/round-01/dedupe.bib` |
| 03 | [雙人篩選](ma-screening-quality/SKILL.md) | `03_screening/round-01/decisions.csv`、一致性報告 |
| 04 | [全文取得與資格審查](ma-fulltext-management/SKILL.md) | `04_fulltext/manifest.csv`、`04_fulltext/fulltext_decisions.csv` |
| 05 | [資料萃取與偏差風險](ma-data-extraction/SKILL.md) | `05_extraction/extraction.csv`、資料來源紀錄與偏差風險評估 |
| 06 | 分析：[成對統合](ma-meta-analysis/SKILL.md)、[網絡統合](ma-network-meta-analysis/SKILL.md)或[診斷準確度](ma-diagnostic-accuracy/SKILL.md) | `06_analysis/` 下的腳本、表格與圖檔 |
| 07–08 | [稿件](ma-manuscript-quarto/SKILL.md)與[證據確定性](ma-peer-review/SKILL.md) | `07_manuscript/index.pdf`、`08_reviews/grade_summary.csv` |
| 09–10 | [發表前品管](ma-publication-quality/SKILL.md)與[投稿準備](ma-submission-prep/SKILL.md) | `09_qa/final_qa_report.md`、期刊投稿材料 |

篩選階段需處理審查者的分歧。若考慮網絡統合分析，請確認研究網絡足以支撐分析，並在分析前記錄判斷。續作時可請代理執行 **`Continue project my-meta-analysis`**，也可在終端機檢查進度。[完整工作流程](ma-end-to-end/SKILL.md)

```bash
uv run --project tooling/python tooling/python/project_status.py \
  --project my-meta-analysis --verbose
```

保留每個 `round-XX` 資料夾。若 PRISMA 計數顯示 `NA`，請核對該輪的 `db_counts.csv` 和 `decisions.csv` 是否齊備。新增 Python 依賴時，請在 `tooling/python/` 內用 `uv add`。

### 驗證投稿資料

完成期刊指定格式的輸出、記錄審閱結果並建立檔案雜湊清單後，執行
`make check-stage STAGE=10 PROJECT=my-meta-analysis`。未通過的項目會列在
`09_qa/final_qa_report.md`。[投稿驗證流程](ma-end-to-end/SKILL.md#submission-gate)

## 4. 試跑範例

[ICI-TNBC 範例](projects/ici-breast-cancer/)有篩選紀錄、分析及稿件。可用範例的計畫書與去重後書目產生篩選指南。

```bash
uv run --project tooling/python tooling/python/generate_quickstart_guide.py \
  --project ici-breast-cancer --stage screening --out /tmp/screening-guide.md
```

### 網絡統合分析圖表（Stage 06b）

使用隨附的範例資料跑 nmakit，預覽期刊風格的圖表。若要改用 BMJ 樣式，請設定 `--style bmj`。

```bash
Rscript ma-network-meta-analysis/assets/nmakit/run_nma.R \
  --example continuous --style lancet --outdir /tmp/nma_demo
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/nma-showcase-dark.png">
  <img src="docs/assets/readme/nma-showcase-light.png" alt="nmakit 以 netmeta 的多巴胺促效劑資料繪製網絡圖、聯賽表、森林圖及排名點圖">
</picture>

執行自己的 Stage 06b 分析時，請按計畫書設定效應量、參考治療及圖表樣式。`nma_14_publication_figures.R` 範本會將圖表和報告寫入 `06_analysis/nmakit/`。產圖後，在 repo 根目錄執行輸出驗證。[網絡統合分析指南](ma-network-meta-analysis/SKILL.md) · [nmakit 輸入與選項](ma-network-meta-analysis/assets/nmakit/README.md)

```bash
uv run --project tooling/python ma-network-meta-analysis/scripts/validate_nma_outputs.py \
  --root projects/my-meta-analysis
```
