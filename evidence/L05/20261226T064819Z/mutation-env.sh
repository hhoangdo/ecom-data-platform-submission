cd /work/m; . /venv/bin/activate
export HF_HOME=/hf HF_HUB_OFFLINE=1 PYTHONPATH=src TMPDIR=/work/tmp; mkdir -p $TMPDIR
U=tests/unit/llm
export PYTEST_ADDOPTS="-p no:cacheprovider -k 'not live_mcp and not live_l05_citation_partial and not working_tree_scope' --ignore=$U/test_jenkins_release.py --ignore=$U/test_l06_model_server.py --ignore=$U/test_l06_release_render.py --ignore=$U/test_l06_workloads.py --deselect=$U/test_evaluation.py::test_scope_verifier_rejects_an_omitted_declared_path --deselect=$U/test_l06_local_runtime.py::test_coordinator_sends_its_key_on_the_path_the_gateway_allows"
