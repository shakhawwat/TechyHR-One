from app.services.draft_validation import DraftValidator


def test_validator_removes_signature_placeholder() -> None:
    result = DraftValidator().validate(
        (
            "Thank you for contacting us.\n\n"
            "Please provide your tracking number.\n\n"
            "Best regards,\n"
            "[Your Name]"
        )
    )

    assert result.is_valid is True
    assert "[Your Name]" not in result.content
    assert "Best regards" not in result.content


def test_validator_rejects_internal_information() -> None:
    result = DraftValidator().validate(
        (
            "Your risk level is high and approval "
            "is required."
        )
    )

    assert result.is_valid is False
    assert result.violations


def test_validator_rejects_unsupported_action() -> None:
    result = DraftValidator().validate(
        "A replacement has been sent."
    )

    assert result.is_valid is False
    assert result.violations


def test_validator_removes_support_team_placeholder() -> None:
    result = DraftValidator().validate(
        (
            "Thank you for contacting support.\n\n"
            "Please provide your tracking number.\n\n"
            "Best regards,\n"
            "[Your Support Team]"
        )
    )

    assert result.is_valid is True
    assert "[Your Support Team]" not in result.content
    assert "Best regards" not in result.content


def test_rejects_carrier_scan_claim_without_evidence() -> None:
    from app.services.draft_validation import DraftEvidence

    result = DraftValidator().validate(
        (
            "The latest carrier scan shows that "
            "your package is delayed."
        ),
        evidence=DraftEvidence(
            has_verified_order=True,
            has_tracking_number=True,
            has_carrier_scan=False,
        ),
    )

    assert result.is_valid is False
    assert (
        "unsupported_carrier_scan_claim"
        in result.violations
    )


def test_allows_carrier_scan_claim_with_evidence() -> None:
    from app.services.draft_validation import DraftEvidence

    result = DraftValidator().validate(
        "The latest carrier scan shows a delay.",
        evidence=DraftEvidence(
            has_verified_order=True,
            has_tracking_number=True,
            has_carrier_scan=True,
        ),
    )

    assert result.is_valid is True


def test_rejects_order_check_claim_without_order() -> None:
    result = DraftValidator().validate(
        "According to our records, your order is shipped."
    )

    assert result.is_valid is False
    assert (
        "unsupported_order_evidence_claim"
        in result.violations
    )


def test_allows_verified_order_status() -> None:
    from app.services.draft_validation import DraftEvidence

    result = DraftValidator().validate(
        (
            "According to our records, order "
            "SO-TERM-1001 is shipped."
        ),
        evidence=DraftEvidence(
            has_verified_order=True,
        ),
    )

    assert result.is_valid is True


def test_rejects_delivery_estimate_without_evidence() -> None:
    from app.services.draft_validation import DraftEvidence

    result = DraftValidator().validate(
        "Your package should arrive within two days.",
        evidence=DraftEvidence(
            has_verified_order=True,
            has_delivery_estimate=False,
        ),
    )

    assert result.is_valid is False
    assert (
        "unsupported_delivery_estimate_claim"
        in result.violations
    )


def test_removes_carrier_phone_placeholder() -> None:
    result = DraftValidator().validate(
        (
            "Please contact "
            "[carrier customer service number] "
            "for additional information."
        )
    )

    assert (
        "[carrier customer service number]"
        not in result.content
    )


def test_rejects_denial_when_carrier_scan_exists() -> None:
    from app.services.draft_validation import DraftEvidence

    result = DraftValidator().validate(
        "We cannot find any updates on your package.",
        evidence=DraftEvidence(
            has_verified_order=True,
            has_tracking_number=True,
            has_carrier_scan=True,
        ),
    )

    assert result.is_valid is False
    assert (
        "contradicts_available_carrier_scan"
        in result.violations
    )


def test_rejects_unexecuted_shipping_partner_action() -> None:
    result = DraftValidator().validate(
        (
            "Our next step is to verify the tracking "
            "information with our shipping partners."
        )
    )

    assert result.is_valid is False
    assert any(
        violation.startswith("unsupported_action:")
        for violation in result.violations
    )


def test_rejects_unexecuted_investigation_claim() -> None:
    result = DraftValidator().validate(
        "We are investigating your missing shipment."
    )

    assert result.is_valid is False
    assert any(
        violation.startswith("unsupported_action:")
        for violation in result.violations
    )


def test_rejects_unexecuted_cancellation_claim() -> None:
    result = DraftValidator().validate(
        "We have cancelled your order."
    )

    assert result.is_valid is False
    assert (
        "unsupported_cancellation_execution_claim"
        in result.violations
    )


def test_rejects_unexecuted_return_replacement_claim() -> None:
    result = DraftValidator().validate(
        "We have processed your return."
    )

    assert result.is_valid is False
    assert (
        "unsupported_return_replacement_execution_claim"
        in result.violations
    )


def test_rejects_payment_reversal_claim() -> None:
    result = DraftValidator().validate(
        "We have reversed the charge on your card."
    )

    assert result.is_valid is False
    assert (
        "unsupported_payment_reversal_claim"
        in result.violations
    )


def test_rejects_sensitive_payment_credential_request() -> None:
    result = DraftValidator().validate(
        "Please share your full card number and CVV."
    )

    assert result.is_valid is False
    assert (
        "unsupported_payment_credential_request"
        in result.violations
    )


def test_rejects_unconfigured_monitoring_promise() -> None:
    result = DraftValidator().validate(
        (
            "We will continue to monitor the shipment "
            "and provide updates."
        )
    )

    assert result.is_valid is False
    assert any(
        violation.startswith("unsupported_action:")
        for violation in result.violations
    )
