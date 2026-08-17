from app.legal import data_deletion_html, privacy_html, terms_html


def test_legal_pages_include_contact_and_expected_content() -> None:
    email = "owner@example.com"

    privacy = privacy_html(email)
    terms = terms_html(email)
    deletion = data_deletion_html(email)

    assert "Privacy Policy" in privacy
    assert "OpenAI" in privacy
    assert "Terms of Service" in terms
    assert "/delete-data" in deletion
    assert email in privacy
    assert email in terms
    assert email in deletion
