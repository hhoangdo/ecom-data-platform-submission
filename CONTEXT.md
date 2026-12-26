# Vina Bim Shop data operations

The project concerns an internal analyst's understanding of marketplace data and changes in its customer behavior measures.

## Language

**Data operations assistant**:
An assistant that helps an analyst consult metric definitions, data contracts and operational runbooks, and investigate measured changes in the corresponding data.
_Avoid_: Customer policy support assistant

**Analyst**:
The internal user investigating the meaning, quality and changing behavior of marketplace data.
_Avoid_: Shopper, customer support chatbot user

**Customer order frequency**:
A measure of how often a customer places orders within a stated observation window. The eligible orders, population and window are part of its metric definition.
_Avoid_: Lifetime order count, unless that is the explicitly chosen measure

**Data drift**:
A measured difference in a data distribution between a baseline and a later comparison period. It does not by itself establish a cause or a predictive model's performance.
_Avoid_: Root cause, model failure

**Customer snapshot**:
A customer's feature values at a recorded cutoff. The snapshot provides context about that customer for a drift investigation.

**Verified feature files**:
Customer features, labels and daily health values that a second, separate calculation has confirmed.

**Operational knowledge**:
Metric definitions, data contracts and runbooks that explain how an analyst should understand and investigate the marketplace data.
_Avoid_: Customer policy corpus

**Candidate index**:
A built collection of **operational knowledge** that is eligible for review before it is selected for live retrieval.

**Active index**:
The approved collection of **operational knowledge** selected for live retrieval by the **data operations assistant**.

**Knowledge citation**:
A reference that lets an **analyst** identify the exact passage and the document version that supports it.

**Model release**:
An exact model version offered to the **data operations assistant** for use or comparison.

**Release check**:
A test of real behavior after a new version starts, judged against known expected results.
_Avoid_: Health check, which shows only that a service responds

**Rollback drill**:
A planned bad release that shows the previous version returns and still passes its **release check**.

**Verified partial answer**:
An answer that keeps the parts whose evidence passed and names the part that is unavailable.
