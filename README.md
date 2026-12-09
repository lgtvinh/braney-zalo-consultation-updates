# Braney Zalo client update feed

This public repository distributes public plugin release ZIPs and signed update metadata at [`feed/latest.json`](feed/latest.json). The committed feed is an empty schema fixture, not a production feed: its example key ID is not trusted and its `AA==` signature is deliberately invalid.

GitHub and HTTPS are transport only. Clients must verify signatures against locally trusted public keys, reject rollback, and verify each downloaded ZIP's SHA-256 before considering an update. Update eligibility and installation decisions are enforced locally by the plugin. Offline clients learn about releases and revocations only after reconnecting or installing a new package; revocation is never instantaneous while offline.

## Feed contract

The top-level JSON object has exactly `schema_version`, `sequence`, `issued_at`, `release`, `revocations`, `key_rollover`, and `signature`. Validate its shape with [`schemas/update-feed.schema.json`](schemas/update-feed.schema.json). The schema-valid sample at [`feed/latest.json`](feed/latest.json) contains no release, revocations, or rollover data and is not cryptographically valid.

| Field | Meaning |
| --- | --- |
| `schema_version` | Feed schema version, currently `1` |
| `sequence` | Positive integer incremented for every published feed change |
| `issued_at` | UTC RFC 3339 timestamp ending in `Z` |
| `release` | `null` or current release metadata |
| `revocations` | `null` or a separately signed complete snapshot |
| `key_rollover` | `null` or a cumulative ordered chain of signed key transitions |
| `signature` | Signature metadata: `key_id`, `algorithm`, `encoding`, `value` |

Release metadata has `version`, `released_at`, HTTPS `package_url`, lowercase 64-character hexadecimal `package_sha256`, and HTTPS `release_notes_url`. Clients calculate SHA-256 locally and compare it before installation.

The outer signature covers the RFC 8785 JSON Canonicalization Scheme (JCS) UTF-8 bytes of the complete top-level object with only `signature` omitted; use no BOM. Nested signed envelopes have `{ "payload": ..., "signature": ... }` and each signature covers the JCS UTF-8 bytes of that envelope's `payload`. Use RSA PKCS#1 v1.5 with SHA-256 (`RSASSA-PKCS1-v1_5-SHA256`) and strict, padded standard Base64. Each signature's `key_id` is `sha256:` followed by the lowercase hexadecimal SHA-256 of that signer's DER SubjectPublicKeyInfo (SPKI). Clients must check that the ID matches the trusted key's SPKI digest and verify the signature with that key.

`revocations.payload` is a complete snapshot, not a delta. It contains `schema_version`, its own positive `sequence`, UTC `issued_at`, and `revoked_ids`; its envelope must be signed by the same key as the feed. IDs are opaque UUIDv4 identifiers already assigned by the license manager. Publish only those IDs—never license tokens, token hashes, domains, customer labels, ledger fields, or per-client records. A client maps IDs to local license state.

`key_rollover` is `null` or `{ "chain": [ ... ] }`, an ordered cumulative chain of `{ "payload": ..., "signature": ... }` certificates retained from the oldest supported pinned key. Each certificate payload contains `schema_version`, `issued_at`, `old_key_id`, `new_key_id`, `new_public_key_pem` (SPKI `BEGIN PUBLIC KEY` PEM), and `activate_at_sequence`. Each certificate must be signed by its `old_key_id`; `new_key_id` must equal the SHA-256 SPKI fingerprint of `new_public_key_pem`; each next certificate's `old_key_id` must equal the prior certificate's `new_key_id`. A client starts with its locally pinned key and verifies each hop before trusting the next. The feed carrying a transition remains signed by the old key. `activate_at_sequence` is the first feed sequence the new key may sign; normally set it to the rollover feed's sequence plus one. Retain the complete chain so clients offline over multiple rotations can bootstrap to the current signer.

Clients persist the highest accepted feed sequence and reject a lower sequence. The same sequence is an idempotent no-op only when the canonical feed payload is identical; a different payload at the same sequence is rejected. Verify signatures and sequence before acting on metadata. JSON Schema validation does not establish authenticity or verify cryptographic signatures.

## Operator publishing procedure

1. Build a release ZIP containing only public plugin files. Inspect it for credentials, configuration, customer data, and private material.
2. Publish the ZIP and release notes at stable HTTPS URLs. Calculate the ZIP's SHA-256 and place the lowercase hex digest in `release.package_sha256`.
3. Edit `feed/latest.json`: set the next strictly increasing sequence, UTC timestamp, release metadata, and any signed revocation snapshot or rollover chain needed. Increment the feed sequence for every change, including revocation-only and rollover-only updates.
4. Canonicalize the complete top-level object excluding `signature` with an RFC 8785 implementation. Sign those bytes locally with the active RSA private key using RSA PKCS#1 v1.5/SHA-256. Do not put the private key in this repository, GitHub Actions, a GitHub secret, or the release ZIP. Set the matching SPKI SHA-256 key ID, `algorithm`, `encoding`, and padded Base64 signature value.
5. Verify the signature locally with the corresponding public key, validate the JSON against the schema, and run `python -m unittest discover -s tests -p "validate_*.py" -v`. CI performs structural/schema checks only; it cannot verify a production signature without a trusted production key.
6. Publish the signed feed and ZIP manually through the normal reviewed repository/release process. The workflow is read-only and does not publish artifacts.

Never put an RSA private key into GitHub Actions secrets as part of this setup. Automated signing or deployment would require a separate security review and deliberately configured protected environment; none is implemented here.

## Validation

The GitHub Actions workflow runs on pushes, pull requests, and manual dispatch with only `contents: read`. It validates the schema and safe empty sample, then checks invalid sequence, digest, revocation-ID, and rollover-chain cases. It does not publish files or claim that a schema-valid document has a valid signature.
