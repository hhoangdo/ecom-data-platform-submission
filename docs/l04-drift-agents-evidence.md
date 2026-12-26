# L04 local verification

## Live rehearsal

Run `20261225T173030Z` asked real questions through the whole local path: chat service, gateway, agents, MCP tools and stores. The model was Qwen3-1.7B on the CPU, not a fixture. This is local proof. G03 owns the deployed proof. [Runtime handoff](../evidence/L06/20261225T163515Z/l04-local-runtime.json) · [Working tree](../evidence/L04/20261225T173030Z/git-status.txt) · [Agent task histories](../evidence/L04/20261225T173030Z/agent-task-history.json)

| Check | Result |
| --- | --- |
| E10–E11 | Known customer and passage returned 200, and missing ones returned 404. Input checks and async overlap passed in the tests. [Capture](../evidence/L04/20261225T173030Z/shots/01-feast-api.png) · [Tests capture](../evidence/L04/20261225T173030Z/shots/02-api-validation-async.png) · [133 focused tests](../evidence/L04/20261225T173030Z/pytest.txt) |
| E16–E17 | The 20-day and 11-day comparisons both gave PSI 0.120527 on April 30, a warning, for 11,966 customers. An unpublished date returned 409 and an invalid body 422. [Capture](../evidence/L04/20261225T173030Z/shots/03-drift-worked-and-gap.png) · [Refusals](../evidence/L04/20261225T173030Z/shots/04-drift-unavailable.png) |
| E22 | The drift notebook ran through the agents. The known customer had two 90-day orders. The unknown ID got a clear "not found" and the same population result. [Notebook](../evidence/L04/20261225T173030Z/notebooks/drift_agent_mcp.ipynb) · [Known](../evidence/L04/20261225T173030Z/shots/05-drift-notebook.png) · [Unknown](../evidence/L04/20261225T173030Z/shots/05b-drift-notebook-unknown.png) |
| E23 | The retrieval notebook cited the definition and the runbook, and every passage matched its hash. [Notebook](../evidence/L04/20261225T173030Z/notebooks/retrieval_agent_mcp.ipynb) · [Question](../evidence/L04/20261225T173030Z/shots/06-retrieval-notebook.png) · [Tool call and citation](../evidence/L04/20261225T173030Z/shots/06b-retrieval-notebook-evidence.png) |
| MCP protocol | Both live endpoints passed initialization, tool listing, a real call and a rejected bad call. [Output](../evidence/L04/20261225T173030Z/mcp-live-pytest.txt) |
| Index readback | All three search cases passed on the active index. [Readback](../evidence/L04/20261225T173030Z/candidate-readback.json) |

| Chat question | Seconds | Result |
| --- | --- | --- |
| [Clarification](../evidence/L04/20261225T173030Z/chat-clarification.json) | Under 1 | Asked for the dates and showed the published range |
| [Knowledge](../evidence/L04/20261225T173030Z/chat-knowledge.json) | 135 | Runbook and definition cited |
| [Drift with a customer](../evidence/L04/20261225T173030Z/chat-drift.json) | 74 | Population result and customer snapshot |
| [Combined](../evidence/L04/20261225T173030Z/chat-combined.json) | 229 | Both parts verified |
| [Combined, drift service stopped](../evidence/L04/20261225T173030Z/failure-drift-stopped.json) | 198 | Kept the knowledge part and said drift is unavailable |
| [Combined, retrieval service frozen](../evidence/L04/20261225T173030Z/failure-retrieval-frozen.json) | 116 | Kept the drift part and said knowledge is unavailable |

Times are single runs and depend on what the model has cached. The local time limit was 300 seconds. The default stays 22.

The rehearsal found three faults, now fixed. Their first results are kept.

- **Old store address.** After a restart, the agent runtime sometimes used an old Valkey address, so some questions failed at once. [First result](../evidence/L04/20261225T173030Z/first-call-failure/)
- **Missing workers.** The runtime kept records of two deleted worker pods and sent questions to them. Both parts of one combined answer were lost. [First result](../evidence/L04/20261225T173030Z/stale-worker-failure/)
- **Lost customer ID.** The drift agent left out the customer ID, and the answer did not say so. The tool now asks for the ID, and the chat says when a requested customer was not checked. [First result](../evidence/L04/20261225T173030Z/customer-id-lost/)

Limits:

- The knowledge, combined and frozen-retrieval answers came before the customer ID fix. That fix does not change their path.
- When a service is down, the chat says "unavailable" and does not give the cause. The agent stops before a tool call is recorded.
- The response still reports the model version as `unreported`.

## Earlier contract checks

Run `20261203T081750Z` used the current checkout at `0bcb2697eb09eff022217133580c4f5ee5b742fe` plus the recorded working tree edits. [Checkout identity](../evidence/L04/20261203T081750Z/git-head.txt) · [Working tree](../evidence/L04/20261203T081750Z/git-status.txt) · [Runtime file hashes](../evidence/L04/20261203T081750Z/runtime-file-hashes.json)

| Check | Result and limit |
| --- | --- |
| Selected Section 03 bundle | Strict verify-only returned the expected SHA-256, 11,996 training rows, and 22 daily health rows. The command read the retained bundle. [Original verification](../evidence/L04/20261203T081750Z/section03-verify.json) · [Manifest hash](../evidence/L04/20261203T081750Z/manifest.sha256.txt) |
| E10–E11 and E16–E17 local contract checks | The tests exercise key validation, missing rows, readiness, liveness during an outstanding request, comparison dates, and preservation of population drift when the snapshot fails. The focused run reported 86 passed and two live probes skipped. Real Feast and active PostgreSQL API readbacks remain part of the authorized rehearsal. [Focused pytest output](../evidence/L04/20261203T081750Z/pytest-focused.txt) |
| E22–E23 protocol and notebook preparation | Both ASGI mounts answered Streamable HTTP initialization and tool listing in contract tests, and returned typed unavailable errors on calls without stores. The notebook sources require an A2A task ID and reported MCP call ID. Executed notebook outputs require the live local topology and separate authorizations. [Notebook and protocol tests](../evidence/L04/20261203T081750Z/pytest.txt) |
| Release configuration | Client-side Helm rendering produced the coordinator and both specialist configurations. Four static platform tests passed. Kubernetes admission, route authorization, and actual cross-agent calls still need runtime verification. [Coordinator](../evidence/L04/20261203T081750Z/helm-coordinator.yaml) · [Retrieval](../evidence/L04/20261203T081750Z/helm-retrieval.yaml) · [Drift](../evidence/L04/20261203T081750Z/helm-drift.yaml) · [Platform checks](../evidence/L04/20261203T081750Z/platform-static-tests.txt) |

L06 needs to mount the selected manifest and its artifacts, provide the pinned BGE snapshot with its digest receipt, and configure the Feast registry and Valkey connection. It also supplies the active Section 03 import factory and the compatible local kagent runtime and snapshot storage. G03 collects final deployed chat and agent proof. The [L04 brief](../tmp/edai2-plan/execution-v2/local/L04-drift-agents-chat.md#5-preserve-originals-and-capture-native-proof) gives the native capture recipe.

The wider LLM unit, contract, and property run reported 407 passed, two live probes skipped, and one failure. The locked-base scope verifier lists earlier changes in the generator, data lake, lineage, and orchestration code outside the L04 work. [Wider pytest output](../evidence/L04/20261203T081750Z/pytest.txt)
