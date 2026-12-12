# JCMIT 2026 · 論文編號 #54

**meta-pipe：以大型語言模型代理串接系統性回顧與統合分析全流程**
口頭發表＋海報，2026/12/19（六），三軍總醫院內湖院區 B1。

| 檔案 | 用途 |
| ---- | ---- |
| [`JCMIT2026_54_slides.pptx`](JCMIT2026_54_slides.pptx) | 口頭發表投影片（16:9，9 張，講稿在備忘稿） |
| [`JCMIT2026_54_slides.pdf`](JCMIT2026_54_slides.pdf) | 同上 PDF 版（備援） |
| [`JCMIT2026_54_poster_A0.pdf`](JCMIT2026_54_poster_A0.pdf) | 海報，A0 直式 84.1 × 118.9 cm，雙欄 → 彩色大圖輸出 |
| [`JCMIT2026_54_poster_preview.png`](JCMIT2026_54_poster_preview.png) | 海報預覽圖 |
| [`src/`](src/) | 原始檔：`build_slides.py`、`poster.html`、`build_poster.js`、`assets/` |

## 大會要求對照

- [ ] **12/17（四）17:00 前**寄出簡報至 `jcmit.tw.conf@gmail.com`，主旨：`JCMIT2026論文發表簡報_#54`
- [x] 簡報為 PowerPoint／PDF；場地電腦為 Windows（字型用微軟正黑體）
- [ ] 簡報另存隨身碟帶到現場
- [x] 報告 8 分鐘＋提問 2 分鐘（講稿分配約 8 分鐘；剩 2 分鐘響鈴一次）
- [x] 海報含「2026 國際醫學資訊聯合研討會」字樣、雙欄、A0 直式
- [ ] 海報自行彩色大圖輸出，當天 10:30 前張貼於 #54 海報架（第三或第五演講廳外走道），16:00 後撤除
- [ ] 報到：大會報到處簽到 → 論文發表報到處二次簽到 → 發表後領發表證書；現場領報名費發票

## 重建

```bash
cd JCMIT2026/src
uv run --no-project --with python-pptx python build_slides.py
soffice --headless --convert-to pdf --outdir .. ../JCMIT2026_54_slides.pptx
node build_poster.js   # 需 Playwright + Chromium、Noto Sans CJK TC
```
