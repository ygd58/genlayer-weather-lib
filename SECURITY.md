# SECURITY.md — API Key Security Guide

## Core Principle

API keys are **never** stored on-chain or included in transaction calldata.
They are resolved ephemerally inside each validator's sandboxed execution,
used to fetch data, then discarded.

## Off-Chain Secrets Backends

### Option 1: Self-hosted JSON endpoint (simplest)

Host a small HTTPS server that returns your keys as JSON:

    { "owm_key": "abc123", "wapi_key": "xyz789" }

Protect the endpoint with IP allowlisting to GenLayer validator IPs.

### Option 2: HashiCorp Vault (recommended for production)

    vault kv put secret/weather owm_key=abc123 wapi_key=xyz789

Expose the KV v2 read endpoint:

    https://vault.example.com/v1/secret/data/weather

SecureApiKeyManager understands the Vault KV v2 response shape automatically.

### Option 3: AWS Secrets Manager (via public HTTPS proxy)

Create a thin Lambda function that reads from Secrets Manager and returns:

    { "SecretString": "{\"owm_key\":\"abc123\"}" }

SecureApiKeyManager parses this shape automatically.

### Option 4: Dev proxy (local development only)

See README.md Quick Start section 3.

## What is Safe to Store On-Chain

SAFE:
- Resolver URLs (e.g. https://vault.example.com/v1/secret/data/weather)
- Secret names (e.g. "openweathermap_key")
- ACL addresses

NOT SAFE (never store):
- Actual API key values
- Passwords or tokens
- Private keys

## Threat Model

| Threat | Mitigation |
|---|---|
| Key leak via tx calldata | Keys never passed as tx arguments |
| Key leak via storage | Keys never written to contract state |
| Unauthorised reads | ACL enforced in SecureApiKeyManager |
| MITM on secrets endpoint | HTTPS required; use cert pinning if needed |
| Replay of old keys | Rotate keys on secrets server; contract fetches fresh each call |
