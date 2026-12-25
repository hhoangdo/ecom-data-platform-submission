export HF_HOME=$HOME/edai2-l05/hf HF_HUB_OFFLINE=1 PATH=$HOME/edai2-l05/proj/.venv/bin:$PATH TMPDIR=$HOME/edai2-l05/tmp
cd ~/edai2-l05/final
export PYTEST_ADDOPTS="$(cat mutation-addopts.txt) -p no:cacheprovider"
