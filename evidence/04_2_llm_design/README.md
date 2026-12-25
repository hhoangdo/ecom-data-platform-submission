# EDAI2 Evidence Bundle

Historical EDAI2 trial evidence (Topics 22–32) at deployment revision
`4f36cb1d770586fb51bdc065ac9dce0d88b24420`.

## Historical review and limits

- The original image review recorded **24 pass / 10 missing / 0 pending / 0 fail / 34 total**. T27 recorded 16 of 16 captures. Missing images were documented for T22 (2), T26 (2), T28 (2) and T29 (4). The counts describe the historical image review.
- Historical retrieval used an explicitly noncanonical [17-chunk smoke index](rag/t27_smoke_index.json) for [one query](completion/28-rag-inference-benchmarks.md). L03 owns canonical indexing proof.
- The [gateway result](gateway/https_rate_limit.json) counted five HTTP 405 responses as accepted attempts. Successful authenticated chat still requires a successful status and valid response. L04/L06 own that verification.
- [Grafana panels showing “No data”](completion/27-observability-https-jenkins-evidence.md) leave sampled telemetry unverified. The [generated Vault card](screenshots/vault_status.png) explains the [preserved security results](security/vault_status_source.json). L06/G03 own sampled telemetry and genuine central-secret proof.
- [Green Jenkins jobs](cicd/jenkins_verification_jobs.json) verified tags. L06/G02 own test, build and automatic deployment provenance.
- The [teardown record](gke/teardown.json) reports scale-to-zero. Complete resource destruction and residual billing remain unverified. G01/G04 own those checks.
- T25 and T30 retain their historical provenance and spot/backup/accessor exceptions.

## Layout

- `run_manifest.json` — the single canonical manifest. Its `bundle` section lists every
  file in this directory except the manifest itself.
- `screenshots/` — 23 UI screenshots, `ui_manifest.json`, visual review, and Topic 32 source.
  The 24th approved screenshot is Section 03's
  `section03_config_and_training_join.png`, referenced by hash in `external_references`.
- `completion/` — completion records for Topics 22–32.
- `gke/`, `cicd/`, `gateway/`, `observability/`, `rag/`, `tests/`, `security/`,
  `streaming/`, `evaluation/`, `section03/`, `rollbacks/` — supporting machine evidence.

## Verification

```powershell
python scripts/qa/verify_evidence_bundle.py
python scripts/qa/check_ui_manifest_links.py
python scripts/qa/check_ui_manifest_secrets.py
```

After any evidence change, reseal the manifest so the bundle hashes stay valid:

```powershell
python scripts/qa/seal_evidence_bundle.py
```

## Integrity notes

- `bundle.bundle_sha256` is the SHA-256 of the canonical lines
  `path\0sha256\0size\n` sorted by path, for every file except `run_manifest.json`.
- The [historical cleanup report](CLEANUP.md) records the former manifest hash.
  Superseded plan references in historical records can be recovered from Git history.
- The previous manifest SHA-256 was
  `B5855972E81264B207373F784D20BEF49FE915F6F4F86D40938182270CC7D312`.
  The pre-cleanup state is preserved by the local tag
  `backup/edai2-pre-cleanup-2026-10-23`.

## Historical scope

The historical trial record reports scale-to-zero on 2026-10-22. Project IDs, registry paths, bucket
names, and command transcripts in completion records are historical. A new trial must
use a new project, bucket, registry, and credentials; do not reuse the recorded ones.
