# The stop commands from README step 4. No container or volume is removed.
Get-NetTCPConnection -LocalPort 8094 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
$env:VBS_L03_MODEL_ROOT = './tmp/l03/20261202T102552Z/model'
$compose = @('compose', '-p', 'vbs-l03-20261202t102552z', '-f', 'docker-compose.yml', '-f', 'compose/rag.local.yml', '-f', 'compose/rag.l06.yml',
  '--profile', 'ingestion', '--profile', 'lakehouse', '--profile', 'batch', '--profile', 'orchestration', '--profile', 'governance')
scripts/kind/run_l06_local.ps1 -Phase Stop -Kubeconfig tmp/l06/kubeconfig -Context kind-edai2-l06
docker @compose stop rag-drift rag-retrieval rag-valkey rag-postgres
docker stop edai2-l06-model
docker ps --format '{{.Names}} {{.Status}}'
"containers kept: $((docker ps -aq | Measure-Object).Count)"
