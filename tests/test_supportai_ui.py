from frontend import supportai_ui


def test_page_header_escapes_dynamic_content(monkeypatch):
    rendered = []
    monkeypatch.setattr(
        supportai_ui.st,
        "markdown",
        lambda content, **kwargs: rendered.append(content),
    )

    supportai_ui.render_page_header("<Workspace>", "Operations & support")

    assert "&lt;Workspace&gt;" in rendered[0]
    assert "Operations &amp; support" in rendered[0]
    assert "<Workspace>" not in rendered[0]


def test_branding_uses_local_robotic_cat_without_remote_font_dependency():
    assert 'aria-label="SupportAI robotic cat"' in supportai_ui.MASCOT
    assert "SupportAI" in supportai_ui.MASCOT
    assert "fonts.googleapis.com" not in supportai_ui.STYLE
