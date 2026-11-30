import pytest

from app.core.exceptions import BusinessRuleError
from app.services.company_domain import normalize_company_website


def test_company_url_normalization_accepts_domain() -> None:
    normalized = normalize_company_website("Example.COM")

    assert normalized.canonical_url == "https://example.com"
    assert normalized.domain == "example.com"


def test_company_url_normalization_accepts_https_url() -> None:
    normalized = normalize_company_website("https://www.example.com/support")

    assert normalized.canonical_url == "https://example.com"
    assert normalized.domain == "example.com"


@pytest.mark.parametrize(
    "website",
    [
        "localhost",
        "http://localhost:8000",
        "https://192.168.1.10",
        "https://10.0.0.4",
        "not_a_domain",
        "https://example",
        "ftp://example.com",
    ],
)
def test_invalid_company_url_is_rejected(website: str) -> None:
    with pytest.raises(BusinessRuleError):
        normalize_company_website(website)
