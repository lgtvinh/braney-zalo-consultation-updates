import base64
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "update-feed.schema.json"
FEED_PATH = ROOT / "feed" / "latest.json"
EMPTY_FIXTURE_PATH = ROOT / "tests" / "fixtures" / "empty-feed.json"


def load_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def validate_rollover_chain(document):
    bundle = document["key_rollover"]
    if bundle is None:
        return

    previous_new_key_id = None
    previous_activation = 0
    for certificate in bundle["chain"]:
        payload = certificate["payload"]
        if certificate["signature"]["key_id"] != payload["old_key_id"]:
            raise ValueError("Rollover certificate must be signed by its old_key_id")
        if previous_new_key_id is not None and payload["old_key_id"] != previous_new_key_id:
            raise ValueError("Rollover chain must link each new_key_id to the next old_key_id")
        if payload["activate_at_sequence"] <= previous_activation:
            raise ValueError("Rollover activation sequences must increase")
        previous_new_key_id = payload["new_key_id"]
        previous_activation = payload["activate_at_sequence"]


def validate_signer_bindings(document):
    revocations = document["revocations"]
    if revocations is not None and revocations["signature"]["key_id"] != document["signature"]["key_id"]:
        raise ValueError("Revocation snapshot must use the feed signing key")
    validate_rollover_chain(document)


def validate_signature_encodings(document):
    signatures = [document["signature"]]
    if document["revocations"] is not None:
        signatures.append(document["revocations"]["signature"])
    if document["key_rollover"] is not None:
        signatures.extend(
            certificate["signature"]
            for certificate in document["key_rollover"]["chain"]
        )

    for signature in signatures:
        value = signature["value"]
        try:
            decoded = base64.b64decode(value, validate=True)
        except ValueError as error:
            raise ValueError("Signature must use strict standard Base64") from error
        if base64.b64encode(decoded).decode("ascii") != value:
            raise ValueError("Signature must use canonical padded standard Base64")


class FeedSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load_json(SCHEMA_PATH)
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema, format_checker=FormatChecker())
        cls.feed = load_json(EMPTY_FIXTURE_PATH)

    def test_published_feed_matches_contract(self):
        document = load_json(FEED_PATH)
        self.validator.validate(document)
        validate_signature_encodings(document)
        validate_signer_bindings(document)

    def test_empty_feed_matches_schema(self):
        self.validator.validate(self.feed)
        validate_signature_encodings(self.feed)
        validate_signer_bindings(self.feed)
        self.assertIsNone(self.feed["release"])
        self.assertIsNone(self.feed["revocations"])
        self.assertIsNone(self.feed["key_rollover"])

    def test_rejects_non_positive_sequence(self):
        document = json.loads(json.dumps(self.feed))
        document["sequence"] = 0
        self.assertFalse(self.validator.is_valid(document))

    def test_rejects_invalid_signature_base64(self):
        document = json.loads(json.dumps(self.feed))
        document["signature"]["value"] = "not-base64!"
        self.assertFalse(self.validator.is_valid(document))

    def test_rejects_noncanonical_base64_padding_bits(self):
        document = json.loads(json.dumps(self.feed))
        document["signature"]["value"] = "AB=="
        self.validator.validate(document)
        with self.assertRaisesRegex(ValueError, "canonical padded"):
            validate_signature_encodings(document)

    def test_rejects_invalid_package_digest(self):
        document = json.loads(json.dumps(self.feed))
        document["release"] = {
            "version": "1.0.0",
            "released_at": "2026-12-09T08:30:00Z",
            "package_url": "https://example.invalid/plugin.zip",
            "package_sha256": "not-a-digest",
            "release_notes_url": "https://example.invalid/releases/1.0.0",
        }
        self.assertFalse(self.validator.is_valid(document))

    def test_rejects_invalid_revocation_id(self):
        document = json.loads(json.dumps(self.feed))
        document["revocations"] = {
            "payload": {
                "schema_version": 1,
                "sequence": 1,
                "issued_at": "2026-12-09T08:30:00Z",
                "revoked_ids": ["customer.example.com"],
            },
            "signature": {
                "key_id": self.feed["signature"]["key_id"],
                "algorithm": "RSASSA-PKCS1-v1_5-SHA256",
                "encoding": "base64",
                "value": "AA==",
            },
        }
        self.assertFalse(self.validator.is_valid(document))

    def test_rejects_revocation_signed_by_different_key(self):
        document = json.loads(json.dumps(self.feed))
        document["revocations"] = {
            "payload": {
                "schema_version": 1,
                "sequence": 1,
                "issued_at": "2026-12-09T08:20:00Z",
                "revoked_ids": [],
            },
            "signature": {
                "key_id": "sha256:" + "1" * 64,
                "algorithm": "RSASSA-PKCS1-v1_5-SHA256",
                "encoding": "base64",
                "value": "AA==",
            },
        }
        self.validator.validate(document)
        with self.assertRaisesRegex(ValueError, "feed signing key"):
            validate_signer_bindings(document)

    def test_rejects_discontinuous_rollover_chain(self):
        first_key = "sha256:" + "1" * 64
        second_key = "sha256:" + "2" * 64
        third_key = "sha256:" + "3" * 64
        public_key = "-----BEGIN PUBLIC KEY-----\n" + ("A" * 80) + "\n-----END PUBLIC KEY-----\n"

        def certificate(old_key_id, new_key_id, activation):
            return {
                "payload": {
                    "schema_version": 1,
                    "issued_at": "2026-12-09T08:30:00Z",
                    "old_key_id": old_key_id,
                    "new_key_id": new_key_id,
                    "new_public_key_pem": public_key,
                    "activate_at_sequence": activation,
                },
                "signature": {
                    "key_id": old_key_id,
                    "algorithm": "RSASSA-PKCS1-v1_5-SHA256",
                    "encoding": "base64",
                    "value": "AA==",
                },
            }

        document = json.loads(json.dumps(self.feed))
        document["key_rollover"] = {
            "chain": [
                certificate(first_key, second_key, 2),
                certificate(third_key, first_key, 3),
            ]
        }
        self.validator.validate(document)
        with self.assertRaisesRegex(ValueError, "must link"):
            validate_signer_bindings(document)


if __name__ == "__main__":
    unittest.main()
