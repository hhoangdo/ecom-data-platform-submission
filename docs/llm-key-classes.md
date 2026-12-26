# Five key classes

These five classes follow one question from the prepared knowledge to the checked answer.

```text
Before the question     RagIndexPipeline ──> stores
                                               │
                              FeastRetrievalService   DriftDetectionService
                                               │         │
                                             agents and tools
                                                    │
During the question     CommerceAgentCoordinator <──> KagentHttpTransport
```

| Class | In one sentence | Runs in |
| --- | --- | --- |
| [RagIndexPipeline](#1-ragindexpipeline) | Turns documents into a search index | Airflow job |
| [FeastRetrievalService](#2-feastretrievalservice) | Finds passages and customer snapshots | Retrieval service |
| [DriftDetectionService](#3-driftdetectionservice) | Compares customer order frequency between dates | Drift service |
| [CommerceAgentCoordinator](#4-commerceagentcoordinator) | Decides the route and checks the answer | Chat service |
| [KagentHttpTransport](#5-kagenthttptransport) | Talks to the agents and collects the original tool replies | Chat service |

## 1. RagIndexPipeline

**Job:** split the documents into passages, calculate a vector for each one, and make the new index live only after it passes its checks. [Source](../src/vina_bim_shop/llm/indexing.py)

| Method | Input | Output |
| --- | --- | --- |
| `build_candidate` | Document paths, index name | Report with counts and hashes. The live index does not change |
| `validate_candidate` | Index name, file with the check results | Validation report, or an error |
| `promote` | New index name, expected live index name | Reference to the lineage record. The new index is live |
| `rollback` | Earlier index name | The earlier index is live again |

**Worth knowing:** `promote` stops if another run changed the live index first. If DataHub cannot confirm the new lineage, it puts the earlier index back.

## 2. FeastRetrievalService

**Job:** search the live index and return passages with their source and hash. It also returns the 90-day snapshot of one customer. [Source](../src/vina_bim_shop/llm/retrieval.py)

| Method | Input | Output |
| --- | --- | --- |
| `search` | Question text, number of results | Matching passages, or a clear "nothing found" |
| `lookup_customer` | Customer ID | Snapshot, or nothing when the ID is unknown |
| `lookup_chunk` | Index name, passage ID | One passage, or nothing |
| `is_ready` | None | Whether a checked index is live |

**Worth knowing:** it checks the hash of each passage before it returns it, so an answer cannot cite changed text. A slow store gives a timeout error, never an empty result.

## 3. DriftDetectionService

**Job:** report how much customer order frequency changed between a baseline and the dates in the question. [Source](../src/vina_bim_shop/llm/drift.py)

| Method | Input | Output |
| --- | --- | --- |
| `detect` | Baseline dates, comparison dates, optional customer ID | Highest PSI, its date, status, customer count and evidence hash |
| `read_section03_join` | Customer ID, time | That customer's features at that time, or nothing |
| `is_ready` | None | Whether the right feature files are loaded |

PSI is a score for the difference between two distributions. From 0.10 the status is `warning`, and from 0.15 it is `alert`.

**Example:** April 11–30, 2026 gives PSI 0.120527 on April 30, for 11,966 customers. The status is `warning`.

**Worth knowing:** it reads the published daily scores and does not calculate them again. If a requested day is missing, it returns an error instead of a guess.

## 4. CommerceAgentCoordinator

**Job:** choose the route (knowledge, drift, both or refuse), ask the agents, and build the answer from checked evidence. [Source](../src/vina_bim_shop/llm/coordinator.py)

| Method | Input | Output |
| --- | --- | --- |
| `chat` | Session ID, message | Answer with claims, sources and a safety result |
| `is_ready` | None | Whether the agents can be reached |
| `assign_agent_experiment`, `assign_model_experiment` | Session ID | Which side of an A/B test this session gets |

**Worth knowing:** the text of the answer comes from the tool replies, not from the model. The class checks every hash and date first, and leaves out the part that fails. If a drift question has no dates, it asks for them.

## 5. KagentHttpTransport

**Job:** send the question to the coordinator agent, then read the original tool replies from the agents' task history. [Source](../src/vina_bim_shop/llm/adapters/kagent.py)

| Method | Input | Output |
| --- | --- | --- |
| Call the object, `transport(destination, request, route)` | Agent version, question, route | Tool replies and tool call records. The answer text is still empty |
| `is_ready` | None | Whether the coordinator agent responds |

**Worth knowing:** a model could copy a number wrongly, so this class never reads facts from the agent's text. Each question gets its own session, so it cannot receive the evidence of another question.

## How they fit together

The first three classes do the data work and know nothing about agents. The last two handle the conversation. Storage and network details sit behind small interfaces in [ports.py](../src/vina_bim_shop/llm/ports.py), so tests can replace them. The [LLM design](../deliverables/04.2_llm_design.md#retrieval-adapter-pattern) explains that pattern.
