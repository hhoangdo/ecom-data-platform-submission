# L07 local rehearsal

This run shows that the README commands work on one Windows computer. It is not cloud proof.

| Check | Result | Files |
| --- | --- | --- |
| Data generator, small data set | Passed | [Output](quick-generator.txt) |
| Gold tables and their checks | 136 of 136 passed | [Output](quick-dbt.txt) |
| Offline tests | 2,200 passed, 0 failed | `pytest-*.txt`, made with [this script](run_offline_tests.sh) |
| Start the assistant, then its runtime check | Passed | [Output](live/start.txt) · [Details](live/verify.json) |
| Four chat questions | All passed on the first try | [Summary](live/ask.txt) · [Answer check](live/answer-check.txt) |

The README used a dbt command that no longer worked: four drift models need date settings that it did not pass. The [failed run](quick-dbt-old-readme-command.txt) is kept. The README, the Makefile and two deliverables now use the working command.

| Question | Seconds | Answer |
| --- | --- | --- |
| [Clarification](live/chat-clarification.json) | 0.1 | Asked for the dates |
| [Knowledge](live/chat-knowledge.json) | 132 | Definition and runbook, both with a source |
| [Drift](live/chat-drift.json) | 168 | PSI 0.120527 on April 30, 11,966 customers, and the customer snapshot |
| [Combined](live/chat-combined.json) | 250 | Both parts |

## Limits

- The tests left out two groups that need extra live services: `live_mcp` and `live_l05_citation_partial`. L04 and L05 ran them.
- The combined question took 250 of the allowed 300 seconds.
- The drift service reported "not ready" once, just after the start. It was ready 30 seconds later.
- The assistant tests ran on commit `868cc72`. The later commits changed documents, the `make build-dbt` command and the file check, not Python code. The other tests ran after those changes.
- The page captures in [shots](shots/) come from a local browser, not from GitHub.
