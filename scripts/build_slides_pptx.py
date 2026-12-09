#!/usr/bin/env python3
"""期末簡報：以 Slidesgo「Computer Science Proposal Infographics」模板的外觀，產生與 Slides artifact 內容相同的 15 頁 .pptx。

用法：py -3.13 scripts/build_slides_pptx.py [--out report/final/build/slides.pptx]
封面組員、教師讀自不進 git 的 report/cover.json；輸出放在不進 git 的 report/final/build/。
需要 python-pptx。
"""
import argparse
import copy
import json
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from lxml import etree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "docs", "format", "Computer Science Proposal Infographics by Slidesgo.pptx")
FIG = os.path.join(ROOT, "results", "figures")

NAVY, NAVY2, BLUE, ICE, MINT, WHITE = "0F3570", "163F7E", "285293", "9FC5E8", "00F4AD", "FFFFFF"
EA = "Microsoft JhengHei"
BODY_LATIN = "Anaheim"


def rgb(h):
    return RGBColor.from_string(h)


def style_run(run, size, color=WHITE, bold=False, latin=BODY_LATIN):
    f = run.font
    f.size = Pt(size); f.bold = bold; f.color.rgb = rgb(color); f.name = latin
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rpr, qn(tag))
        el.set("typeface", EA)


def fill_tf(tf, paras, size, color=WHITE, bold=False, align=PP_ALIGN.LEFT, space=4, latin=BODY_LATIN):
    """paras：字串，或 [(文字, {bold, color, size})...] 的 run 列表。"""
    tf.word_wrap = True
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space)
        runs = para if isinstance(para, list) else [(para, {})]
        for text, o in runs:
            r = p.add_run(); r.text = text
            style_run(r, o.get("size", size), o.get("color", color), o.get("bold", bold), o.get("latin", latin))


def tb(slide, x, y, w, h, paras, size=12, color=WHITE, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space=4, name=None):
    s = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    tf = s.text_frame
    tf.margin_left = tf.margin_right = Inches(0.05); tf.margin_top = tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = anchor
    fill_tf(tf, paras, size, color, bold, align, space)
    return s


def card(slide, x, y, w, h, paras=None, size=12, line=ICE, fill=NAVY2, pad=0.15, space=5, anchor=MSO_ANCHOR.TOP):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    s.line.color.rgb = rgb(line); s.line.width = Pt(1.25)
    s.shadow.inherit = False
    tf = s.text_frame
    tf.margin_left = tf.margin_right = Inches(pad); tf.margin_top = tf.margin_bottom = Inches(pad * 0.8)
    tf.vertical_anchor = anchor
    if paras:
        fill_tf(tf, paras, size, space=space)
    return s


def set_border(cell, color=ICE, w=9525):
    tcpr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        old = tcpr.find(qn(tag))
        if old is not None:
            tcpr.remove(old)
        ln = etree.SubElement(tcpr, qn(tag), w=str(w))
        sf = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(sf, qn("a:srgbClr"), val=color)


def table(slide, x, y, widths, rows, size=11, header=True, align=None, row_h=0.34):
    nr, nc = len(rows), len(widths)
    gs = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(sum(widths)), Inches(row_h * nr))
    t = gs.table
    tblpr = t._tbl.tblPr
    for k in ("firstRow", "bandRow"):
        tblpr.set(k, "0")
    sid = tblpr.find(qn("a:tableStyleId"))
    if sid is not None:
        tblpr.remove(sid)
    for j, w in enumerate(widths):
        t.columns[j].width = Inches(w)
    for i, r in enumerate(rows):
        t.rows[i].height = Inches(row_h)
        for j in range(nc):
            c = t.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.08); c.margin_top = c.margin_bottom = Inches(0.04)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid(); c.fill.fore_color.rgb = rgb(BLUE if (header and i == 0) else NAVY2)
            set_border(c)
            c.text_frame.text = ""
            a = (align[j] if align else PP_ALIGN.LEFT)
            hd = header and i == 0
            fill_tf(c.text_frame, [r[j]], size, MINT if hd else WHITE, hd, a, space=0)
    return gs


def picture(slide, name, x, y, h=None, w=None, center=False):
    path = os.path.join(FIG, name)
    from PIL import Image
    iw, ih = Image.open(path).size
    if h is not None:
        w = h * iw / ih
    else:
        h = w * ih / iw
    if center:
        x = (10 - w) / 2
    # 圖是白底：外加一圈薄荷綠細框，讓它在深藍底上像一張卡片
    pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    pic.line.color.rgb = rgb(MINT); pic.line.width = Pt(1)
    return pic


def slide_number(slide):
    """右下角頁碼：PowerPoint 的 slidenum 欄位，增刪投影片時自動更新。"""
    s = slide.shapes.add_textbox(Inches(8.9), Inches(5.22), Inches(0.6), Inches(0.3))
    s.name = "slide number"
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.RIGHT
    fld = etree.SubElement(p._p, qn("a:fld"), id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", type="slidenum")
    rpr = etree.SubElement(fld, qn("a:rPr"), lang="en-US", sz="1000", b="0")
    sf = etree.SubElement(rpr, qn("a:solidFill")); etree.SubElement(sf, qn("a:srgbClr"), val=ICE)
    etree.SubElement(rpr, qn("a:latin"), typeface=BODY_LATIN)
    etree.SubElement(fld, qn("a:t")).text = str(len(slide.part.package.presentation_part.presentation.slides))


def content_slide(prs, layout, eyebrow, title, notes):
    s = prs.slides.add_slide(layout)
    s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(NAVY)
    t = s.shapes.title
    t.text_frame.text = ""
    fill_tf(t.text_frame, [title], 24, MINT, True, PP_ALIGN.CENTER, 0, latin="Bebas Neue")
    tb(s, 0.79, 0.16, 8.43, 0.3, [eyebrow], 11, ICE, True, PP_ALIGN.CENTER, name="eyebrow")
    s.notes_slide.notes_text_frame.text = notes
    slide_number(s)
    return s


def note_box(slide, y, paras, h=0.62):
    return card(slide, 0.9, y, 8.2, h, paras, 12, line=MINT, fill=NAVY2, anchor=MSO_ANCHOR.MIDDLE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "report", "final", "build", "slides.pptx"))
    a = ap.parse_args()
    cfgp = os.path.join(ROOT, "report", "cover.json")
    cfg = json.load(open(cfgp, encoding="utf-8")) if os.path.exists(cfgp) else {}
    members = "　　".join(cfg.get("members", ["學號 姓名"]))
    teacher = cfg.get("teacher", "（授課教師）")

    prs = Presentation(TEMPLATE)
    layouts = {l.name: l for l in prs.slide_layouts}
    title_only = layouts["TITLE_ONLY"]
    cover_src = prs.slides[0]

    # 結尾頁：複製封面的電路裝飾
    end = prs.slides.add_slide(cover_src.slide_layout)
    for sh in list(end.placeholders):
        sh._element.getparent().remove(sh._element)
    for sh in cover_src.shapes:
        if not sh.is_placeholder:
            end.shapes._spTree.append(copy.deepcopy(sh._element))

    # 刪掉模板的第 2～35 頁（範例頁）
    sldIdLst = prs.slides._sldIdLst
    ids = list(sldIdLst)
    for sid in ids[1:35]:
        prs.part.drop_rel(sid.get(qn("r:id")))
        sldIdLst.remove(sid)

    # ---------- 1 封面 ----------
    c = prs.slides[0]
    ph = {p.placeholder_format.idx: p for p in c.placeholders}
    ph[0].text_frame.text = ""
    fill_tf(ph[0].text_frame, ["消費級 GPU 上本地大型語言模型之", "推論速度、記憶體與品質權衡分析"], 30, MINT, True,
            PP_ALIGN.CENTER, 2, latin="Bebas Neue")
    ph[0].top = Inches(1.45); ph[1].top = Inches(3.5)
    ph[1].text_frame.text = ""
    fill_tf(ph[1].text_frame, ["Qwen3.8-27B × RTX 3060 12GB ／ RTX 5060 Ti 16GB"], 15, WHITE, False, PP_ALIGN.CENTER, 0)
    tb(c, 1.19, 1.1, 7.63, 0.35, ["人工智慧　Final Project"], 13, ICE, True, PP_ALIGN.CENTER)
    tb(c, 1.19, 4.08, 7.63, 0.35, [members], 13, WHITE, True, PP_ALIGN.CENTER)
    tb(c, 1.19, 4.4, 7.63, 0.3, ["指導教授：" + teacher], 11, ICE, False, PP_ALIGN.CENTER)
    c.notes_slide.notes_text_frame.text = (
        "【講者：金竑諺｜約 0:30】大家好，我們這組的題目是在消費級顯示卡上部署本地大型語言模型，分析速度、記憶體和品質之間怎麼取捨。"
        "我們用的是 Qwen3.8-27B，一顆 270 億參數的思考型模型，在兩張卡上跑：12GB 的 RTX 3060 和 16GB 的 RTX 5060 Ti。"
        "前半由我介紹問題、方法和資源量測，後半由蘇翔安報告任務實驗與結論。")

    # ---------- 2 研究問題 ----------
    s = content_slide(prs, title_only, "研究問題", "VRAM 固定時，資源該花在哪裡？",
        "【講者：金竑諺｜約 1:00】一張顯示卡的記憶體是固定的。放模型時有三個東西在搶：第一是權重精度，量化等級越高越準，但檔案越大；"
        "第二是 context 長度，決定能讀多長的文件；第三是讓模型多想，思考型模型想越久越容易答對，但使用者要等越久。"
        "我們把這個問題拆成四個研究問題：RQ1 量化對品質和速度的影響；RQ2 兩種卡的最佳設定；RQ3 是這次的主軸，低精度但多想，能不能贏過高精度少想；"
        "RQ4 是應用面，接一個計算工具能不能修正算術錯誤。")
    for k, (h, b) in enumerate([("權重精度", "量化等級越高越準，但權重越大，擠掉其他用途"),
                                ("context 長度", "能讀多長的文件、能想多長的推理過程"),
                                ("多想幾個 token", "思考型模型想越久越容易答對，但使用者要等")]):
        card(s, 0.6 + k * 3.0, 1.25, 2.8, 1.3, [[(h, {"bold": True, "color": MINT, "size": 15})], b], 12)
    table(s, 0.6, 2.8, [0.8, 8.0], [
        ["RQ1", "量化等級如何影響品質（KL 散度、困惑度）與速度？"],
        ["RQ2", "12GB 與 16GB 下的最佳設定？最大 context、MTP 推測解碼的速度與代價"],
        ["RQ3", "低精度多想，能不能補回高精度少想？（同樣等待時間比答對率）"],
        ["RQ4", "計算工具能否修正本地模型的算術錯誤？"]], 12, header=False, row_h=0.42)

    # ---------- 3 模型特點 ----------
    s = content_slide(prs, title_only, "為什麼選這顆模型", "Qwen3.8-27B 的兩個特點，讓問題變得有趣",
        "【講者：金竑諺｜約 1:00】為什麼選 Qwen3.8-27B？它有兩個特點。第一，它是混合架構，64 層裡只有 16 層是傳統注意力、需要 KV cache，"
        "其他層是固定大小的遞迴狀態。所以每個 token 只要 34 KiB，32K context 才 1 GiB 左右。換句話說 context 很便宜，真正吃記憶體的是權重。"
        "第二，它是思考型模型，回答前會先推理。llama.cpp 可以設定思考預算，強制它最多想幾個 token，所以「想多久」就變成一個可以調的資源，這正是 RQ3 要比的東西。")
    card(s, 0.6, 1.25, 4.3, 3.8, [[("16 ／ 64 層", {"bold": True, "color": MINT, "size": 32})],
        [("混合架構：只有 16 層有 KV cache", {"bold": True, "size": 15})],
        "每個 token 的 KV 只要 34 KiB（q8_0），32K context 才 1.06 GiB。",
        [("context 很便宜，權重才是瓶頸。", {"bold": True, "color": MINT})]], 13, space=8)
    card(s, 5.1, 1.25, 4.3, 3.8, [[("先想再答", {"bold": True, "color": MINT, "size": 32})],
        [("思考型模型", {"bold": True, "size": 15})],
        "回答前先產生一段推理，答對率和想多久有關；llama.cpp 可用思考預算（reasoning budget）限制長度。",
        [("「想多久」變成可以調的資源。", {"bold": True, "color": MINT})]], 13, space=8)

    # ---------- 4 實驗設計 ----------
    s = content_slide(prs, title_only, "實驗設計", "兩張卡、五種量化、五組實驗",
        "【講者：金竑諺｜約 1:00】實驗環境上，我們刻意讓兩台機器只差在硬體：同一個驅動版本、同一個 llama.cpp Docker 映像，用 digest 鎖定，模型檔也比對過 SHA-256。"
        "實驗分五組：E1 量速度、E2 量記憶體和最大 context、E3 用 KL 散度量品質損失、E4 是主要的任務實驗，總共 912 次作答、E5 測計算工具。"
        "量化有五種，3060 全部放進 GPU 的只有三種，5060 Ti 有四種。")
    tb(s, 0.6, 1.15, 8.8, 0.55, ["兩台機器只差在硬體：同驅動 595.91.07、同 llama.cpp b11347 Docker 映像（digest 鎖定）、同模型檔 SHA-256。"], 12)
    table(s, 0.6, 1.8, [1.4, 4.0, 3.4], [
        ["實驗", "量什麼", "規模"],
        ["E1 速度", "生成／讀 prompt 速度 × context 深度", "llama-bench，每點 5 次"],
        ["E2 記憶體", "各量化的最大 context，驗證記憶體公式", "二分搜尋，解析度 1,024 token"],
        ["E3 品質", "KL 散度、困惑度（基準 Q8_0）", "WikiText-2，29.7 萬 token"],
        ["E4 任務", "量化 × 思考預算的答對率與等待時間", "12 條件 × 76 次＝912 次作答"],
        ["E5 工具", "有無計算工具的答對率", "14 題 × 2 次 × 2 組"]], 11.5, row_h=0.38)
    tb(s, 0.6, 4.25, 8.8, 0.6, ["量化：UD-IQ2_XXS、Q2_K_XL、IQ3_XXS、IQ4_XS、Q4_K_XL（Unsloth 動態量化 GGUF）；3060 放得下前 3 種，5060 Ti 放得下前 4 種"], 10.5, ICE)

    # ---------- 5 品質 ----------
    s = content_slide(prs, title_only, "RQ1 · E3 品質 × E1 速度", "量化越低，品質損失加速變大，速度卻只快一點",
        "【講者：金竑諺｜約 1:15】先看 RQ1。左圖橫軸是模型檔大小，縱軸是和 Q8_0 基準的 KL 散度，對數軸。可以看到檔案越小，品質損失增加得越快：IQ2_XXS 是 0.244，IQ4_XS 只有 0.027，差 9 倍。"
        "右圖是品質對速度：生成速度主要受記憶體頻寬限制，所以權重小一點只會快一點，5060 Ti 上 IQ2_XXS 比 IQ4_XS 快 48%。"
        "最大的落差是模型放不進 GPU 的時候：3060 跑 IQ4_XS 要把部分層放到 CPU，速度掉到 8.9 tok/s。所以結論是：能全部放進 GPU 的最高量化，通常就是速度品質的甜蜜點。")
    picture(s, "e3_quality_speed.png", 0, 1.15, h=3.05, center=True)
    note_box(s, 4.4, ["IQ2_XXS 的 KL 散度是 IQ4_XS 的 9 倍，生成速度只快 48%（5060 Ti）。放不進 GPU 時最慘：3060 跑 IQ4_XS 只剩 8.9 tok/s。"])

    # ---------- 6 記憶體 ----------
    s = content_slide(prs, title_only, "RQ2 · E2 記憶體", [("記憶體可以事先算準：KV 公式誤差 0 ", {}), ("MiB", {"latin": EA})],
        "【講者：金竑諺｜約 1:15】RQ2 先看記憶體。點是實測的 nvidia-smi，虛線是我們的記憶體模型：權重加上固定的遞迴狀態和運算暫存，再加上每 token 約 39 KiB。"
        "KV cache 的公式值和實測在兩張卡共 51 個點上完全一樣，誤差 0 MiB。我們用 3060 的數據建模，在量 5060 Ti 之前先寫下預測：IQ4_XS 最大 context 約 71,909，實測 70,400，只差 2%。"
        "這表示部署前就能算出一張卡放得下什麼。圖例裡就是每種量化的最大 context，例如 12GB 卡跑 IQ3_XXS 最多 4.8 萬，降到 IQ2_XXS 可以到 13 萬。")
    picture(s, "e2_vram_vs_ctx.png", 0, 1.15, h=3.05, center=True)
    note_box(s, 4.4, ["用 3060 的數據建模，事先預測 5060 Ti 跑 IQ4_XS 最大 context 為 71,909；實測 70,400，誤差約 2%。"])

    # ---------- 7 MTP ----------
    s = content_slide(prs, title_only, "RQ2 · MTP 推測解碼", "MTP：短答最多快 2.8 倍，實戰推理約 1.5 倍",
        "【講者：金竑諺｜約 1:15】RQ2 的另一個選項是 MTP 推測解碼：用一個小的草稿模型一次猜好幾個 token，再讓大模型一起驗證。"
        "在關閉思考的短回答上效果很好，IQ4_XS 寫數學可以快 2.8 倍。但中文閒聊時草稿常猜錯，接受率只有 0.22，反而變慢。"
        "最重要的是最後一列：在真正的 AIME 推理作答時，接受率只有 0.45，實際約 1.5 倍。所以短測試的數字不能直接拿來用。"
        "代價是記憶體多 1.9 GiB，12GB 卡要開只能退到 Q2_K_XL。接下來由蘇翔安說明這些取捨在實際任務上的結果。")
    R = PP_ALIGN.RIGHT; L = PP_ALIGN.LEFT
    table(s, 0.6, 1.15, [3.8, 1.5, 1.7, 1.8], [
        ["情境（RTX 5060 Ti，n_max 4）", "接受率", "生成速度", "加速"],
        ["IQ4_XS・數學・關閉思考", "0.83", "77.5 tok/s", "×2.79"],
        ["Q2_K_XL・數學・關閉思考", "0.78", "74.4 tok/s", "×2.12"],
        ["Q2_K_XL・中文問答・關閉思考", "0.22", "34.1 tok/s", "×0.97（變慢）"],
        ["Q2_K_XL・AIME 實戰・開啟思考", "0.45", "52.2 tok/s", "約 ×1.5"]], 11.5, align=[L, R, R, R], row_h=0.36)
    card(s, 0.6, 3.2, 4.3, 1.75, [[("代價：VRAM", {"bold": True, "color": MINT, "size": 15})],
        "Q2_K_XL、16K context：9,658 → 11,548 MiB（+1.9 GiB）。12GB 卡要開 MTP 只能用 Q2_K_XL。"], 12)
    card(s, 5.1, 3.2, 4.3, 1.75, [[("結論", {"bold": True, "color": MINT, "size": 15})],
        "MTP 的效果取決於「下一個 token 好不好猜」：程式、數學快很多，閒聊反而變慢。"], 12)

    # ---------- 8 E4 設計 ----------
    s = content_slide(prs, title_only, "RQ3 · E4 任務實驗設計", "低精度多想，能不能補回高精度少想？",
        "【講者：蘇翔安｜約 1:00】接下來是這次的主軸 RQ3。題目用 AIME 2026 全部 30 題，加上我們自己出的 8 題難題，每題作答兩次。"
        "條件是三種量化乘三種思考預算，1K、4K、16K token，再加上 Q2_K_XL 開 MTP，總共 912 次作答。"
        "批改完全用程式比對標準答案，寫程式的題目在斷網的沙箱容器裡跑測試，不讓 LLM 批改 LLM。"
        "統計上因為同一題在每個條件都做過，用配對的 McNemar 檢定，信賴區間用以題目為單位的 bootstrap。我們關心的時間是 TTA，也就是從送出問題到開始看到答案要等多久。")
    for k, (h, b, sm) in enumerate([
            ("題目", "AIME 2026 全部 30 題＋自出難題 8 題（含 1 題寫程式），每題作答 2 次。", "AIME 答案都是 0～999 的整數，可以用程式直接批改。"),
            ("條件", "3 種量化（IQ4_XS、IQ3_XXS、Q2_K_XL）× 3 種思考預算（1K、4K、16K token），另加 Q2_K_XL＋MTP。", "12 個條件 × 76 次＝912 次作答，0 筆錯誤紀錄。"),
            ("批改與統計", "程式比對標準答案；程式題在斷網的沙箱容器執行測試。不讓 LLM 批改 LLM。", "Wilson 95% 信賴區間；同題配對的 McNemar 檢定＋以題目為單位的 bootstrap。")]):
        card(s, 0.6 + k * 3.0, 1.2, 2.8, 2.95, [[(h, {"bold": True, "color": MINT, "size": 15})], b, [(sm, {"color": ICE, "size": 10.5})]], 12, space=7)
    note_box(s, 4.35, ["等待時間 TTA＝送出問題到開始輸出答案。兩張卡分工跑不同條件，再用 E1 速度把時間換算到同一張卡比較。"])

    # ---------- 9 預算 ----------
    s = content_slide(prs, title_only, "RQ3 · 結果一", "思考預算的影響，遠大於量化等級",
        "【講者：蘇翔安｜約 1:15】第一個結果：橫軸是思考預算，縱軸是答對率。四條線都往右上升得很快，預算每提高一級，答對率增加 20 到 41 個百分點，8 組比較全部非常顯著。"
        "反過來看同一個預算下，四條線彼此很接近，量化之間最多差 12 個百分點，9 組比較都沒有達到顯著。在 16K 預算下，IQ4_XS 和 IQ3_XXS 甚至都是 69/76。"
        "也就是說，在推理任務上，讓模型多想比用更高精度的權重重要得多。")
    picture(s, "e4_acc_vs_budget.png", 0.6, 1.2, h=3.85)
    card(s, 6.55, 1.2, 2.85, 1.8, [[("+20～41 點", {"bold": True, "color": MINT, "size": 26})],
        "預算每提高一級（1K→4K→16K），答對率增加的幅度；8 組比較全部 p < 0.005"], 11.5)
    card(s, 6.55, 3.25, 2.85, 1.8, [[("≤ 12 點", {"bold": True, "color": ICE, "size": 26})],
        "同一預算下，不同量化之間的差距；9 組比較 McNemar 都不顯著（p ≥ 0.06）"], 11.5)

    # ---------- 10 TTA ----------
    s = content_slide(prs, title_only, "RQ3 · 結果二", "拉到同樣的等待時間比，勝負取決於誰想得快",
        "【講者：蘇翔安｜約 1:15】但是多想要付出時間。所以 RQ3 真正的問題是：在同樣的等待時間下誰比較準？這張圖橫軸是平均等待時間，縱軸是答對率，越左上越好。"
        "因為不同條件是在不同的卡上跑的，我們用 E1 量到的速度，把每次作答的思考 token 數換算成在另一張卡上要等多久。這個方法先用實測驗證過，9 個條件的推算和實測都只差 3% 以內。"
        "右圖是 16GB 的卡：IQ4_XS 和 IQ3_XXS 兩條線幾乎重疊，Q2_K_XL 略低一些，但藍色的 Q2_K_XL 加 MTP 整條往左移，因為它每秒產生的 token 多了一半。")
    picture(s, "e4_acc_vs_tta.png", 0, 1.15, h=3.1, center=True)
    note_box(s, 4.45, ["把時間換算到另一張卡的方法，先在 9 個條件上和實測比對過：推算值與實測差 0.4～2.7%。"], h=0.55)

    # ---------- 11 RQ3 答案 ----------
    s = content_slide(prs, title_only, "RQ3 · 答案", "精度高一級，不如多想一級",
        "【講者：蘇翔安｜約 1:30】所以 RQ3 的答案是：精度高一級，不如多想一級。三個證據。第一，在同一張卡上，IQ3_XXS 和 IQ4_XS 在 16K 預算下都是 69 題，4K 下是 51 對 52，權重小了 3 GB，品質幾乎沒有損失。"
        "第二，在 16GB 卡上，想得快就能想得多：Q2_K_XL 加 MTP 生成速度將近兩倍，在 16K 預算下答對 88.2%，平均等 3 分鐘；IQ4_XS 是 90.8%，要等 5 分鐘。時間少 42%，答對率的差異不顯著。"
        "第三，12GB 的卡只要願意等，IQ3_XXS 想到 16K 可以贏過 16GB 卡用 IQ4_XS 只想 4K，多 22 個百分點。要提醒的是第三點的時間是 8 分鐘對 2 分鐘，不是同樣時間。")
    for k, (h, big, col, b, hl) in enumerate([
            ("同一張卡、同樣時間", "69 ＝ 69", ICE, "16K 預算下 IQ3_XXS 與 IQ4_XS 都答對 69/76；4K 預算 51 對 52。省下的權重空間，品質幾乎沒損失。", False),
            ("16GB：想得快，就能想得多", "−42% 時間", MINT, "Q2_K_XL＋MTP 16K：88.2%，平均 179 秒；IQ4_XS 16K：90.8%，307 秒。差 −2.6 點（95% CI −10.5～+3.9），不顯著。", True),
            ("12GB 願意等，就能贏", "+22.4 點", ICE, "3060 跑 IQ3_XXS 16K（90.8%，平均 7.9 分鐘）勝過 5060 Ti 跑 IQ4_XS 4K（68.4%，2 分鐘）；p < 0.001。", False)]):
        card(s, 0.6 + k * 3.0, 1.2, 2.8, 3.85, [[(h, {"bold": True, "size": 14})], [(big, {"bold": True, "color": col, "size": 26})], b], 12,
             line=MINT if hl else ICE, space=8)

    # ---------- 12 E5 ----------
    s = content_slide(prs, title_only, "RQ4 · E5 計算工具", "接上計算工具：20/28 → 28/28，而且更快",
        "【講者：蘇翔安｜約 1:15】RQ4 測計算工具。我們出了 12 題需要大數或精確計算的題目，加上之前的兩題，用 IQ3_XXS 在 3060 上跑，一組沒有工具，一組可以呼叫一個計算器。"
        "計算器用語法樹精確計算，不用 eval，比較安全。沒有工具時答對 20/28，錯在複利、模運算、組合數這類算很久的題目；有工具時 28/28 全對。"
        "而且平均等待從 130 秒降到 49 秒，因為模型不用自己一位數一位數地算。沒工具答錯的 8 次，全部都是想到預算上限還沒算完。"
        "同題配對的 McNemar 檢定 p 是 0.008；如果保守地以題目為單位，5 題改善、0 題變差，p 是 0.06，題目數還不夠多。")
    picture(s, "e5_grid.png", 0, 1.15, h=2.95, center=True)
    note_box(s, 4.3, [[("平均等待 ", {}), ("130 → 49 秒", {"bold": True, "color": MINT}), ("（思考 token 2,689 → 853）。無工具答錯的 8 次，", {}),
                       ("全部", {"bold": True, "color": MINT}), ("是想到 4,096 token 上限還算不完。", {})]], h=0.7)

    # ---------- 13 部署建議 ----------
    s = content_slide(prs, title_only, "RQ2 · 部署建議", "12GB 與 16GB 該怎麼設定",
        "【講者：蘇翔安｜約 1:15】把結果整理成部署建議。12GB 的卡做推理，選 IQ3_XXS 加 16K 思考預算；要讀長文件時，依需要的長度選量化，最多可以到 13 萬 token。"
        "16GB 的卡做推理，我們推薦 Q2_K_XL 加 MTP，三分鐘就能有 88% 的答對率；如果要最高分、不在意多等兩分鐘，就用 IQ4_XS。"
        "日常聊天不要開 MTP，因為會變慢。需要計算的任務，一定要接計算工具。這張表和期中計畫書依 context 選量化的表一致，期末多了任務實驗支持的推理設定。")
    table(s, 0.6, 1.15, [1.0, 1.5, 6.3], [
        ["顯示卡", "用途", "建議設定（依本研究實測）"],
        ["12GB", "推理、數學", "IQ3_XXS＋思考預算 16K：90.8%，平均等 7.9 分鐘"],
        ["12GB", "長文件", "依 context 選量化：≤ 48K IQ3_XXS、≤ 75K Q2_K_XL、≤ 131K IQ2_XXS"],
        ["16GB", "推理、數學", "Q2_K_XL＋MTP（n_max 4）＋16K：88.2%，平均 3.0 分鐘；要最高分選 IQ4_XS 16K（90.8%，5.1 分鐘）"],
        ["16GB", "長文件", "≤ 70K IQ4_XS、≤ 151K IQ3_XXS、≤ 233K IQ2_XXS"],
        ["兩者", "日常問答", "不開 MTP（中文問答接受率只有 0.22，反而變慢）"],
        ["兩者", "需要計算", "一律接計算工具：答對率與速度同時改善"]], 11, row_h=0.46)
    tb(s, 0.6, 4.75, 8.8, 0.4, ["時間為 AIME 等級題目的平均等待時間（實測）；各卡最大 context 為 E2 實測，KV cache 用 q8_0。"], 10, ICE)

    # ---------- 14 結論與限制 ----------
    s = content_slide(prs, title_only, "結論與限制", "結論：把資源花在「多想」，把算術交給工具",
        "【講者：蘇翔安｜約 1:00】總結三點。第一，這顆模型的混合架構讓 context 很便宜，記憶體用量可以在部署前精確算出來。"
        "第二，推理任務的答對率主要由思考預算決定，量化等級影響小，IQ3_XXS 和 IQ4_XS 在同樣時間下幾乎一樣。"
        "第三，與其追求高精度權重，不如用 MTP 加快生成，讓模型在同樣時間內想得更多，並把算術交給工具。限制方面：每個條件只有 38 題，只能偵測較大的差異；只測了一個模型、一個推理引擎版本；"
        "思考預算是強制截斷，不是模型自己決定停止；另外 3060 有 170 W 的功耗上限，時脈沒有跑滿。")
    card(s, 0.6, 1.2, 4.3, 3.85, [[("結論", {"bold": True, "color": MINT, "size": 16})],
        "1. 混合架構讓 context 很便宜，記憶體可在部署前算準（KV 誤差 0 MiB）。",
        "2. 推理答對率主要由思考預算決定；IQ3_XXS 與 IQ4_XS 在同樣時間下幾乎一樣。",
        "3. 用 MTP 加快生成、讓模型在同樣時間內多想，並把算術交給工具，比追求高精度權重更有效。"], 12, line=MINT, space=9)
    card(s, 5.1, 1.2, 4.3, 3.85, [[("限制", {"bold": True, "color": ICE, "size": 16})],
        "• 每個條件 38 題 × 2 次，只能偵測較大的差異，量化間的小差距無法定論。",
        "• 只測一個模型與單一 llama.cpp 版本；MTP 只在 Q2_K_XL 上做任務實驗。",
        "• 思考預算是強制截斷；RTX 3060 受 170 W 功耗上限，時脈未跑滿。"], 12, space=9)

    # ---------- 15 結尾（移到最後） ----------
    tb(end, 1.19, 1.3, 7.63, 0.4, ["Q&A"], 16, ICE, True, PP_ALIGN.CENTER)
    tb(end, 1.19, 1.75, 7.63, 1.1, ["謝謝聆聽"], 48, MINT, True, PP_ALIGN.CENTER)
    tb(end, 1.19, 3.0, 7.63, 0.5, ["消費級 GPU 上本地大型語言模型之推論速度、記憶體與品質權衡分析"], 14, WHITE, False, PP_ALIGN.CENTER)
    tb(end, 1.19, 4.1, 7.63, 0.35, [members + "｜指導教授：" + teacher], 11, ICE, False, PP_ALIGN.CENTER)
    end.notes_slide.notes_text_frame.text = (
        "【兩人｜Q&A 5 分鐘】可能被問到的問題與回答要點：\n"
        "1. 為什麼不用 LLM 批改？——本地模型大數運算常出錯，答案一律用程式比對；程式題在斷網沙箱執行測試。\n"
        "2. 兩張卡跑不同條件怎麼比時間？——用 E1 速度把思考 token 換算成等待時間，9 個條件推算與實測差 3% 以內。\n"
        "3. MTP 會不會改變答案品質？——同量化同預算下，有無 MTP 的答對率差異 3 組都不顯著（p 0.34～0.63）。\n"
        "4. 為什麼 3060 沒跑 IQ4_XS？——12GB 放不下全部層，部分卸載只剩 8.9 tok/s，16K 預算要等太久。\n"
        "5. 題目會不會太少？——是，限制已說明；我們用配對檢定提高檢定力，並報告信賴區間而非只報顯著與否。")
    lst = prs.slides._sldIdLst
    end_id = [e for e in lst if prs.part.related_part(e.get(qn("r:id"))) is end.part][0]
    lst.remove(end_id); lst.append(end_id)

    cp = prs.core_properties
    cp.author = cp.last_modified_by = cfg.get("author", "")
    cp.title = "消費級 GPU 上本地大型語言模型之推論速度、記憶體與品質權衡分析"
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    prs.save(a.out)
    print("wrote", a.out, len(prs.slides), "slides")


if __name__ == "__main__":
    main()
