# Agentic workflow 驗證研究：30 篇 Cochrane × 三組（投稿 The Lancet Digital Health）

## 目標期刊與理由

**首選：The Lancet Digital Health（Article）**。這類研究在高分期刊裡最有機會：

- 它刊「評估健康領域 AI 工具」的原著，這篇剛好是 AI agent 對照人類金標準（Cochrane）的前瞻性評估。
- 主要競爭者都還停在預印本：otto‑SR（medRxiv，12 篇 Cochrane）、MetaRigor、PARIS（arXiv），以及我們自己的 meta‑pipe 架構論文（arXiv 2606.28363）。TrialMind 已發表在 npj Digital Medicine，但只做到檢索、篩選和擷取。
- 投稿前請到 thelancet.com 核對最新的 Information for Authors（字數、摘要長度、參考文獻上限）。目前正文約 2,600 字（含達標和未達標兩個版本的段落），摘要約 290 字。

**備案**：NEJM AI，再來是 Research Synthesis Methods（方法學核心期刊，最穩）。

**賣點是 agentic workflow 本身**：agent 動手做，程式碼決定能不能過關。同一個模型跑三組，拆開三個貢獻：

| 組別 | 內容 | 和 meta‑pipe 比較，回答什麼 |
|---|---|---|
| **meta‑pipe** | 完整工作流，gate 強制執行，5 個人類決策點 | — |
| **unenforced** | 同一工作流、同樣的 skills、hooks 和人類決策點；gate 照跑、照記錄，但一律通過、不顯示任何訊息 | 「強制執行」的貢獻 |
| **bare agent** | 同模型、同資料，只給一段指令，不給任何 meta‑pipe 檔案 | 「工作流」整體的貢獻 |

每次 gate 呼叫都會記錄下來，因此能算出：gate 抓到幾個錯、agent 自己修好幾個；不強制時，有幾個真錯誤一路沒被發現、留到最後。

「證明這才是標準做法」審稿人不會接受；可以主張的是「自主 agent 必須用可執行的檢查來治理」，而且有數據支持。

## 和競爭者的差異（寫在 Research in context）

| | otto‑SR | TrialMind | **本研究** |
|---|---|---|---|
| 篇數 | 12 篇 Cochrane | 100 篇（不含合併效應） | **30 篇 Cochrane** |
| 參考答案在模型訓練截止日之後 | 否 | 否 | **是（2026/7–12 出版）** |
| 同模型拆解「工作流」與「強制執行」 | 無 | 無 | **有（三組配對）** |
| Agent 行為記錄（抓錯、自修、漏網） | 無 | 無 | **有（gate 事件記錄）** |
| 事先註冊、門檻預先設定 | 否 | 否 | **是（OSF）** |
| 終點 | 篩選、擷取、合併效應 | 檢索、篩選、擷取 | 研究召回、合併效應、結論、GRADE、錯誤歸因 |

## 檔案

| 檔案 | 內容 | 狀態 |
|---|---|---|
| `protocol/protocol.md` | 研究計畫書（OSF 註冊用） | ✅ 完成 |
| `data/frame.csv` | PubMed 抽樣母體，100 篇中 73 篇通過自動篩選 | ✅ 已建立（SHA-256 寫在 protocol） |
| `data/question_pack_template.yaml` | 每篇的問題包範本（只能用 Cochrane protocol 填） | ✅ |
| `data/SCHEMA.md` | 計分輸入檔的欄位定義 | ✅ |
| `scripts/build_frame.py` | 建抽樣母體 | ✅ 已執行 |
| `scripts/sample_reviews.py` | 抽 30 篇和 30 篇備選（seed 20261218） | ✅ **註冊後才執行** |
| `scripts/prepare_arm.py` | 為每次執行建立該組的資料夾；包裝所有 gate 並記錄每次呼叫 | ✅ 已實測兩組的 gate 行為 |
| `scripts/agent_events.py` | gate 記錄 → 抓錯、自修、漏網指標，以及給評估者標註真假的清單 | ✅ 用模擬記錄測過 |
| `scripts/score.py` | 所有結果數字的唯一來源（三組比較） | ✅ 只用合成資料測過 |
| `scripts/fill_results.py` | 把數字填進稿件；結論段依預設門檻自動選版本；`--strict` 有缺數字就擋下 | ✅ |
| `manuscript/index.qmd` | 全文：Summary、Research in context、IMRaD、聲明 | ✅ 初稿（數字待實驗） |
| `manuscript/references.bib` | 22 筆參考文獻，PubMed 已核對 | ✅（meta‑pipe arXiv 的作者名單要再核對） |

`scripts/test_fixture/` 是合成資料，只用來測試程式。**不是結果，不可放進稿件。**

## 執行順序（只有你能做的部分標 👤）

1. 👤 **找兩位共同作者**：參考標準評估者 A，以及驗證者 B。研究要盲性，操作執行的人不能看答案，所以你不能兼任 A。統計者可由其中一人兼任。
2. 👤 **凍結版本**：決定要用的模型（訓練截止日必須早於 2026/7/1，否則抽樣窗口要往後移），並把 meta‑pipe commit hash 填進 protocol。
3. 👤 **在 OSF Registries 註冊** `protocol/protocol.md`，把註冊 ID 填回 protocol 和稿件。
4. 抽樣：
   `uv run papers/validation-ldh/scripts/sample_reviews.py --frame papers/validation-ldh/data/frame.csv --seed 20261218 --out papers/validation-ldh/data/draw.csv`，然後 commit，之後不再修改。
5. 👤 A 確認資格，填 `draw.csv` 的 `eligibility_confirmed` 和替補理由，直到湊滿 30 篇；再依 Cochrane protocol 填 30 份問題包。
6. 👤 CENTRAL 依各篇的截止日手動匯出（repo 已支援匯入，#131）；每篇建一個共用全文資料夾。
7. 跑 90 次：30 篇 × 3 組，三組的順序依 seed 隨機決定。每次先用 `prepare_arm.py` 建立資料夾，用全新 container、關閉 web 工具。Bare agent 的指令在 protocol 附錄 A，一字不改。資料庫只用 PubMed + Scopus + CENTRAL，不用 Embase。
   估計：每次約 1 小時、USD 6–10，合計約 USD 600–900。
8. 👤 A 和 B 從各篇 Analysis 1.1 建立答案鍵（`reference.csv`），在看不到組別的情況下比對研究（`per_study.csv`）。
   跑 `agent_events.py` 產生 `gate_episodes.csv`，由 A 在看不到組別的情況下標註每個失敗是真錯誤還是誤報。
9. 計分並填稿：
   ```bash
   uv run papers/validation-ldh/scripts/score.py --data papers/validation-ldh/data --out papers/validation-ldh/results
   uv run papers/validation-ldh/scripts/fill_results.py --summary papers/validation-ldh/results/summary.json \
       --src papers/validation-ldh/manuscript/index.qmd --out papers/validation-ldh/manuscript/build/index.qmd --strict
   quarto render papers/validation-ldh/manuscript/build/index.qmd --to docx
   ```
10. 補上稿件中 `[ ]` 標示的段落：錯誤歸因的敘述、表 1–3、圖 1–3、TRIPOD‑LLM checklist。

## 現在還沒有的東西

- **沒有任何實驗結果。** 稿件裡的數字都是 `{{token}}`，跑完才會出現。結論段寫了「達標」和「未達標」兩個版本，由預設門檻自動選擇，不能事後挑。
- 圖表和 TRIPOD‑LLM checklist 要等資料出來才做。
- 批次執行器（開 container、關閉 web、記錄 token 用量和時間）還要寫；`prepare_arm.py` 已經處理好每組的資料夾和 gate 記錄。
