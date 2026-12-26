# Architecture

Vina Bim Shop is a made-up online marketplace in Vietnam. The project has two parts:

- **Data platform.** It turns shop events and tables into checked reports, live metrics and customer features.
- **Data operations assistant.** An internal analyst asks what a metric means, which runbook to use, or whether customer order frequency changed. The answer always shows its source.

| Part | Where it runs | State |
| --- | --- | --- |
| Data platform | Docker Compose, on one computer | Tested locally |
| Assistant | Kubernetes | Tested locally. The cloud run is pending |

[Whole platform](#whole-platform) · [Assistant on Google Cloud](#assistant-on-google-cloud) · [What is proven](#what-is-proven) · [Limits](#limits)

## Whole platform

[![Whole platform](../architecture/diagrams/platform-overview.png)](../architecture/diagrams/platform-overview.svg)

Green numbers follow the data. Blue numbers follow one question. Open the picture for a version that you can zoom.

### Data flow

| Step | What happens |
| --- | --- |
| 1, 2 | The generator makes shop events for Kafka and table snapshots for MinIO. It adds problems on purpose, such as late and duplicate events |
| 3 | Kafka Connect saves a copy of each event in MinIO, so it can be read again |
| 4, 5 | Flink reads events, calculates live metrics and alerts, and writes them back to Kafka |
| 6 | Pinot reads those topics and answers live queries. These numbers can still change |
| 7, 8 | Spark reads the raw Bronze data, cleans it into Silver, and builds the Gold report tables |
| 9 | Trino reads Gold. These are the official numbers |
| 10 | The generator writes the features, the labels and the daily drift scores |
| 11 | Spark calculates the same values from its own tables. The check found no mismatch, which makes the set the **verified feature files** |
| 12 | A loader checks the hash of the files and loads them into PostgreSQL and Valkey |

Airflow runs the pipelines, including the one that prepares the knowledge passages. DataHub receives the lineage and the check results.

### One question

An analyst asks: "Explain what counts, then check April 11–30, 2026."

| Step | What happens |
| --- | --- |
| 1, 2 | The chat service reads the dates and sends the question through the agent gateway |
| 3, 4 | The coordinator agent passes the work to the retrieval agent and the drift agent |
| 5, 6 | The model picks a tool. It does not write the facts in the answer |
| 7, 8 | The tool services read passages, customer snapshots and drift scores from the stores |
| 9, 10 | The original tool replies return to the chat service |
| 11 | The chat service checks each hash and date. It shows only the parts that pass, with their sources |

If one part fails, the analyst still gets the other part and a note about what is missing.

## Assistant on Google Cloud

[![Assistant on Google Cloud](../architecture/diagrams/llm-deployment.png)](../architecture/diagrams/llm-deployment.svg)

This is the prepared release. Its parts were tested on a local Kubernetes cluster and in Docker. It has not run in the cloud yet.

| Flow | What happens |
| --- | --- |
| **Analyst** (blue) | NGINX checks the login and limits repeated questions. The rest is the same path as above |
| **Knowledge index** (green) | The documents are packed in the RAG image. An Airflow job splits them into passages, calculates their vectors and saves both. DataHub records where each passage came from. A new index goes live only after its checks pass |
| **Developer** (orange) | A Jenkins job tests the code, builds an image, stores it and installs the new version. It then checks the running service. If the check fails, it puts the old version back |

Supporting parts:

| Part | Job |
| --- | --- |
| Redpanda and two stream writers | Save customer feature updates for history and for fast lookup. Only test events use them today |
| KEDA, kagent and Substrate | Scale the agent workers, run the agents, and keep each one in a sandbox |
| Agent registry | Lists the agents and their versions |
| Telemetry | Dashboards, logs and traces |
| External Secrets | Copies secrets from Google Secret Manager into the cluster |
| Bucket | Holds the model files and the verified feature files |

Feast is a library inside the services, so it has no box of its own.

## What is proven

| Behavior | Proven locally | Still needs the cloud run |
| --- | --- | --- |
| Data pipelines, checks and lineage | [L02](l02-mini-coursework-evidence.md) | Nothing. This part stays local |
| Knowledge index with real DataHub | [L03](l03-rag-knowledge-evidence.md) | The same job on the cluster |
| All four chat questions with real agents and a real model | [L04](l04-drift-agents-evidence.md) | The same questions through the public address |
| Tests, coverage, mutation score, two novel ideas | [L05](l05-tests-experiments-evidence.md) | Load test, model speed-up and the two A/B tests |
| Login, rate limit, sandbox network, worker scaling | [L06](l06-release-evidence.md), each part alone | All parts together, with several nodes |
| Six Jenkins jobs, Terraform and Ansible | [L06](l06-release-evidence.md), syntax and builds only | Every real run |

## Limits

1. **The data platform runs only locally.** The cloud release holds the assistant and its own Airflow, DataHub and stores. It has no Spark, Flink, Trino, Pinot or MinIO.
2. **The generator writes the feature files, and Spark checks them.** The files do not come out of the Spark job itself.
3. **No real source feeds the feature stream.** The two writers work with test events, and no answer uses the values they save.
4. **The model answers one question at a time.** More agent workers do not make it faster. A question for both agents took up to 253 seconds on one computer.
5. **Drift shows that a distribution changed.** It does not show why.
6. **One zone and one operator are not full high availability.** A zone failure stops the assistant.

## More detail

- [Five key classes](llm-key-classes.md)
- [Data platform in detail](../architecture/diagrams/detailed-architecture.svg)
- [How to edit the diagrams](../architecture/diagrams/README.md)
- [Glossary](../CONTEXT.md)
