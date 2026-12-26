# The start commands from README step 4, up to the chat service.
param([string]$Out)
$ErrorActionPreference = 'Continue'
$env:VBS_L03_MODEL_ROOT = './tmp/l03/20261202T102552Z/model'
$compose = @('compose', '-p', 'vbs-l03-20261202t102552z', '-f', 'docker-compose.yml', '-f', 'compose/rag.local.yml', '-f', 'compose/rag.l06.yml',
  '--profile', 'ingestion', '--profile', 'lakehouse', '--profile', 'batch', '--profile', 'orchestration', '--profile', 'governance')
docker start edai2-l06-model
"model start exit $LASTEXITCODE"
docker @compose up -d --no-deps rag-postgres rag-valkey rag-retrieval rag-drift
"compose exit $LASTEXITCODE"
scripts/kind/run_l06_local.ps1 -Phase Start -Kubeconfig tmp/l06/kubeconfig -Context kind-edai2-l06
scripts/kind/run_l06_local.ps1 -Phase Verify -Kubeconfig tmp/l06/kubeconfig -Context kind-edai2-l06 -Output "$Out/verify.json"
"verify exit $LASTEXITCODE"
