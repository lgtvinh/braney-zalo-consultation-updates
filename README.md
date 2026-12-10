# Braney Zalo client update feed

This public repository distributes public plugin release ZIPs and signed update metadata at [`feed/latest.json`](feed/latest.json). The live feed is generated and signed by the BRANEY Zalo manager. The empty test fixture is stored separately under `tests/fixtures`.

GitHub and HTTPS are transport only. Clients must verify signatures against locally trusted public keys, reject rollback, and verify each downloaded ZIP's SHA-256 before considering an update. Update eligibility and installation decisions are enforced locally by the plugin. Offline clients learn about releases and revocations only after reconnecting or installing a new package; revocation is never instantaneous while offline.

## Feed contract

The top-level JSON object has exactly `schema_version`, `sequence`, `issued_at`, `release`, `revocations`, `key_rollover`, and `signature`. Validate its shape with [`schemas/update-feed.schema.json`](schemas/update-feed.schema.json). The [empty JSON fixture](tests/fixtures/empty-feed.json) uses a dummy signature and is for structural tests only.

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

1. Build and verify the public client ZIP.
2. Upload the ZIP to the GitHub Release for the matching tag, such as `v1.0.0`.
3. Record the ZIP URL and SHA-256 in the manager. Use the manager to sign and publish the feed to `feed/latest.json`. Keep the signing key in the manager.
4. Check the **Validate update feed** run for the publishing commit. Fix any issues in the manager or release and publish the corrected feed through the manager.

## Validation

**Validate update feed** runs on pushes, pull requests, and manual dispatch with `contents: read`. It checks the live feed against the schema, signer IDs and Base64 format, and tests an empty fixture separately. On the main branch, outside pull requests, it also downloads the ZIP from this repository's public release and compares its SHA-256 with the feed. External package URLs are reported and skipped by the download check.

The workflow reports errors after publication. The manager publishes the feed and clients verify its cryptographic signature and the downloaded ZIP before applying an update.
