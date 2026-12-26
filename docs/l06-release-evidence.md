# L06 release preparation

This page lists what was checked on one Windows computer before any cloud spending. It is preparation, not cloud proof. All 62 LLM points that L06 owns stay unclaimed until G01 to G03 collect real results. The plan, decisions and handoffs are in the [L06 brief](../tmp/edai2-plan/execution-v2/local/L06-release-preparation.md).

## What was checked

| Part | Result | Evidence |
| --- | --- | --- |
| Main and comparison model | Qwen3-1.7B chose the right tool in 11 of 11 prompts. Qwen2.5-1.5B passed 8 of 11, so it is the comparison | [Runs](../evidence/L06/20261225T135231Z/) |
| Agents | Five agents run in sandboxes on a local cluster and answer through the private gateway | [First run](../evidence/L06/20261225T163515Z/a4-runtime.json) · [With the release files](../evidence/L06/20261226T014053Z/b2-shared-runtime.json) |
| Data and search index | Both active. A second activation changed nothing | [Activation](../evidence/L06/20261225T163515Z/) |
| One request ID | The same ID is in the chat log, both agents, both tools and one trace | [Trace](../evidence/L06/20261226T014053Z/b1-trace-combined.json) · [Log](../evidence/L06/20261226T014053Z/b1-chat-log.txt) |
| Stream writers | Both read real Kafka events and saved them. A late event did not replace a newer value | [Result](../evidence/L06/20261226T014053Z/b1-writers.json) · [Lag](../evidence/L06/20261226T014053Z/b1-writer-lag.txt) |
| Telemetry | Seven dashboards, alerts, logs and traces worked with test pods | [Commands and captures](../evidence/L06/20261226T021454Z/telemetry/) |
| Login, HTTPS routes and rate limit | No login gives 401. Fast repeated questions give 429. The page itself does not use up the limit | [Result](../evidence/L06/20261226T014053Z/b2-ingress.txt) |
| Agent network limit | A worker reaches the gateway and not the internet | [Result](../evidence/L06/20261226T014053Z/b2-agent-network.txt) |
| Worker scaling | A test value of 3 active requests gave 3 ready workers in about 20 seconds | [Result](../evidence/L06/20261226T014053Z/b2-worker-scaling.txt) |
| Database setup | The pinned PostgreSQL ran the setup twice, with all five migrations | [Result](../evidence/L06/20261226T014053Z/b2-postgres-bootstrap.txt) |
| Release files | 22 charts and 5 services render with no problem. A test cluster's API server accepted all of them | [Server check](../evidence/L06/20261226T014053Z/b5-server-dry-run.txt) · [Render](../evidence/L06/20261226T014053Z/b5-render.txt) |
| Terraform and Ansible | Valid. Nothing was applied | [Terraform](../evidence/L06/20261226T014053Z/b5-terraform.txt) · [Ansible](../evidence/L06/20261226T014053Z/b5-ansible.txt) |
| Images | All six build from the final code, and the main program of each one loads | [IDs](../evidence/L06/20261226T014053Z/l05-release-inputs.json) |
| Tests | 2,163 offline tests passed and 4 failed. The four came from earlier topics: two schema diagrams missed a table that L02 added, and one test expected old MinIO ports. After the fix, the 28 tests in those files pass | [Test output](../evidence/L05/20261226T064819Z/) · [Rerun](../evidence/L05/20261226T064819Z/pytest-schema-rerun.txt) |
| 20 fixed questions | All passed on the live local services | [Result](../evidence/L06/20261226T014053Z/b5-operational-cases.json) |
| Coverage and mutation | 99.06% of the Web API statements, and 90.69% of the mutants. The limits are 90% and 80% | [Coverage](../evidence/L05/20261226T064819Z/coverage-api.txt) · [Mutation](../evidence/L05/20261226T064819Z/mutation.json) |

## Rehearsed experiments

These runs prove that the test tools work. One computer ran the model, the cluster and the databases together, so do not use the times as results.

| Row | Local result | Evidence |
| --- | --- | --- |
| E05 | **Failed its quality check.** With the prompt cache on, the median first token took 5.9 s instead of 47.4 s. The answers missed 59 of 73 expected quotes with the cache and 56 without it. Many answers stopped at the 128-token limit, so this check cannot tell whether quality changed. G03 decides how to correct it | [Run](../evidence/L06/20261226T014053Z/b5-e05-serving.json) |
| E26 | The first run is not a fair test. It warmed the model for one arm only, and one question failed because of a wrong check. Both are fixed. The rerun of two pairs passed. Replies took 37 to 41 s with no ready worker and 41 to 42 s with one, so there is no clear difference here | [First run](../evidence/L06/20261226T014053Z/b5-e26-startup.json) · [Rerun](../evidence/L06/20261226T014053Z/b5-e26-primed-pairs.json) |
| E56 | The second agent version sent temperature 0.2 to the model, and the first sent 0. The model, seed and specialist settings were equal. The email address in the question was removed before every model call | [Run](../evidence/L06/20261226T014053Z/b5-ab-agent.json) |
| E57 | Each arm reached its own model. On the first try neither gave a valid answer. The search tool timed out for Qwen3, and Qwen2.5 repeated one agent call until the 300 s limit. Then Qwen3 answered the same question and Qwen2.5 answered a different one | [First try](../evidence/L06/20261226T014053Z/b5-ab-model.json) · [Repeated calls](../evidence/L06/20261226T014053Z/b5-ab-model-loop.txt) · [Second try](../evidence/L06/20261226T014053Z/b5-ab-model-repeat.json) |

## Handoff files

- [L04 local runtime](../evidence/L06/20261225T163515Z/l04-local-runtime.json)
- [Local inputs for the L05 test runners](../evidence/L06/20261226T014053Z/l05-release-inputs.json). The [checker](../scripts/llm/check_release_inputs.py) found no missing field and no secret value.
- [Example for the deployed release](../configs/llm/l05-release-inputs.example.json). G02 fills it.

## Limits

- No real Jenkins job, model upload or cloud resource has run.
- The model answers one question at a time. More agent workers do not make it faster.
- A question that needs both agents took up to 253 seconds here. The chat service stops at 300.
- A search can time out after this computer runs short of memory. The search service allows 0.7 seconds, and reading its memory back from disk can take longer. The answer then says that the knowledge could not be loaded, and the next search works. [Test](../evidence/L06/20261226T014053Z/b5-first-search-timeout.txt) · [Example](../evidence/L06/20261226T014053Z/b2-shared-runtime.json)
- The last combined question on the final code failed once for this reason and passed on the second try. The trace readback also gave no answer in time on that second try. It worked when asked again, and the cause was not found. [Both tries](../evidence/L06/20261226T014053Z/b5-final-question.json)
- Loki and Tempo lose their data when their pod restarts.
- The alerts show in Prometheus. They send no message.
- Two dashboards could not be tested with real services: volume use and seven-day deletion.
- One zone and one operator are not full high availability.
