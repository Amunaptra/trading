from pathlib import Path


UI_ROOT = Path(__file__).resolve().parents[1] / "ui"


def test_operator_surface_puts_live_risk_before_technical_detail() -> None:
    template = (UI_ROOT / "templates" / "index.html").read_text(encoding="utf-8")

    assert template.index('id="positions"') < template.index('id="successor"')
    assert template.index('id="orders"') < template.index('id="successor"')
    assert template.index('id="closed"') < template.index('id="successor"')
    assert 'id="cpc"' not in template
    assert 'id="operatorHeadline"' in template
    assert 'id="operatorSummary"' in template


def test_operator_tables_have_bounded_human_readable_columns() -> None:
    template = (UI_ROOT / "templates" / "index.html").read_text(encoding="utf-8")

    positions_head = template.split('class="positions-table"', 1)[1].split("</thead>", 1)[0]
    orders_head = template.split('class="orders-table"', 1)[1].split("</thead>", 1)[0]
    closed_head = template.split('class="closed-table"', 1)[1].split("</thead>", 1)[0]
    assert positions_head.count("<th>") == 9
    assert orders_head.count("<th>") == 7
    assert closed_head.count("<th>") == 8


def test_technical_surfaces_use_progressive_disclosure() -> None:
    template = (UI_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    script = (UI_ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "Kaynaklar ve ölçüm teşhisi" in template
    assert "Eleme nedenleri" in template
    assert 'setInterval(refreshCpc, 5000)' not in script
    assert '<details class="panel research-panel" id="research" hidden' in template
    assert '<a href="#research">' not in template
    assert 'PROTECTED_OPEN: "Korumalı Açık"' in script
    assert 'STOP_MARKET: "Stop"' in script
    assert 'long: "Long", short: "Short"' in script
    assert "setInterval(refreshResearch, 15000)" not in script
