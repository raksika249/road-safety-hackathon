from pathlib import Path

import yaml

CONTRACT_PATH = (
    Path(__file__).resolve().parents[3]
    / "specs"
    / "001-helmet-compliance-assessment"
    / "contracts"
    / "openapi.yaml"
)


def test_submission_contract_requires_two_images_and_versioned_acknowledgment() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    operation = contract["paths"]["/assessments"]["post"]
    request_schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]

    assert set(request_schema["required"]) == {
        "front_image",
        "side_image",
        "external_inference_acknowledged",
        "external_inference_disclosure_version",
    }
    assert request_schema["properties"]["external_inference_acknowledged"]["enum"] == [True]
    assert request_schema["properties"]["external_inference_disclosure_version"]["maxLength"] == 64
    assert "external_inference_acknowledged_at" not in request_schema["properties"]


def test_submission_contract_defines_states_and_safe_error_envelopes() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    schemas = contract["components"]["schemas"]

    assert schemas["AssessmentState"]["enum"] == ["Correct", "Incorrect", "Unable to Verify"]
    assert set(schemas["Error"]["required"]) == {"code", "message", "request_id"}
    assert "429" in contract["paths"]["/assessments"]["post"]["responses"]
    assert "503" in contract["paths"]["/assessments"]["post"]["responses"]


def test_public_configuration_contract_exposes_only_disclosure_and_mode() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    operation = contract["paths"]["/configuration"]["get"]
    schema = contract["components"]["schemas"]["AssessmentConfiguration"]

    assert operation["security"] == []
    assert set(schema["required"]) == {"inference_mode", "disclosure_version"}
    assert schema["properties"]["inference_mode"]["enum"] == ["mock", "hosted"]
    assert "api_key" not in schema["properties"]


def test_assessment_response_identifies_the_inference_mode() -> None:
    contract = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    schema = contract["components"]["schemas"]["Assessment"]

    assert "inference_mode" in schema["required"]
    assert schema["properties"]["inference_mode"]["enum"] == ["mock", "hosted"]
