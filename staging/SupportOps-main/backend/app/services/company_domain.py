from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.exceptions import BusinessRuleError


_DOMAIN_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


@dataclass(frozen=True)
class NormalizedCompanyDomain:
    canonical_url: str
    domain: str


def normalize_company_website(value: str) -> NormalizedCompanyDomain:
    raw = " ".join(value.strip().split())
    if not raw:
        raise BusinessRuleError("Company website is required.")

    candidate = raw
    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise BusinessRuleError("Company website must use http or https.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise BusinessRuleError("Company website must include a valid domain.")

    domain = _canonical_domain(hostname)
    canonical_url = f"https://{domain}"
    return NormalizedCompanyDomain(
        canonical_url=canonical_url,
        domain=domain,
    )


def _canonical_domain(hostname: str) -> str:
    if hostname in {"localhost", "localhost.localdomain"}:
        raise BusinessRuleError("Company website cannot use localhost.")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise BusinessRuleError(
                "Company website cannot use localhost or a private IP address."
            )
        return str(ip)

    if hostname.startswith("www."):
        hostname = hostname[4:]

    labels = hostname.split(".")
    if len(labels) < 2:
        raise BusinessRuleError("Company website must use a public domain.")

    if any(not _DOMAIN_LABEL.fullmatch(label) for label in labels):
        raise BusinessRuleError("Company website domain format is invalid.")

    top_level = labels[-1]
    if len(top_level) < 2 or top_level.isdigit():
        raise BusinessRuleError("Company website domain format is invalid.")

    return hostname
