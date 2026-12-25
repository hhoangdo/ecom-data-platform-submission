"""Check that the source notebooks are runnable and preserve the live proof boundary."""

import ast
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3] / "notebooks/edai2"


@pytest.mark.parametrize(("name", "tool", "evidence"), [
    ("drift_agent_mcp.ipynb", "detect_customer_order_drift", "drift_evidence"),
    ("retrieval_agent_mcp.ipynb", "search_ecommerce_knowledge", "knowledge_evidence"),
])
def test_notebook_calls_chat_and_checks_agent_evidence(name, tool, evidence):
    notebook = json.loads((ROOT / name).read_text(encoding="utf-8"))
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    for cell in cells:
        assert cell["execution_count"] is None
        assert cell["outputs"] == []
        ast.parse("".join(cell["source"]))
    source = "\n".join("".join(cell["source"]) for cell in cells)
    for required in ("EDAI2_CHAT_BASE_URL", "/v1/chat", "agent_task_id", "call_id", tool, evidence):
        assert required in source
    assert "example.invalid" not in source
