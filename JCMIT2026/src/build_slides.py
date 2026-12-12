"""Build the JCMIT 2026 #54 oral-presentation deck (16:9 PPTX, 8-minute talk).

Run from this folder:  uv run --no-project --with python-pptx python build_slides.py
Then PDF:              soffice --headless --convert-to pdf --outdir .. ../JCMIT2026_54_slides.pptx
"""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

HERE = Path(__file__).parent
A = HERE / "assets"
OUT = HERE.parent / "JCMIT2026_54_slides.pptx"

FONT = "Microsoft JhengHei"  # present on the venue's Windows PC
INK = RGBColor(0x11, 0x11, 0x11)
GREY = RGBColor(0x66, 0x66, 0x66)
LIGHT = RGBColor(0xF2, 0xF4, 0xF8)
BLUE = RGBColor(0x1F, 0x4F, 0xD8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

prs = Presentation()
prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
W, H = prs.slide_width, prs.slide_height
CM = 360000


def cm(x):
    return Emu(int(x * CM))


def _font(run, size, bold=False, color=INK):
    f = run.font
    f.size, f.bold, f.color.rgb, f.name = Pt(size), bold, color, FONT
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", FONT)


def text(slide, x, y, w, h, lines, size=20, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=1.15, after=6):
    """lines: list of str or (str, dict) ; '**' prefix = bold."""
    tb = slide.shapes.add_textbox(cm(x), cm(y), cm(w), cm(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    for i, ln in enumerate(lines):
        opts = {}
        if isinstance(ln, tuple):
            ln, opts = ln
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = opts.get("align", align)
        p.line_spacing = spacing
        p.space_after = Pt(opts.get("after", after))
        # inline bold segments with **...**
        parts = ln.split("**")
        for j, seg in enumerate(parts):
            if not seg:
                continue
            r = p.add_run()
            r.text = seg
            _font(r, opts.get("size", size), bold=bold or opts.get("bold", False) or j % 2 == 1,
                  color=opts.get("color", color))
    return tb


def box(slide, x, y, w, h, fill=LIGHT, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, cm(x), cm(y), cm(w), cm(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1.25)
    s.shadow.inherit = False
    return s


def new(title, kicker=None, notes=""):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    box(s, 0, 0, 0.35, 19.05, fill=BLUE)
    if kicker:
        text(s, 1.6, 0.9, 28, 0.8, [kicker], size=13, color=BLUE, bold=True)
    text(s, 1.6, 1.55, 30, 1.8, [title], size=30, bold=True)
    text(s, 1.6, 18.05, 25, 0.6, ["JCMIT 2026 · #54 · meta-pipe"], size=10, color=GREY)
    s.notes_slide.notes_text_frame.text = notes
    return s


def pagenum(slide, n):
    text(slide, 30.5, 18.05, 2.0, 0.6, [str(n)], size=10, color=GREY, align=PP_ALIGN.RIGHT)


# ---------------------------------------------------------------- 1 Title
s = prs.slides.add_slide(prs.slide_layouts[6])
box(s, 0, 0, 0.35, 19.05, fill=BLUE)
text(s, 1.6, 1.4, 22, 0.8, ["2026 國際醫學資訊聯合研討會（JCMIT 2026）· 論文編號 #54"], size=14, color=BLUE, bold=True)
text(s, 1.6, 3.2, 21, 5.5, [
    "meta-pipe：以大型語言模型代理串接系統性回顧與統合分析全流程",
], size=34, bold=True, spacing=1.1)
text(s, 1.6, 9.0, 21, 2.2, [
    "meta-pipe: an LLM-agent pipeline for end-to-end systematic review and meta-analysis",
], size=17, color=GREY)
text(s, 1.6, 12.6, 21, 3.0, [
    "**林協霆** Hsieh-Ting Lin¹ · Jiunn-Tyng Yeh",
    ("¹ 和信治癌中心醫院 血液與腫瘤內科部", {"size": 14, "color": GREY}),
], size=18)
text(s, 1.6, 16.4, 21, 0.8, ["2026/12/19 · 三軍總醫院內湖院區"], size=13, color=GREY)
s.shapes.add_picture(str(A / "logo.png"), cm(23.2), cm(3.0), height=cm(10.5))
text(s, 23.2, 14.2, 10.5, 1.5, ["github.com/htlin222/meta-pipe"], size=13, color=BLUE, bold=True,
     align=PP_ALIGN.CENTER)
s.notes_slide.notes_text_frame.text = (
    "（約 20 秒）各位好，我是和信醫院血液腫瘤科林協霆。今天報告 meta-pipe：一個用大型語言模型代理，"
    "把系統性回顧與統合分析從題目發想一路做到可投稿稿件的開源流程。")

# ---------------------------------------------------------------- 2 Problem
s = new("一篇統合分析：100+ 人時、12–18 個月", "問題 · Problem", notes=(
    "（約 50 秒）系統性回顧和統合分析是臨床證據的最高層級，但一篇要上百小時、一年以上。"
    "現有自動化工具大多只處理篩選或萃取其中一兩段，統計分析和稿件撰寫仍然全靠人工。"
    "我們想問：能不能讓 LLM 代理把整條流程串起來，同時保留人的判斷？"))
cols = [
    ("100+", "人時／篇", "人工完成一篇 SR/MA 的估計工時"),
    ("12–18", "個月", "從立題到投稿的常見週期"),
    ("1–3", "個階段", "既有工具（ASReview、Rayyan、TrialMind…）只涵蓋 10+ 階段中的少數"),
]
for i, (big, unit, desc) in enumerate(cols):
    x = 1.6 + i * 10.4
    box(s, x, 4.6, 9.6, 8.6)
    text(s, x + 0.8, 5.4, 8.2, 3, [big], size=60, bold=True, color=BLUE)
    text(s, x + 0.8, 8.4, 8.2, 1, [unit], size=20, bold=True)
    text(s, x + 0.8, 9.9, 8.2, 3, [desc], size=16, color=GREY)
text(s, 1.6, 14.4, 30, 2.5, [
    "**研究問題：** LLM 代理能否把「題目 → 檢索 → 篩選 → 萃取 → 統計 → 稿件 → 品管」整條串起來，",
    "　　　　　　而每一個關鍵決策仍由人來做？",
], size=19)
pagenum(s, 2)

# ---------------------------------------------------------------- 3 Pipeline
s = new("11 個階段，每段都輸出可稽核的檔案", "設計 · Pipeline", notes=(
    "（約 70 秒）meta-pipe 分成 00 到 10 共 11 個階段，每一段是一個獨立模組，有自己的指令、腳本和驗收門檻。"
    "每一段都把結果寫成 CSV、BibTeX、R、Quarto 這些普通檔案，不會藏在對話裡，所以可以稽核、可以重跑。"
    "藍框是五個強制的人為決策點：PICO、篩選分歧、成對或網絡統合分析的選擇、GRADE、以及臨床詮釋。"))
stages = [
    ("00", "立題", "可行性評估"), ("01", "計畫書", "PICO · PROSPERO"), ("02", "檢索", "PubMed · Scopus"),
    ("03", "篩選", "雙審 · κ ≥ 0.60"), ("04", "全文", "Unpaywall"), ("05", "萃取", "RoB 2"),
    ("06", "統計", "pairwise · NMA"), ("07", "稿件", "Quarto · PRISMA"), ("08", "證據確定性", "GRADE · CINeMA"),
    ("09", "品管", "過度宣稱稽核"), ("10", "投稿", "期刊檢核"),
]
human = {"01", "03", "06", "07", "08"}
bw, bh, gap = 4.6, 3.4, 0.45
for i, (n, name, sub) in enumerate(stages):
    row, col = divmod(i, 6)
    x = 1.6 + col * (bw + gap)
    y = 4.3 + row * (bh + 1.5)
    hb = n in human
    b = box(s, x, y, bw, bh, fill=WHITE if hb else LIGHT, line=BLUE if hb else None)
    if hb:
        b.line.width = Pt(2.5)
    text(s, x + 0.4, y + 0.35, bw - 0.8, 0.8, [n], size=13, bold=True, color=BLUE)
    text(s, x + 0.4, y + 1.05, bw - 0.8, 1.0, [name], size=18, bold=True)
    text(s, x + 0.4, y + 2.25, bw - 0.8, 1.0, [sub], size=12, color=GREY)
leg = box(s, 1.6, 15.0, 0.9, 0.6, fill=WHITE, line=BLUE)
leg.line.width = Pt(2.5)
text(s, 2.8, 14.92, 29, 0.9, ["人為決策點（5 個）：PICO 與納入標準 · 篩選分歧裁定 · 成對 vs 網絡統合分析 · GRADE · 臨床詮釋"],
     size=14)
text(s, 1.6, 16.2, 30, 1.2, [
    "輸出全是純文字檔（CSV · BibTeX · R · Quarto），放在 projects/<name>/，可版本控制、可重跑。"], size=14, color=GREY)
pagenum(s, 3)

# ---------------------------------------------------------------- 4 Stack
s = new("技術架構：代理負責流程，程式負責計算", "架構 · Architecture", notes=(
    "（約 60 秒）分工很明確：LLM 代理負責讀說明、呼叫工具、串流程；數字一律由 Python 和 R 算，不讓模型自己算。"
    "流程本身不綁廠牌：Claude Code、Codex、Gemini CLI 都能跑，甚至可以完全不用代理、照文件手動執行。"))
layers = [
    ("LLM 代理", "讀取各階段 SKILL.md、呼叫工具、串接流程\n不綁廠牌：Claude Code · Codex · Gemini CLI · Cursor…，或不用代理手動執行"),
    ("Python（uv）", "檢索 API、去重、AI 雙審篩選、資料萃取、驗證與品管腳本"),
    ("R", "meta / metafor（隨機效應、異質性、發表偏差）\ngemtc（貝氏）+ netmeta（頻率學派）網絡統合分析"),
    ("Quarto", "IMRaD 稿件、表格、圖說、引文 → PDF / DOCX / HTML"),
]
for i, (k, v) in enumerate(layers):
    y = 4.3 + i * 3.25
    box(s, 1.6, y, 6.4, 2.8, fill=BLUE)
    text(s, 1.6, y, 6.4, 2.8, [k], size=20, bold=True, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 8.3, y, 23.3, 2.8)
    text(s, 9.0, y, 22.0, 2.8, v.split("\n"), size=16, anchor=MSO_ANCHOR.MIDDLE, after=2)
pagenum(s, 4)

# ---------------------------------------------------------------- 5 Quality gates
s = new("品質閘門：沒過就不能往下走", "品管 · Quality gates", notes=(
    "（約 60 秒）自動化最大的風險是錯誤一路傳下去，所以每個階段都有用腳本執行的閘門，沒通過就停。"
    "例如雙審一致性 kappa 至少 0.6、每個萃取數值都要有原文出處、PRISMA 27 項、圖至少 300 dpi，"
    "還有 12 種過度宣稱的偵測，以及 0 到 100 分的投稿準備度。"))
gates = [
    ("κ ≥ 0.60", "雙審篩選一致性（Cohen's kappa）"),
    ("100%", "萃取數值附原文出處；每篇研究都有 RoB"),
    ("27 / 27", "PRISMA 2020 檢核（NMA 32 / 32）"),
    ("≥ 300 dpi", "每張圖點陣化後自動檢查並獨立審圖"),
    ("12 種", "過度宣稱（overclaim）樣式自動偵測"),
    ("0–100%", "投稿準備度分數（8 個面向）"),
]
for i, (big, desc) in enumerate(gates):
    row, col = divmod(i, 3)
    x, y = 1.6 + col * 10.4, 4.3 + row * 6.3
    box(s, x, y, 9.6, 5.6)
    text(s, x + 0.8, y + 0.8, 8.2, 2.2, [big], size=36, bold=True, color=BLUE)
    text(s, x + 0.8, y + 3.0, 8.2, 2.4, [desc], size=16)
pagenum(s, 5)

# ---------------------------------------------------------------- 6 Demo: ICI TNBC
s = new("示範一：ICI 用於三陰性乳癌術前治療", "結果 · Pairwise demonstration", notes=(
    "（約 60 秒）第一個示範：免疫檢查點抑制劑加上術前化療，用於早期三陰性乳癌。"
    "流程找到 5 篇隨機試驗、2,402 位病人，pCR 的相對風險 1.26，信賴區間 1.16 到 1.37，GRADE 高。"
    "整體約 14 小時產出完整稿件，人工估計要 100 小時以上。這些時間是我們自己的估計，不是對照試驗。"))
box(s, 1.6, 4.3, 15.0, 12.6)
text(s, 2.4, 5.0, 13.4, 12, [
    ("P", {"size": 14, "bold": True, "color": BLUE, "after": 0}), ("早期三陰性乳癌（TNBC）", {"after": 10}),
    ("I / C", {"size": 14, "bold": True, "color": BLUE, "after": 0}), ("ICI + 術前化療 vs 術前化療", {"after": 10}),
    ("O", {"size": 14, "bold": True, "color": BLUE, "after": 0}), ("pCR（主要）· EFS · OS · 嚴重不良事件", {"after": 10}),
    ("納入", {"size": 14, "bold": True, "color": BLUE, "after": 0}),
    ("5 篇 RCT，N = 2,402\nKEYNOTE-522 · IMpassion031 · GeparNuevo · NeoTRIPaPDL1 · CamRelief", {}),
], size=17)
box(s, 17.2, 4.3, 14.4, 7.6, fill=BLUE)
text(s, 18.0, 4.9, 13, 1, ["pCR 相對風險"], size=16, color=WHITE, bold=True)
text(s, 18.0, 6.0, 13, 2.6, ["RR 1.26"], size=54, bold=True, color=WHITE)
text(s, 18.0, 8.9, 13, 2.5, ["95% CI 1.16–1.37 · I² = 0%", "GRADE 高（⊕⊕⊕⊕）"], size=17, color=WHITE, after=2)
box(s, 17.2, 12.4, 6.9, 4.5)
text(s, 17.8, 12.9, 6, 1.8, ["≈ 14 h"], size=34, bold=True, color=BLUE)
text(s, 17.8, 14.9, 6, 2, ["流程產出完整稿件\n（人工估計 100+ h）"], size=13, color=GREY, after=0)
box(s, 24.7, 12.4, 6.9, 4.5)
text(s, 25.3, 12.9, 6, 1.8, ["27 / 27"], size=34, bold=True, color=BLUE)
text(s, 25.3, 14.9, 6, 2, ["PRISMA 2020 項目\n投稿準備度 95–98%"], size=13, color=GREY, after=0)
pagenum(s, 6)

# ---------------------------------------------------------------- 7 NMA figures
s = new("示範二：網絡統合分析圖表一次產出", "結果 · Network meta-analysis", notes=(
    "（約 50 秒）三種以上治療時改走網絡統合分析：貝氏 gemtc 為主、頻率學派 netmeta 做敏感度分析。"
    "一個指令產出網絡圖、league table、森林圖和 beading plot，照 Lancet 或 BMJ 的格式，"
    "並自動做不一致性檢定和圖面品管。範例資料是 netmeta 套件內建的 Parkinson 病資料。"))
pic = s.shapes.add_picture(str(A / "nma-showcase-light.png"), cm(1.6), cm(4.0), height=cm(13.6))
text(s, 18.8, 4.3, 12.8, 13, [
    "**一個指令**：nma_14_publication_figures.R",
    "A 網絡圖　B league table",
    "C 森林圖＋預測區間　D beading plot",
    "**自動附帶**：design-by-treatment 與 node-splitting 不一致性檢定、leave-one-out 排名穩定度、CINeMA 預評估",
    "**格式**：Lancet / BMJ 期刊樣式；圖面裁切與留白自動檢查",
    ("範例資料：Franchini 2012，dopamine agonists in Parkinson's disease（netmeta 內建）", {"size": 12, "color": GREY}),
], size=16, after=10)
pagenum(s, 7)

# ---------------------------------------------------------------- 8 Reproduction
s = new("可重現性：重跑已發表的統合分析", "驗證 · Benchmark", notes=(
    "（約 40 秒）為了檢查數字算得對，我們用 Colditz 1994 年 BCG 疫苗的經典統合分析當基準，"
    "13 篇試驗、從萃取表開始跑。結果 RR 0.490，四捨五入後和原文 0.49、0.34 到 0.70 完全一致。"
    "這只驗證了萃取到統計這一段；完整流程對照 Cochrane 回顧的驗證還在進行中。"))
box(s, 1.6, 4.3, 14.6, 10.2)
text(s, 2.4, 5.0, 13, 1, ["已發表（Colditz 1994，BCG 疫苗，13 篇試驗）"], size=15, color=GREY)
text(s, 2.4, 6.8, 13, 2.5, ["RR 0.49"], size=50, bold=True)
text(s, 2.4, 9.6, 13, 1.2, ["95% CI 0.34–0.70"], size=20)
box(s, 17.0, 4.3, 14.6, 10.2, fill=BLUE)
text(s, 17.8, 5.0, 13, 1, ["meta-pipe 重跑"], size=15, color=WHITE)
text(s, 17.8, 6.8, 13, 2.5, ["RR 0.490"], size=50, bold=True, color=WHITE)
text(s, 17.8, 9.6, 13, 1.2, ["95% CI 0.345–0.695"], size=20, color=WHITE)
text(s, 17.8, 11.6, 13, 2, ["四捨五入後與原文一致"], size=17, bold=True, color=WHITE)
text(s, 1.6, 15.2, 30, 2.5, [
    "範圍：驗證「萃取表 → 統計」這一段；資料與腳本附於 repo（tooling/projects/validation-bcg/）。",
    "完整流程對照已發表 Cochrane 回顧的正式驗證進行中。",
], size=15, color=GREY, after=2)
pagenum(s, 8)

# ---------------------------------------------------------------- 9 Conclusion
s = new("結論", "Take-home", notes=(
    "（約 50 秒）總結：meta-pipe 把系統性回顧與統合分析整條流程開源串起來，每段都有可稽核的檔案和閘門，"
    "關鍵決策保留給人。限制是：時間節省是自評估計，完整驗證還在進行，LLM 篩選與萃取仍需人工抽查。"
    "程式碼在 GitHub，論文在 arXiv，歡迎掃 QR code 使用和指教。謝謝。"))
text(s, 1.6, 4.2, 20.5, 8, [
    "**1　全流程**：從立題到投稿 11 階段一條龍，開源、不綁 LLM 廠牌",
    "**2　可稽核**：每段輸出純文字檔＋腳本化品質閘門，錯誤不往下傳",
    "**3　人在迴路**：5 個關鍵決策保留給研究者",
], size=19, after=16)
box(s, 1.6, 11.6, 20.5, 5.6)
text(s, 2.3, 12.1, 19.2, 5, [
    ("限制", {"bold": True, "color": BLUE, "size": 15}),
    "時間節省為作者自評估計，非對照研究",
    "完整流程對照已發表回顧的正式驗證進行中",
    "LLM 篩選與萃取仍需人工抽查",
], size=15, after=4)
for k, (img, lab) in enumerate([("qr_github.png", "GitHub\nhtlin222/meta-pipe"), ("qr_arxiv.png", "arXiv\n2606.28363")]):
    x = 23.0 + k * 4.6
    s.shapes.add_picture(str(A / img), cm(x), cm(4.4), width=cm(4.0))
    text(s, x - 0.2, 8.7, 4.4, 1.6, lab.split("\n"), size=11, align=PP_ALIGN.CENTER, after=0)
s.shapes.add_picture(str(A / "logo.png"), cm(24.4), cm(11.0), height=cm(6.2))
pagenum(s, 9)

prs.save(OUT)
print("wrote", OUT)
