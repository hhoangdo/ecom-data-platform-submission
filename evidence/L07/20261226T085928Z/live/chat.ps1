# The chat commands from README step 4.
$env:EDAI2_COORDINATOR_A2A_URL = 'http://127.0.0.1:18080/a2a/coordinator/edai2'
$env:EDAI2_COORDINATOR_A2A_KEY = (Select-String '^EDAI2_LOCAL_FACADE_KEY=(.+)$' tmp/l06/local-secrets.env).Matches[0].Groups[1].Value
$env:EDAI2_SECTION03_MANIFEST = 'evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json'
$env:EDAI2_CHAT_DEADLINE_SECONDS = '300'
$env:PYTHONPATH = 'src'
uv run --no-sync python -m uvicorn vina_bim_shop.llm.api.chat:app --host 127.0.0.1 --port 8094
