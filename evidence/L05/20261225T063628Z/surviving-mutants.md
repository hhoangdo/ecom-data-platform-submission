
## src/vina_bim_shop/llm/operations_rag.py :: verified_model (3 unkilled)
#9 -receipt = json.loads(Path(settings['EDAI2_EMBEDDING_SHA256_MANIFEST']).read_text(encoding='utf-8')) +receipt = json.loads(Path(settings['EDAI2_EMBEDDING_SHA256_MANIFEST']).read_text(encoding=None))
#14 -receipt = json.loads(Path(settings['EDAI2_EMBEDDING_SHA256_MANIFEST']).read_text(encoding='utf-8')) +receipt = json.loads(Path(settings['EDAI2_EMBEDDING_SHA256_MANIFEST']).read_text(encoding='UTF-8'))
#40 - actual[file.relative_to(path).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest() + actual[file.relative_to(path).as_posix()] = hashlib.file_digest(stream, 'SHA256').hexdigest()

## src/vina_bim_shop/llm/operations_rag.py :: OperationsStore.publish (5 unkilled)
#1 -with bundle.training_path.open(encoding='utf-8', newline='') as stream: +with bundle.training_path.open(encoding=None, newline='') as stream:
#2 -with bundle.training_path.open(encoding='utf-8', newline='') as stream: +with bundle.training_path.open(encoding='utf-8', newline=None) as stream:
#3 -with bundle.training_path.open(encoding='utf-8', newline='') as stream: +with bundle.training_path.open(newline='') as stream:
#4 -with bundle.training_path.open(encoding='utf-8', newline='') as stream: +with bundle.training_path.open(encoding='utf-8') as stream:
#6 -with bundle.training_path.open(encoding='utf-8', newline='') as stream: +with bundle.training_path.open(encoding='UTF-8', newline='') as stream:

## src/vina_bim_shop/orchestration/operations_rag_runtime.py :: _save (4 unkilled)
#10 -draft = path.with_suffix('.tmp') +draft = path.with_suffix('.TMP')
#12 -draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + '\n', encoding='utf-8') +draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + '\n', encoding=None)
#14 -draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + '\n', encoding='utf-8') +draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + '\n')
#28 -draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + '\n', encoding='utf-8') +draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + '\n', encoding='UTF-8')

## src/vina_bim_shop/orchestration/operations_rag_runtime.py :: run_stage (2 unkilled)
#42 - state = json.loads(previous.read_text(encoding='utf-8')) + state = json.loads(previous.read_text(encoding=None))
#44 - state = json.loads(previous.read_text(encoding='utf-8')) + state = json.loads(previous.read_text(encoding='UTF-8'))

## src/vina_bim_shop/orchestration/operations_rag_runtime.py :: _execute (4 unkilled)
#156 - state['report'] = report.model_dump(mode='json') + state['report'] = report.model_dump(mode=None)
#157 - state['report'] = report.model_dump(mode='json') + state['report'] = report.model_dump(mode='XXjsonXX')
#158 - state['report'] = report.model_dump(mode='json') + state['report'] = report.model_dump(mode='JSON')
#312 - for attempt in range(6): + for attempt in range(7):

## src/vina_bim_shop/orchestration/operations_rag_runtime.py :: readback (1 unkilled)
#20 -if clock.utcoffset() != UTC.utcoffset(clock): +if clock.utcoffset() != UTC.utcoffset(None):

## src/vina_bim_shop/datahub_lineage/emitter.py :: DataHubLineageEmitter.emit_schema (4 unkilled)
#53 -self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema= +self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('UTF-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema=
#71 -self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema= +self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema=
#72 -self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema= +self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema=
#74 -self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema= +self._emitter.emit(MetadataChangeProposalWrapper(entityUrn=entity_urn, aspect=SchemaMetadataClass(schemaName=schema_name, platform=platform_urn, version=0, hash=hashlib.sha256(raw_schema.encode('utf-8')).hexdigest(), platformSchema=OtherSchemaClass(rawSchema=

## scripts/llm/build_index.py :: parse_args (69 unkilled)
#2 -parser = argparse.ArgumentParser(description=__doc__) +parser = argparse.ArgumentParser(description=None)
#5 -parser.add_argument('--mode', choices=('candidate',), required=False, default=None) +parser.add_argument('--mode', choices=('candidate',), required=None, default=None)
#8 -parser.add_argument('--mode', choices=('candidate',), required=False, default=None) +parser.add_argument('--mode', choices=('candidate',), default=None)
#9 -parser.add_argument('--mode', choices=('candidate',), required=False, default=None) +parser.add_argument('--mode', choices=('candidate',), required=False)
#16 -parser.add_argument('--index-version', required=False, default=None) +parser.add_argument('--index-version', required=None, default=None)
#18 -parser.add_argument('--index-version', required=False, default=None) +parser.add_argument('--index-version', default=None)
#19 -parser.add_argument('--index-version', required=False, default=None) +parser.add_argument('--index-version', required=False)
#38 -parser.add_argument('--effective-at', help='Override the UTC time of candidate probes') +parser.add_argument('--effective-at', help=None)
#40 -parser.add_argument('--effective-at', help='Override the UTC time of candidate probes') +parser.add_argument('--effective-at')
#43 -parser.add_argument('--effective-at', help='Override the UTC time of candidate probes') +parser.add_argument('--effective-at', help='XXOverride the UTC time of candidate probesXX')
#44 -parser.add_argument('--effective-at', help='Override the UTC time of candidate probes') +parser.add_argument('--effective-at', help='override the utc time of candidate probes')
#45 -parser.add_argument('--effective-at', help='Override the UTC time of candidate probes') +parser.add_argument('--effective-at', help='OVERRIDE THE UTC TIME OF CANDIDATE PROBES')
#69 -parser.add_argument('--dag-id', required=False, default=None) +parser.add_argument('--dag-id', required=None, default=None)
#71 -parser.add_argument('--dag-id', required=False, default=None) +parser.add_argument('--dag-id', default=None)
#72 -parser.add_argument('--dag-id', required=False, default=None) +parser.add_argument('--dag-id', required=False)
#77 -parser.add_argument('--reject-index-purpose', required=False, default=None) +parser.add_argument('--reject-index-purpose', required=None, default=None)
#79 -parser.add_argument('--reject-index-purpose', required=False, default=None) +parser.add_argument('--reject-index-purpose', default=None)
#80 -parser.add_argument('--reject-index-purpose', required=False, default=None) +parser.add_argument('--reject-index-purpose', required=False)
#85 -parser.add_argument('--reject-index-version-prefix', required=False, default=None) +parser.add_argument('--reject-index-version-prefix', required=None, default=None)
#87 -parser.add_argument('--reject-index-version-prefix', required=False, default=None) +parser.add_argument('--reject-index-version-prefix', default=None)
#88 -parser.add_argument('--reject-index-version-prefix', required=False, default=None) +parser.add_argument('--reject-index-version-prefix', required=False)
#93 -parser.add_argument('--reject-index-version', required=False, default=None) +parser.add_argument('--reject-index-version', required=None, default=None)
#95 -parser.add_argument('--reject-index-version', required=False, default=None) +parser.add_argument('--reject-index-version', default=None)
#96 -parser.add_argument('--reject-index-version', required=False, default=None) +parser.add_argument('--reject-index-version', required=False)
#110 -parser.add_argument('--bootstrap-evidence', type=Path, required=False, default=None) +parser.add_argument('--bootstrap-evidence', type=Path, required=None, default=None)
#113 -parser.add_argument('--bootstrap-evidence', type=Path, required=False, default=None) +parser.add_argument('--bootstrap-evidence', type=Path, default=None)
#114 -parser.add_argument('--bootstrap-evidence', type=Path, required=False, default=None) +parser.add_argument('--bootstrap-evidence', type=Path, required=False)
#143 -parser.add_argument('--commit-sha', required=False, default=None) +parser.add_argument('--commit-sha', required=None, default=None)
#145 -parser.add_argument('--commit-sha', required=False, default=None) +parser.add_argument('--commit-sha', default=None)
#146 -parser.add_argument('--commit-sha', required=False, default=None) +parser.add_argument('--commit-sha', required=False)
#151 -parser.add_argument('--airflow-url', required=False, default=None) +parser.add_argument('--airflow-url', required=None, default=None)
#153 -parser.add_argument('--airflow-url', required=False, default=None) +parser.add_argument('--airflow-url', default=None)
#154 -parser.add_argument('--airflow-url', required=False, default=None) +parser.add_argument('--airflow-url', required=False)
#159 -parser.add_argument('--airflow-auth-env', required=False, default=None) +parser.add_argument('--airflow-auth-env', required=None, default=None)
#161 -parser.add_argument('--airflow-auth-env', required=False, default=None) +parser.add_argument('--airflow-auth-env', default=None)
#162 -parser.add_argument('--airflow-auth-env', required=False, default=None) +parser.add_argument('--airflow-auth-env', required=False)
#167 -parser.add_argument('--datahub-url', required=False, default=None) +parser.add_argument('--datahub-url', required=None, default=None)
#169 -parser.add_argument('--datahub-url', required=False, default=None) +parser.add_argument('--datahub-url', default=None)
#170 -parser.add_argument('--datahub-url', required=False, default=None) +parser.add_argument('--datahub-url', required=False)
#176 -parser.add_argument('--dag-result', type=Path, required=False, default=None) +parser.add_argument('--dag-result', type=Path, required=None, default=None)
#179 -parser.add_argument('--dag-result', type=Path, required=False, default=None) +parser.add_argument('--dag-result', type=Path, default=None)
#180 -parser.add_argument('--dag-result', type=Path, required=False, default=None) +parser.add_argument('--dag-result', type=Path, required=False)
#186 -parser.add_argument('--source-root', type=Path, required=False, default=None) +parser.add_argument('--source-root', type=Path, required=None, default=None)
#189 -parser.add_argument('--source-root', type=Path, required=False, default=None) +parser.add_argument('--source-root', type=Path, default=None)
#190 -parser.add_argument('--source-root', type=Path, required=False, default=None) +parser.add_argument('--source-root', type=Path, required=False)
#204 -parser.add_argument('--serve', action='store_true', help='Run long-lived for Deployment availability (canonical index is Topic 28 owned).') +parser.add_argument('--serve', action='store_true', help=None)
#207 -parser.add_argument('--serve', action='store_true', help='Run long-lived for Deployment availability (canonical index is Topic 28 owned).') +parser.add_argument('--serve', action='store_true')
#212 -parser.add_argument('--serve', action='store_true', help='Run long-lived for Deployment availability (canonical index is Topic 28 owned).') +parser.add_argument('--serve', action='store_true', help='XXRun long-lived for Deployment availability (canonical index is Topic 28 owned).XX')
#213 -parser.add_argument('--serve', action='store_true', help='Run long-lived for Deployment availability (canonical index is Topic 28 owned).') +parser.add_argument('--serve', action='store_true', help='run long-lived for deployment availability (canonical index is topic 28 owned).')
#214 -parser.add_argument('--serve', action='store_true', help='Run long-lived for Deployment availability (canonical index is Topic 28 owned).') +parser.add_argument('--serve', action='store_true', help='RUN LONG-LIVED FOR DEPLOYMENT AVAILABILITY (CANONICAL INDEX IS TOPIC 28 OWNED).')
#217 -parser.add_argument('--kubeconfig', type=Path, required=False, default=None) +parser.add_argument('--kubeconfig', type=Path, required=None, default=None)
#220 -parser.add_argument('--kubeconfig', type=Path, required=False, default=None) +parser.add_argument('--kubeconfig', type=Path, default=None)
#221 -parser.add_argument('--kubeconfig', type=Path, required=False, default=None) +parser.add_argument('--kubeconfig', type=Path, required=False)
#226 -parser.add_argument('--context', required=False, default=None) +parser.add_argument('--context', required=None, default=None)
#228 -parser.add_argument('--context', required=False, default=None) +parser.add_argument('--context', default=None)
#229 -parser.add_argument('--context', required=False, default=None) +parser.add_argument('--context', required=False)
#258 -parser.add_argument('--previous-good', required=False, default=None) +parser.add_argument('--previous-good', required=None, default=None)
#260 -parser.add_argument('--previous-good', required=False, default=None) +parser.add_argument('--previous-good', default=None)
#261 -parser.add_argument('--previous-good', required=False, default=None) +parser.add_argument('--previous-good', required=False)
#275 -parser.add_argument('--output', type=Path, required=False, default=None) +parser.add_argument('--output', type=Path, required=None, default=None)
#278 -parser.add_argument('--output', type=Path, required=False, default=None) +parser.add_argument('--output', type=Path, default=None)
#279 -parser.add_argument('--output', type=Path, required=False, default=None) +parser.add_argument('--output', type=Path, required=False)
#284 -parser.add_argument('--chat-base-url', required=False, default=None) +parser.add_argument('--chat-base-url', required=None, default=None)
#286 -parser.add_argument('--chat-base-url', required=False, default=None) +parser.add_argument('--chat-base-url', default=None)
#287 -parser.add_argument('--chat-base-url', required=False, default=None) +parser.add_argument('--chat-base-url', required=False)
#292 -parser.add_argument('--postgres-dsn', required=False, default=None) +parser.add_argument('--postgres-dsn', required=None, default=None)
#294 -parser.add_argument('--postgres-dsn', required=False, default=None) +parser.add_argument('--postgres-dsn', default=None)
#295 -parser.add_argument('--postgres-dsn', required=False, default=None) +parser.add_argument('--postgres-dsn', required=False)
#342 - if not (args.airflow_url or '').startswith('https://'): + if not (args.airflow_url or 'XXXX').startswith('https://'):

## scripts/llm/build_index.py :: build_report (4 unkilled)
#17 -if getattr(args, 'operations', False): +if getattr(args, 'operations', None):
#46 -payload = report.model_dump(mode='json') +payload = report.model_dump(mode=None)
#47 -payload = report.model_dump(mode='json') +payload = report.model_dump(mode='XXjsonXX')
#48 -payload = report.model_dump(mode='json') +payload = report.model_dump(mode='JSON')

## scripts/llm/build_index.py :: main (30 unkilled)
#23 - print(json.dumps({'mode': 'serve', 'index_purpose': args.index_purpose, 'canonical_owner': 'airflow-rag-pipeline'}, sort_keys=True), flush=True) + print(json.dumps({'mode': 'serve', 'index_purpose': args.index_purpose, 'canonical_owner': 'airflow-rag-pipeline'}, sort_keys=True), flush=None)
#25 - print(json.dumps({'mode': 'serve', 'index_purpose': args.index_purpose, 'canonical_owner': 'airflow-rag-pipeline'}, sort_keys=True), flush=True) + print(json.dumps({'mode': 'serve', 'index_purpose': args.index_purpose, 'canonical_owner': 'airflow-rag-pipeline'}, sort_keys=True))
#41 - print(json.dumps({'mode': 'serve', 'index_purpose': args.index_purpose, 'canonical_owner': 'airflow-rag-pipeline'}, sort_keys=True), flush=True) + print(json.dumps({'mode': 'serve', 'index_purpose': args.index_purpose, 'canonical_owner': 'airflow-rag-pipeline'}, sort_keys=True), flush=False)
#50 - credentials = os.environ.get(args.airflow_auth_env, '') + credentials = os.environ.get(args.airflow_auth_env, 'XXXX')
#61 - token = base64.b64encode(credentials.encode('utf-8')).decode('ascii') + token = base64.b64encode(credentials.encode('UTF-8')).decode('ascii')
#63 - token = base64.b64encode(credentials.encode('utf-8')).decode('ascii') + token = base64.b64encode(credentials.encode('utf-8')).decode('ASCII')
#66 - headers = {'Content-Type': 'application/json', 'Authorization': f'Basic {token}'} + headers = {'content-type': 'application/json', 'Authorization': f'Basic {token}'}
#67 - headers = {'Content-Type': 'application/json', 'Authorization': f'Basic {token}'} + headers = {'CONTENT-TYPE': 'application/json', 'Authorization': f'Basic {token}'}
#71 - headers = {'Content-Type': 'application/json', 'Authorization': f'Basic {token}'} + headers = {'Content-Type': 'application/json', 'authorization': f'Basic {token}'}
#72 - headers = {'Content-Type': 'application/json', 'Authorization': f'Basic {token}'} + headers = {'Content-Type': 'application/json', 'AUTHORIZATION': f'Basic {token}'}
#83 - request = urllib.request.Request(f'{args.airflow_url}{path}', data=json.dumps(body).encode('utf-8'), headers=headers) + request = urllib.request.Request(f'{args.airflow_url}{path}', data=json.dumps(body).encode('UTF-8'), headers=headers)
#92 - return json.loads(response.read().decode('utf-8')) + return json.loads(response.read().decode('UTF-8'))
#106 - return json.loads(response.read().decode('utf-8')) + return json.loads(response.read().decode('UTF-8'))
#131 - state = '' + state = None
#132 - state = '' + state = 'XXXX'
#158 - dag_result = json.loads(Path(args.dag_result).read_text(encoding='utf-8')) + dag_result = json.loads(Path(args.dag_result).read_text(encoding=None))
#161 - dag_result = json.loads(Path(args.dag_result).read_text(encoding='utf-8')) + dag_result = json.loads(Path(args.dag_result).read_text(encoding='UTF-8'))
#164 - bootstrap_evidence = json.loads(Path(args.bootstrap_evidence).read_text(encoding='utf-8')) + bootstrap_evidence = json.loads(Path(args.bootstrap_evidence).read_text(encoding=None))
#167 - bootstrap_evidence = json.loads(Path(args.bootstrap_evidence).read_text(encoding='utf-8')) + bootstrap_evidence = json.loads(Path(args.bootstrap_evidence).read_text(encoding='UTF-8'))
#208 - args.output.write_text(json.dumps({'dag_run_id': run_id, **result}, sort_keys=True) + '\n', encoding='utf-8') + args.output.write_text(json.dumps({'dag_run_id': run_id, **result}, sort_keys=True) + '\n', encoding=None)
#210 - args.output.write_text(json.dumps({'dag_run_id': run_id, **result}, sort_keys=True) + '\n', encoding='utf-8') + args.output.write_text(json.dumps({'dag_run_id': run_id, **result}, sort_keys=True) + '\n')
#221 - args.output.write_text(json.dumps({'dag_run_id': run_id, **result}, sort_keys=True) + '\n', encoding='utf-8') + args.output.write_text(json.dumps({'dag_run_id': run_id, **result}, sort_keys=True) + '\n', encoding='UTF-8')
#250 - assert args.output is not None and args.chat_base_url is not None + assert args.output is not None or args.chat_base_url is not None
#265 - args.output.parent.mkdir(parents=True, exist_ok=True) + args.output.parent.mkdir(parents=None, exist_ok=True)
#267 - args.output.parent.mkdir(parents=True, exist_ok=True) + args.output.parent.mkdir(exist_ok=True)
#269 - args.output.parent.mkdir(parents=True, exist_ok=True) + args.output.parent.mkdir(parents=False, exist_ok=True)
#272 - args.output.write_text(json.dumps(evidence, sort_keys=True) + '\n', encoding='utf-8') + args.output.write_text(json.dumps(evidence, sort_keys=True) + '\n', encoding=None)
#274 - args.output.write_text(json.dumps(evidence, sort_keys=True) + '\n', encoding='utf-8') + args.output.write_text(json.dumps(evidence, sort_keys=True) + '\n')
#283 - args.output.write_text(json.dumps(evidence, sort_keys=True) + '\n', encoding='utf-8') + args.output.write_text(json.dumps(evidence, sort_keys=True) + '\n', encoding='UTF-8')
#302 -print(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))) +print(json.dumps(payload, ensure_ascii=None, sort_keys=True, separators=(',', ':')))

## src/vina_bim_shop/llm/adapters/kagent.py :: KagentHttpTransport.__call__ (6 unkilled)
#58 -inject(headers) +inject(None)
#172 - parts = task.get('status', {}).get('message', {}).get('parts', []) + parts = task.get('status', None).get('message', {}).get('parts', [])
#174 - parts = task.get('status', {}).get('message', {}).get('parts', []) + parts = task.get('status').get('message', {}).get('parts', [])
#198 - text = ''.join((part['text'] for part in parts if part.get('kind') == 'text')).strip() + text = 'XXXX'.join((part['text'] for part in parts if part.get('kind') == 'text')).strip()
#214 - text = text[7:-3].strip() + text = text[8:-3].strip()
#216 - text = text[7:-3].strip() + text = text[7:-4].strip()

## src/vina_bim_shop/llm/api/retrieval.py :: create_retrieval_service_from_environment (6 unkilled)
#42 - if settings.get('EDAI2_EMBEDDING_WARMUP', '1') != '0': + if settings.get('EDAI2_EMBEDDING_WARMUP', None) != '0':
#44 - if settings.get('EDAI2_EMBEDDING_WARMUP', '1') != '0': + if settings.get('EDAI2_EMBEDDING_WARMUP') != '0':
#47 - if settings.get('EDAI2_EMBEDDING_WARMUP', '1') != '0': + if settings.get('EDAI2_EMBEDDING_WARMUP', 'XX1XX') != '0':
#73 - if settings.get('EDAI2_EMBEDDING_WARMUP', '1') != '0': + if settings.get('EDAI2_EMBEDDING_WARMUP', None) != '0':
#75 - if settings.get('EDAI2_EMBEDDING_WARMUP', '1') != '0': + if settings.get('EDAI2_EMBEDDING_WARMUP') != '0':
#78 - if settings.get('EDAI2_EMBEDDING_WARMUP', '1') != '0': + if settings.get('EDAI2_EMBEDDING_WARMUP', 'XX1XX') != '0':

## src/vina_bim_shop/llm/coordinator.py :: CommerceAgentCoordinator.chat (1 unkilled)
#28 -clarification = None +clarification = ''

## src/vina_bim_shop/llm/coordinator.py :: CommerceAgentCoordinator._render_evidence (6 unkilled)
#16 - raise CitationIntegrityError('citation_binding_mismatch') + raise CitationIntegrityError(None)
#17 - raise CitationIntegrityError('citation_binding_mismatch') + raise CitationIntegrityError('XXcitation_binding_mismatchXX')
#18 - raise CitationIntegrityError('citation_binding_mismatch') + raise CitationIntegrityError('CITATION_BINDING_MISMATCH')
#26 - raise CitationIntegrityError('citation_category_mismatch') + raise CitationIntegrityError(None)
#27 - raise CitationIntegrityError('citation_category_mismatch') + raise CitationIntegrityError('XXcitation_category_mismatchXX')
#28 - raise CitationIntegrityError('citation_category_mismatch') + raise CitationIntegrityError('CITATION_CATEGORY_MISMATCH')

## src/vina_bim_shop/llm/adapters/feast_postgres.py :: _verify_persisted_candidate (1 unkilled)
#16 -content_hashes = {row['chunk_id']: hashlib.sha256(row['content'].encode('utf-8')).hexdigest() for row in rows} +content_hashes = {row['chunk_id']: hashlib.sha256(row['content'].encode('UTF-8')).hexdigest() for row in rows}

## src/vina_bim_shop/llm/adapters/feast_postgres.py :: _candidate_digest (7 unkilled)
#9 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(mode=None, exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
#11 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
#12 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(mode='json'), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
#13 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(mode='XXjsonXX', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
#14 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(mode='JSON', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
#15 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=False), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
#20 -return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return hashlib.sha256(json.dumps(report.model_dump(mode='json', exclude_none=True), sort_keys=True, separators=(',', ':')).encode('UTF-8')).hexdigest()

## src/vina_bim_shop/llm/adapters/feast_postgres.py :: FeastPostgresAdapter.upsert_candidate (3 unkilled)
#78 - for chunk, vector in zip(chunks, normalized_vectors, strict=True): + for chunk, vector in zip(chunks, normalized_vectors, strict=None):
#81 - for chunk, vector in zip(chunks, normalized_vectors, strict=True): + for chunk, vector in zip(chunks, normalized_vectors):
#82 - for chunk, vector in zip(chunks, normalized_vectors, strict=True): + for chunk, vector in zip(chunks, normalized_vectors, strict=False):

## src/vina_bim_shop/llm/drift.py :: drift_result_hash (1 unkilled)
#16 -return sha256(payload.encode('utf-8')).hexdigest() +return sha256(payload.encode('UTF-8')).hexdigest()

## src/vina_bim_shop/llm/drift.py :: DriftDetectionService.__init__ (1 unkilled)
#13 -self._clock = clock or (lambda: datetime.now(timezone.utc)) +self._clock = clock or (lambda: datetime.now(None))

## src/vina_bim_shop/llm/drift.py :: DriftDetectionService._dependency (1 unkilled)
#2 -for attempt in range(2): +for attempt in range(3):

## src/vina_bim_shop/llm/indexing.py :: parse_operations_sources (1 unkilled)
#28 - text = raw.decode('utf-8') + text = raw.decode('UTF-8')

## src/vina_bim_shop/llm/indexing.py :: operations_index_version (1 unkilled)
#50 -return 'rag-' + hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest() +return 'rag-' + hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode('UTF-8')).hexdigest()

## src/vina_bim_shop/llm/indexing.py :: build_chunks (1 unkilled)
#87 - content_sha256 = hashlib.sha256(content.encode('utf-8')).hexdigest() + content_sha256 = hashlib.sha256(content.encode('UTF-8')).hexdigest()

## src/vina_bim_shop/llm/indexing.py :: _parse_record (3 unkilled)
#7 -header_end = text.find('\n---\n', len('---\n')) +header_end = text.find('\n---\n', None)
#9 -header_end = text.find('\n---\n', len('---\n')) +header_end = text.find('\n---\n')
#112 -return KnowledgeDocumentVersion(source_path=source_path, source_sha256=source_sha256, document_id=document_id, category=category, version=fields['version'], effective_from=effective_from, effective_to=effective_to, content=content, content_sha256=hashlib.sha2 +return KnowledgeDocumentVersion(source_path=source_path, source_sha256=source_sha256, document_id=document_id, category=category, version=fields['version'], effective_from=effective_from, effective_to=effective_to, content=content, content_sha256=hashlib.sha2

## src/vina_bim_shop/llm/indexing.py :: RagIndexPipeline.build_candidate_report (3 unkilled)
#9 -vector_hashes = {chunk.chunk_id: vector_sha256(vector) for chunk, vector in zip(chunks, vectors, strict=True)} +vector_hashes = {chunk.chunk_id: vector_sha256(vector) for chunk, vector in zip(chunks, vectors, strict=None)}
#12 -vector_hashes = {chunk.chunk_id: vector_sha256(vector) for chunk, vector in zip(chunks, vectors, strict=True)} +vector_hashes = {chunk.chunk_id: vector_sha256(vector) for chunk, vector in zip(chunks, vectors)}
#13 -vector_hashes = {chunk.chunk_id: vector_sha256(vector) for chunk, vector in zip(chunks, vectors, strict=True)} +vector_hashes = {chunk.chunk_id: vector_sha256(vector) for chunk, vector in zip(chunks, vectors, strict=False)}

## src/vina_bim_shop/llm/mcp/drift.py :: create_mcp (2 unkilled)
#18 -server.add_tool(detect_customer_order_drift, name=DRIFT_TOOL_NAME) +server.add_tool(detect_customer_order_drift, name=None)
#20 -server.add_tool(detect_customer_order_drift, name=DRIFT_TOOL_NAME) +server.add_tool(detect_customer_order_drift)

## src/vina_bim_shop/llm/mcp/retrieval.py :: create_mcp (2 unkilled)
#18 -server.add_tool(search_ecommerce_knowledge, name=RETRIEVAL_TOOL_NAME) +server.add_tool(search_ecommerce_knowledge, name=None)
#20 -server.add_tool(search_ecommerce_knowledge, name=RETRIEVAL_TOOL_NAME) +server.add_tool(search_ecommerce_knowledge)

## src/vina_bim_shop/llm/retrieval.py :: FeastRetrievalService.__init__ (2 unkilled)
#1 -self, feast: FeastPort | None=None, *, embedder: EmbeddingPort | None=None, index_version: str='unavailable', section03_manifest_sha256: str | None=None, clock: Callable[[], datetime] | None=None +self, feast: FeastPort | None=None, *, embedder: EmbeddingPort | None=None, index_version: str='XXunavailableXX', section03_manifest_sha256: str | None=None, clock: Callable[[], datetime] | None=None
#2 -self, feast: FeastPort | None=None, *, embedder: EmbeddingPort | None=None, index_version: str='unavailable', section03_manifest_sha256: str | None=None, clock: Callable[[], datetime] | None=None +self, feast: FeastPort | None=None, *, embedder: EmbeddingPort | None=None, index_version: str='UNAVAILABLE', section03_manifest_sha256: str | None=None, clock: Callable[[], datetime] | None=None

## src/vina_bim_shop/llm/retrieval.py :: FeastRetrievalService._retrieve_once (1 unkilled)
#1 -if self._feast is None or self._embedder is None: +if self._feast is None and self._embedder is None:

## src/vina_bim_shop/llm/section03_ingestion.py :: Section03ManifestReader._verifier (1 unkilled)
#14 -verifier_path = Path(__file__).resolve().parents[3] / relative_path +verifier_path = Path(__file__).resolve().parents[4] / relative_path
