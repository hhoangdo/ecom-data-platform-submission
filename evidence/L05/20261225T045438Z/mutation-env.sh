export HF_HOME=$HOME/edai2-l05/hf HF_HUB_OFFLINE=1 PATH=$HOME/edai2-l05/proj/.venv/bin:$PATH
export PYTEST_ADDOPTS='-k "not live_mcp and not live_l05_citation_partial and not working_tree_scope" -p no:cacheprovider'
