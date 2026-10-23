from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "docs" / "TRADING_Mimari_Ilerleme_Haritasi_v1_2_20260812.docx"

BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
NAVY = "17324D"
MUTED = "667085"
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F2F4F7"
GREEN = "DDF3E4"
GREEN_TEXT = "176B3A"
AMBER = "FFF0CC"
AMBER_TEXT = "7A5200"
GRAY = "E7E9ED"
GRAY_TEXT = "4B5563"
RED = "FDE2E2"
RED_TEXT = "9B1C1C"
WHITE = "FFFFFF"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for tag, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{tag}"))
        if node is None:
            node = OxmlElement(f"w:{tag}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa: list[int], indent_dxa: int = 120) -> None:
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    total = sum(widths_dxa)
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent_dxa))
    tbl_ind.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            width = widths_dxa[idx]
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def mark_header_row(table) -> None:
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:tblHeader")) is None:
        tr_pr.append(OxmlElement("w:tblHeader"))


def set_font(run, name="Calibri", size=None, bold=None, color=None, italic=None) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:ascii"), name)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def set_cell_text(cell, text: str, *, size=9, bold=False, color="000000", align=None) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    if align is not None:
        p.alignment = align
    r = p.add_run(text)
    set_font(r, size=size, bold=bold, color=color)


def add_field(paragraph, field_name: str) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = field_name
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, text, end])


def add_heading(doc, text: str, level: int = 1):
    p = doc.add_paragraph(text, style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    return p


def add_body(doc, text: str, *, bold_prefix: str | None = None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.25
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        set_font(r1, bold=True)
        r2 = p.add_run(text[len(bold_prefix):])
        set_font(r2)
    else:
        r = p.add_run(text)
        set_font(r)
    return p


def add_callout(doc, label: str, text: str, fill=LIGHT_BLUE, accent=BLUE):
    table = doc.add_table(rows=1, cols=1)
    set_table_geometry(table, [9360])
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(label)
    set_font(r, size=10, bold=True, color=accent)
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Pt(0)
    p2.paragraph_format.line_spacing = 1.15
    r2 = p2.add_run(text)
    set_font(r2, size=10, color=NAVY)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def status_style(status: str) -> tuple[str, str]:
    if status == "TAMAM":
        return GREEN, GREEN_TEXT
    if status == "KISMI":
        return AMBER, AMBER_TEXT
    if status == "BEKLIYOR":
        return GRAY, GRAY_TEXT
    return RED, RED_TEXT


def build() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11)
    sec.top_margin = Inches(1)
    sec.bottom_margin = Inches(1)
    sec.left_margin = Inches(1)
    sec.right_margin = Inches(1)
    sec.header_distance = Inches(0.492)
    sec.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25
    for name, size, color, before, after in (
        ("Heading 1", 16, BLUE, 18, 10),
        ("Heading 2", 13, BLUE, 14, 7),
        ("Heading 3", 12, DARK_BLUE, 10, 5),
    ):
        st = styles[name]
        st.font.name = "Calibri"
        st._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        st._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)

    header = sec.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = header.add_run("TRADING ARCHITECTURE v1.2  |  KURULUM DURUMU")
    set_font(hr, size=8.5, bold=True, color=MUTED)
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    fr = footer.add_run("12 Ağustos 2026  |  Sayfa ")
    set_font(fr, size=8.5, color=MUTED)
    add_field(footer, "PAGE")

    kicker = doc.add_paragraph()
    kicker.paragraph_format.space_after = Pt(3)
    kr = kicker.add_run("MİMARİ UYGUNLUK VE İLERLEME RAPORU")
    set_font(kr, size=10, bold=True, color=BLUE)
    title = doc.add_paragraph()
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(5)
    tr = title.add_run("Trading Mimari İlerleme Haritası")
    set_font(tr, size=25, bold=True, color=NAVY)
    subtitle = doc.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(14)
    sr = subtitle.add_run("v1.2 kararlarına göre tamamlananlar, eksikler ve kesin devam sırası")
    set_font(sr, size=13, color=MUTED)

    meta = doc.add_table(rows=4, cols=2)
    set_table_geometry(meta, [1900, 7460])
    for i, (label, value) in enumerate((
        ("Bağlayıcı kaynak", "TRADING_Kurulum_Oncesi_Mimari_Kararlar_v1_2.pdf (27 sayfa)"),
        ("Canlı hedef", "ollama@192.168.8.61:/srv/ai-server/trading"),
        ("Durum zamanı", "12 Ağustos 2026, 14:11 +03"),
        ("Onaylı istisna", "Shadow-first yerine Binance Futures Demo execute-first; ADR-038 ile sınırlı"),
    )):
        set_cell_shading(meta.cell(i, 0), LIGHT_GRAY)
        set_cell_text(meta.cell(i, 0), label, size=9, bold=True, color=NAVY)
        set_cell_text(meta.cell(i, 1), value, size=9)
    mark_header_row(meta)

    doc.add_paragraph()
    add_callout(
        doc,
        "NET DURUM",
        "Execution ve safety omurgası ileri seviyede; Alpha Acceptance ve ekonomik promotion tamamlanmadı. "
        "Sistem Demo execution testine uygun, fakat kârlılık kanıtlı veya small-live hazır değil.",
        fill=AMBER,
        accent=AMBER_TEXT,
    )

    add_heading(doc, "1. Yönetici özeti", 1)
    summary_rows = [
        ("TAMAM", "Collector korunuyor; V4 entry policy, immutable TradeIntent sınırı, final guard ve Demo submit/ACK yolu çalışıyor."),
        ("TAMAM", "BTC, ETH ve SOL execute kapsamına uygun; ISOLATED ve 10/20x mimari politikasında."),
        ("KISMI", "Doğal akış 5 submit ACK üretti fakat fill olmadı; fill sonrası doğal protection/lifecycle/trailing kanıtı bekliyor."),
        ("KISMI", "Feature, context ve TREND_PULLBACK_V0 kodu/testleri var; canlı/replay parity ve ARMED refresh kapsamı tamamlanmadı."),
        ("BEKLIYOR", "Point-in-time dataset, walk-forward/OOS, >=200 trigger, >=100 fill, all-cost expectancy ve bootstrap CI gate."),
    ]
    t = doc.add_table(rows=1, cols=2)
    set_table_geometry(t, [1500, 7860])
    set_cell_text(t.cell(0, 0), "Durum", size=9, bold=True, color=WHITE)
    set_cell_text(t.cell(0, 1), "Özet", size=9, bold=True, color=WHITE)
    set_cell_shading(t.cell(0, 0), NAVY)
    set_cell_shading(t.cell(0, 1), NAVY)
    for status, text in summary_rows:
        row = t.add_row()
        fill, color = status_style(status)
        set_cell_shading(row.cells[0], fill)
        set_cell_text(row.cells[0], status, size=8.5, bold=True, color=color, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_text(row.cells[1], text, size=9)
    set_table_geometry(t, [1500, 7860])
    mark_header_row(t)

    doc.add_page_break()
    add_heading(doc, "2. İşaretli ana mimari harita", 1)
    add_body(doc, "Yeşil tamamlanan sınırı, sarı kısmi kabulü, gri henüz başlamayan promotion adımını gösterir.")
    flow = [
        ("TAMAM", "EXCHANGE / Binance Futures Demo"),
        ("TAMAM", "COLLECTOR - korunmuş read-only veri çekirdeği"),
        ("KISMI", "DATA QUALITY + EVENT CLOCK + BACKPRESSURE"),
        ("KISMI", "NORMALIZATION + DETERMINISTIC REPLAY"),
        ("KISMI", "MINIMAL FEATURE DAG"),
        ("KISMI", "MARKET CONTEXT v0 - direction / trendiness / volatility"),
        ("KISMI", "TREND_PULLBACK_V0 - BTC/ETH/SOL, LONG/SHORT, 1h/15m/5m"),
        ("KISMI", "CANONICAL SETUP LIFECYCLE + ARMED REFRESH"),
        ("TAMAM", "MINIMAL RISK + ATOMIC HARD RESERVATION CONTRACT"),
        ("TAMAM", "IMMUTABLE TRADE INTENT"),
        ("SINIR", "ALPHA / EXECUTION BORDER"),
        ("TAMAM", "FAST FINAL RISK GUARD"),
        ("TAMAM", "V4 ENTRY POLICY + DEMO SUBMIT / ACK"),
        ("KISMI", "ORDER / FILL STATE - 5 ACK, 0 doğal fill"),
        ("KISMI", "EXCHANGE PROTECTION + V4 LIFECYCLE + TRAILING - izole test PASS"),
        ("BEKLIYOR", "NEW-RUNTIME ANALYTICS + RESEARCH PROMOTION GATE"),
        ("BEKLIYOR", "SMALL LIVE"),
    ]
    ft = doc.add_table(rows=0, cols=2)
    for status, layer in flow:
        row = ft.add_row()
        if status == "SINIR":
            fill, color = RED, RED_TEXT
        else:
            fill, color = status_style(status)
        set_cell_shading(row.cells[0], fill)
        set_cell_text(row.cells[0], status, size=8, bold=True, color=color, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_text(row.cells[1], layer, size=9.2, bold=status in {"SINIR", "TAMAM"}, color=NAVY)
    set_table_geometry(ft, [1500, 7860])
    mark_header_row(ft)
    add_callout(
        doc,
        "PARALEL OMURGA - KISMİ",
        "Journal, recovery-first lookup, single-writer, protection safety ve chaos testleri mevcut. "
        "Graceful draining, tam startup warmup/safety modları ve schema migration acceptance henüz kapanmadı.",
        fill=LIGHT_BLUE,
        accent=BLUE,
    )

    doc.add_page_break()
    add_heading(doc, "3. Faz bazlı ilerleme matrisi", 1)
    phases = [
        ("0", "Freeze & Inventory", "TAMAM", "Collector, V4, legacy ve runtime sınırları kayıtlı.", "Final parity kontrolü."),
        ("1", "Backup & Clean Boundary", "TAMAM", "Legacy alpha/report archive-disable ve restore kayıtları.", "Tek final checksum manifesti."),
        ("2", "Contracts + Data Clock", "TAMAM", "Typed schema/model ve compatibility test iskeleti.", "Final schema compatibility raporu."),
        ("3", "Normalization + Replay + Backpressure", "KISMI", "CLOSED/LIVE_PARTIAL, stale/deadline ve deterministic digest testleri.", "Canlı queue/gap/resync ve tam MTF replay parity."),
        ("4", "Pilot Minimal Features", "KISMI", "EMA slope, ATR, pullback, structure, reclaim, momentum, volume.", "Canlı kullanım + provenance/coherence matrisi."),
        ("5", "Context v0", "KISMI", "Direction, trendiness ve volatility state.", "Transition/range/shock gate ve ablation."),
        ("6", "TREND_PULLBACK_V0", "KISMI", "Tek strateji, 3 sembol, LONG/SHORT, 1h/15m/5m reason-code yolu.", "State coverage, ARMED refresh/expiry, replay parity."),
        ("7", "Minimal Risk + Reservation", "TAMAM", "1 active/1 working, reservation, liquidation ve 10/20x policy.", "Doğal partial-fill accounting kanıtı."),
        ("8", "Durable Foundations", "KISMI", "Fsync journal, recovery lookup, single-writer, deterministic identity.", "Draining, startup warmup, safety ve migration acceptance."),
        ("9", "V4 Adapter + Final Guard", "TAMAM", "V4-owned entry policy; 5 doğal Demo submit ACK.", "Fill sonrası zincir Faz 13 ile kapanacak."),
        ("10", "Exit Interface", "KISMI", "V4 trailing/profit-lock ve post-fill handoff testleri.", "Fixed/hybrid ablation ve doğal terminal close."),
        ("11", "Analytics", "BEKLIYOR", "Runtime event/journal telemetry mevcut.", "Cost, latency, fill/no-fill, MFE/MAE ve markout."),
        ("12", "Promotion Gate", "BEKLIYOR", "Gate kuralları v1.2'de donmuş durumda.", "PIT dataset, WF/OOS, >=200 trigger, >=100 fill, expectancy/CI."),
        ("13", "E2E + Chaos", "KISMI", "87/87 Pilot; 4/4 post-fill; 12-boundary chaos matrisi.", "Doğal fill-SL-lifecycle-trailing-close kanıtı."),
        ("14", "Small Live", "BEKLIYOR", "Yalnız Binance Demo aktif.", "Alpha gate + E2E PASS + pinned release."),
        ("15", "Controlled Expansion", "BEKLIYOR", "İkinci strategy/ranking bilinçli olarak yok.", "Ayrı ADR ve regression/chaos PASS."),
    ]
    pt = doc.add_table(rows=1, cols=5)
    headers = ["Faz", "Bölüm", "Durum", "Kanıtlanan", "Kalan kabul ölçütü"]
    widths = [520, 1960, 1120, 2880, 2880]
    for i, h in enumerate(headers):
        set_cell_shading(pt.cell(0, i), NAVY)
        set_cell_text(pt.cell(0, i), h, size=8.2, bold=True, color=WHITE, align=WD_ALIGN_PARAGRAPH.CENTER)
    for phase, name, status, proof, remaining in phases:
        row = pt.add_row()
        set_cell_text(row.cells[0], phase, size=8.2, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_text(row.cells[1], name, size=8.2, bold=True, color=NAVY)
        fill, color = status_style(status)
        set_cell_shading(row.cells[2], fill)
        set_cell_text(row.cells[2], status, size=7.8, bold=True, color=color, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_text(row.cells[3], proof, size=7.8)
        set_cell_text(row.cells[4], remaining, size=7.8)
    set_table_geometry(pt, widths)
    for row in pt.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    mark_header_row(pt)

    add_heading(doc, "4. Onaylı istisna", 1)
    add_callout(
        doc,
        "ADR-038 - DEMO EXECUTE-FIRST",
        "v1.2 shadow-first/live-submit-off varsayar. Kullanıcı Binance Futures Demo ortamını gerçek para riski "
        "olmayan execution testi olarak kabul ederek Demo execute-first yolunu açıkça onayladı. Bu istisna "
        "replay determinism, recovery, protection, analytics veya promotion kriterlerini kaldırmaz.",
        fill=RED,
        accent=RED_TEXT,
    )

    add_heading(doc, "5. Canlı durum fotoğrafı", 1)
    live = [
        ("Pilot runtime", "Timer active/waiting; son service SUCCESS, exit 0"),
        ("Collector", "Connected; 93 sembol; 372 stream; veri yaşı 1.643 saniye"),
        ("Demo hesap", "0 açık pozisyon; 0 açık emir; ONE_WAY"),
        ("BTCUSDT", "ISOLATED 10x; execute eligible; WATCHING / pullback_too_shallow"),
        ("ETHUSDT", "ISOLATED 20x; execute eligible; ARMED / trigger_body_below_minimum"),
        ("SOLUSDT", "ISOLATED 10x; execute eligible; ARMED / trigger_body_below_minimum"),
        ("Dispatch", "NO_ARMABLE_PLAN - eşikleri geçen yeni plan yok"),
        ("Execution journal", "5 submit acknowledged; doğal fill event 0"),
    ]
    lt = doc.add_table(rows=0, cols=2)
    for i, (label, value) in enumerate(live):
        row = lt.add_row()
        set_cell_shading(row.cells[0], LIGHT_GRAY if i % 2 == 0 else LIGHT_BLUE)
        set_cell_text(row.cells[0], label, size=9, bold=True, color=NAVY)
        set_cell_text(row.cells[1], value, size=9)
    set_table_geometry(lt, [2100, 7260])
    mark_header_row(lt)

    add_heading(doc, "6. Kesin devam sırası", 1)
    steps = [
        ("1", "Alpha Parity Paketi", "Faz 3-6 için frozen input manifesti; aynı veriden aynı feature, context, setup state ve TradeIntent replay kanıtı."),
        ("2", "Analytics v0", "Yalnız yeni runtime eventlerinden trigger, reject, submit, fill/no-fill, latency, slippage/markout ve MFE/MAE."),
        ("3", "Promotion run", "Point-in-time BTC/ETH/SOL dataset; purged walk-forward, OOS ve execution-aware replay; sample gate önceden freeze."),
        ("4", "Doğal Demo E2E", "Threshold gevşetmeden doğal fill yakala; fill -> SL -> lifecycle -> trailing -> terminal close zincirini kapat."),
        ("5", "Promotion kararı", "Tüm kapılar geçmeden small-live veya ikinci strateji/ranking açma."),
    ]
    st = doc.add_table(rows=0, cols=3)
    for number, name, detail in steps:
        row = st.add_row()
        set_cell_shading(row.cells[0], BLUE)
        set_cell_text(row.cells[0], number, size=11, bold=True, color=WHITE, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_text(row.cells[1], name, size=9.2, bold=True, color=NAVY)
        set_cell_text(row.cells[2], detail, size=9)
    set_table_geometry(st, [650, 2250, 6460])
    mark_header_row(st)

    add_heading(doc, "7. Sonuç", 1)
    add_body(
        doc,
        "Kurulumun execution ve safety omurgası ileri seviyededir. Alpha ve ekonomik promotion omurgası "
        "tamamlanmamıştır. Bir sonraki aktif çalışma Faz 3-6 Alpha Parity Paketi olmalıdır. Mimari dışı yeni "
        "strateji, ranking veya small-live açılımı kullanıcı onayı ve ayrı ADR olmadan yapılmayacaktır.",
    )
    add_callout(
        doc,
        "BİR SONRAKİ KONTROL NOKTASI",
        "Aynı frozen market inputundan aynı FeatureSnapshot, MarketContext, setup transition dizisi ve TradeIntent "
        "üretilmesi; fark varsa fail-closed parity raporu.",
        fill=GREEN,
        accent=GREEN_TEXT,
    )

    props = doc.core_properties
    props.title = "Trading Mimari İlerleme Haritası v1.2"
    props.subject = "Pilot Runtime v0 kurulum durumu ve kalan kabul kapıları"
    props.author = "OpenAI Codex"
    props.keywords = "trading, architecture, v1.2, pilot runtime, progress"
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build()
