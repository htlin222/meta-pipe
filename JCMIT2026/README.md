# JCMIT 2026 · 論文編號 #54

**以AI代理人重現已發表的統合分析：meta-pipe的評估**
*Reproducing Published Meta-Analyses with an AI Agent Pipeline: Recall and Effect-Size Evaluation of meta-pipe*

作者：林協霆（單一作者，和信治癌中心醫院 腫瘤內科部）。題目與作者依 EasyChair 投稿版／11/29 定稿論文；內容以工作流的使用方式、設計與檢查機制為主，並收錄論文的重現評估結果。

口頭發表：**場次一「AI Agent 臨床應用」，09:50–10:50，第三演講廳**（議程只列場次，未列每篇順序）。海報同日張貼，2026/12/19（六），三軍總醫院內湖院區。

| 檔案 | 用途 |
| ---- | ---- |
| [`JCMIT2026_54_slides.pptx`](JCMIT2026_54_slides.pptx) | 口頭發表投影片（英文，16:9，12 張；每張為整頁圖片，英文講稿在備忘稿） |
| [`JCMIT2026_54_slides.pdf`](JCMIT2026_54_slides.pdf) | 同上 PDF 版（備援） |
| [`JCMIT2026_54_poster_A0.pdf`](JCMIT2026_54_poster_A0.pdf) | 海報，A0 直式 84.1 × 118.9 cm，雙欄 → 彩色大圖輸出 |
| [`JCMIT2026_54_poster_preview.png`](JCMIT2026_54_poster_preview.png) | 海報預覽圖 |
| [`src/`](src/) | 原始檔：`slides.html`、`poster.html`、共用流程圖 `flow.js`、`render.js`、`build_pptx.py`、`assets/` |

## 大會要求對照

- [ ] **12/17（四）17:00 前**寄出簡報至 `jcmit.tw.conf@gmail.com`，主旨：`JCMIT2026論文發表簡報_#54`
- [x] 簡報為 PowerPoint／PDF（PPTX 內嵌整頁圖片，換電腦不會跑版）
- [ ] 簡報另存隨身碟帶到現場
- [x] 報告 8 分鐘＋提問 2 分鐘（講稿約 7 分 50 秒；剩 2 分鐘響鈴一次）
- [x] 海報含「2026 國際醫學資訊聯合研討會」字樣（標頭與頁尾）、雙欄、A0 直式；其餘全英文
- [ ] 海報自行彩色大圖輸出，當天 10:30 前張貼於 #54 海報架（第三或第五演講廳外走道），16:00 後撤除
- [ ] 報到：大會報到處簽到 → 論文發表報到處二次簽到 → 發表後領發表證書；現場領報名費發票

## 重建

改文字請編輯 `src/slides.html` 或 `src/poster.html`，流程圖在 `src/flow.js`、結果圖在 `src/charts.js`（兩者共用）。

```bash
cd JCMIT2026/src
node render.js                                                   # 需 Playwright + Chromium、Inter 字型
uv run --no-project --with python-pptx --with pillow python build_pptx.py
```

`render.js` 會印出每張投影片與海報兩欄是否超出版面（0 = 剛好放得下）。

## 審查後補充：加 Scopus（回應審委 B）

`scopus_check/scopus_missed_trials.py` 在 Scopus 查 PubMed-only 執行漏掉的 4 個僅有研討會摘要的試驗（KEYNOTE-756、CheckMate 7FL、APTneo、Hecht 2009）。結果見 `scopus_check/scopus_missed_trials_2026-12-12.txt`：截止日前 Scopus 沒有這 4 個試驗本身的紀錄（ESMO／ASCO 增刊摘要未收錄），加 Scopus 不改變召回率 31/36。這是事後補充，未重跑全流程；投影片第 9 張與海報 §10 已標示。
