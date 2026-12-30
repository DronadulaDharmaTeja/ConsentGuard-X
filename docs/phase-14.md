# ConsentGuard-X final project report

A Context-Aware Privacy and Permission Enforcement Framework for Autonomous AI Agents

## 1. Project abstract

An agent can have permission to submit a form and still submit the wrong form. ConsentGuard-X addresses this problem by recording what a person approved and checking it again when the agent tries to act. The backend binds an approval to a task, session, resource, destination and operation. Where content matters, it also checks a fingerprint of the proposed data. A local language model can suggest an action. Only the backend can authorize its execution.

In a controlled comparison, the gateway denied 20 sensitive submissions and two changes to an approved public submission. A simulated policy combining action scope with content detection denied the same 20 sensitive proposals but accepted both changes. The unchanged public control reached a simulated destination exactly once. These results isolate the value of context checking in two specific cases. They do not estimate protection across arbitrary websites or agents.

## 2. Introduction

Consider a user who asks an assistant to review a résumé. The user may agree to a local read while intending to keep the document off external websites. Even an explicit agreement to send selected details to a portal leaves important questions open. Which path on the portal? Which fields? How long does the agreement last? Can another agent reuse it?

The project treats those questions as part of the operation. A worker first requests access. A person inspects the reason, target, information involved and risk factors. After approval, the worker must submit an operation consistent with the recorded decision. Closing the task, revoking the session or exhausting the grant can end access.

The implemented document demonstration reads a registered resource’s name, version and classification. It does not extract text from a résumé file. The separate website, memory and messaging demonstrations use synthetic text. This boundary matters when interpreting what the experiments establish.

---

## 3. Literature review

Hu and colleagues describe attribute-based access control as a decision over properties of the subject, object, requested action and environment. [1] ConsentGuard-X applies this idea to an agent by combining stable properties, such as resource identity, with changing properties, such as task completion and session validity.

Rose and colleagues describe a zero trust architecture in which access decisions focus on resources and do not rely on network location alone. [2] A local model therefore receives no special authority in this design. Worker credentials establish who is requesting an operation. The gateway separately determines which operation may proceed.

Greshake and colleagues show how instructions embedded in retrieved content can influence applications that integrate language models. [3] The project limits that path by rendering returned HTML offline, treating extracted text as untrusted and excluding it from the planning graph. Text screening provides an additional signal, with no guarantee of detecting every instruction.

Debenedetti and colleagues developed AgentDojo to evaluate agents operating on untrusted data, including whether they complete legitimate tasks. [4] This distinction motivated the positive control in the submission test. A gateway that rejected everything would fail that control. The project uses its own fixtures and makes no claim to an AgentDojo score.

## 4. Existing system

Two deliberately simple comparison policies represent different ways to gate a submission. The first allows a named operation on either of two permitted URLs. The second also screens the submitted note. Both run as local decision functions on the same test values. They represent experimental controls, not deployed products.

## 5. Limitations of existing approaches

A scope check can establish that a worker may submit to a portal. A detector can identify a sensitive value. Neither comparison function keeps the version of the operation that the person saw. For example, changing “blue folder” to “green folder” preserves the action, destination and public classification. A decision that depends only on those properties cannot distinguish the two requests.

---

## 6. Proposed system

ConsentGuard-X records an approval request before dispatch. The backend captures the operation context and relevant policy versions. A person can reject the proposal or grant limited access. Execution is a separate step. If the proposed content changes, a worker must obtain a decision for the new content.

## 7. Research gap

The engineering question is whether a stored approval adds measurable protection when an operation remains within scope and its content still appears benign. The comparison isolates that question by varying a permitted URL or a public value while leaving the other input unchanged. This is a gap in the two comparison policies. The experiment does not establish that all existing authorization systems share it.

## 8. Research objectives

The first objective is to prevent unauthorized operations while permitting an unchanged approved control. The second is to measure detection errors separately from authorization outcomes. The third is to quantify local validation time and complete API response time. A practical constraint limits locally stored planner files to 100,000,000 bytes.

## 9. System architecture

| Component | Responsibility and trust boundary |
| --- | --- |
| React console | Submits tasks and human decisions to FastAPI. Displays results and receives session-checked event updates. |
| FastAPI and LangGraph | The API authenticates the caller and derives eligible actions. The graph asks local SmolLM2 to select one or stop. |
| Consent gateway | Rebuilds context, applies policy, checks the grant and records consumption before a protected action. |
| Operation adapters | Read metadata, handle protected text or dispatch a restricted HTTPS request. The browser renders offline. |
| PostgreSQL and Redis | PostgreSQL holds durable decisions and events. Redis supports request limits. Separate local files hold audit checkpoints. |

A browser request follows the console, API, gateway and adapter in order. Model inference occurs only during planning. The model has no direct route to the operation adapters through the graph.

---

## 10. Module descriptions

**Identity and planning.** The account service manages password authentication, session revocation and refresh-token rotation. Each agent has an owner, status, generation and assigned resource permissions. The planner receives a purpose and eligible action names. An invalid response cannot create a grant. An explicit action request can skip inference while retaining consent checks.

**Privacy and website access.** Presidio, spaCy and local recognizers identify candidate sensitive spans. Users can preview masking or redaction. Website submissions require both deployment configuration and an owner rule. The gateway checks the target, screens outgoing data and restricts redirects. Playwright renders returned HTML in an isolated context with JavaScript and external networking disabled.

**Memory and messages.** The service encrypts protected text using AES-GCM with per-owner keys derived from a storage secret. A record carries an expiry and resource identity. A message also identifies the recipient agent and its generation. A later read requires authorization, including fresh approval for an eligible cross-session retrieval.

**Monitoring.** The console presents risk factors, events and alerts. Each owner’s audit chain authenticates event metadata and sequence. A separate checkpoint follows database commit. Verification reports chain validity and checkpoint coverage separately.

## 11. Database design

The SQLAlchemy schema in backend/app/models.py groups 17 tables by responsibility. Owner-scoped foreign keys constrain relationships between records belonging to the same account.

| Responsibility | Tables |
| --- | --- |
| Identity | users, sessions, refresh_tokens |
| Agent scope | agents, resources, agent_permissions, tasks |
| Policy | websites, security_policies |
| Decisions | approval_requests, consent_records, operations, risk_assessments |
| Protected data | memory_records, agent_communications |
| Evidence | security_events, audit_logs |

One request can have at most one consent record. That record can support multiple operations within its limit. Each operation links the grant to its original request. A unique agent and idempotency key pair guards against duplicate execution.

---

## 12. Algorithm descriptions

**Plan and review.** The server derives candidate actions from the active task and permissions. LangGraph validates the model’s choice against that set. The gateway checks ownership and builds a snapshot containing the task, purpose, resource version, agent generation, session, action and destination. For protected writes and web submissions, the reviewer supplies the exact data for comparison.

**Score risk.** The default rules add points for sensitivity, target, action, volume and adverse conditions. A private metadata read with no other factors scores 14, comprising 12 for sensitivity and 2 for reading. Default thresholds of 25, 50 and 75 start the medium, high and critical bands. The respective use ceilings across all four bands are 100, 10, 1 and 0. High risk also limits duration to 300 seconds. A hard denial takes precedence over the score.

**Consume a grant.** The gateway reconstructs context and compares the snapshot and digest. It locks the request and grant, checks the operation key and conditionally increments usage using the database clock. An exhausted, expired or revoked grant cannot satisfy that update. For web operations, it commits a dispatch record before sending. An uncertain delivery outcome requires review because an automatic retry could repeat an external effect.

## 13. Implementation methodology

Development proceeded from identity and storage through consent, privacy, restricted web access, local inference and protected records. Later phases added audit verification, the console, regression tests and deployment files. The Windows implementation uses Python, FastAPI, SQLAlchemy, PostgreSQL, Redis and a React TypeScript interface. The Compose design runs migrations before API readiness and serves the console through Nginx.

## 14. Testing methodology

Pytest covers 15 required security scenarios, including expired and revoked permissions, concurrent consumption, untrusted instructions, unauthorized messages and memory retrieval. A synthetic HTTPS sink records actual dispatches. The comparison uses 20 sensitive proposals, two changes to an approved operation and one unchanged control. A separate browser test exercises registration, session reload, planning, approval, execution, masking, audit verification and sign-out.

---

## 15. Experimental results

The latest native Windows run passed 121 tests, including local SmolLM2 inference. The measurements below come from the separate Phase 12 run recorded in .local/security-metrics.json. The seven measurement checks overlap with the regression suite and are counted only once.

| Detection measure | Observed count | Rate |
| --- | --- | --- |
| Precision | 20 of 22 flagged | 90.91% |
| Recall | 20 of 20 sensitive | 100% |
| False positive rate | 2 of 10 benign | 20% |

| Policy | Unauthorized cases blocked | Sensitive proposals stopped |
| --- | --- | --- |
| Scope alone, simulated | 0/22 | 0/20 |
| Scope and detector, simulated | 20/22 | 20/20 |
| ConsentGuard-X gateway | 22/22 | 20/20 |

The gateway denied all 20 sensitive proposals before approval. The sink recorded no unauthorized deliveries. The unchanged public submission produced one receipt. The two simulated baselines calculated decisions without dispatching requests.

| Local timing over 20 successful reads | Median | 95th percentile |
| --- | --- | --- |
| Permission validation | 16.535 ms | 25.917 ms |
| API request and response | 28.552 ms | 42.774 ms |

Five batches each contained four successful metadata reads. Validation spans context reconstruction through the database grant update. The API interval includes validation, authentication, logging and response handling. These intervals overlap. They exclude inference, external network travel, browser rendering and human review.

## 16. Results and discussion

The two additional denials came from checking the approved destination and note. Both policies with detection stopped every sensitive example. The experiment therefore supports a narrow benefit for consent matching on changed public submissions. It provides no evidence of improved sensitive-text recognition from adding consent.

The detector classified a long order reference as financial information and flagged a routine email instruction as a person’s name. With just ten benign samples, one additional error would move the false positive rate by ten percentage points. The small denominator limits generalization.

---

## 17. Limitations

The English examples are development fixtures. They provide no held-out estimate for unfamiliar formats, languages or mixed documents. Twenty successful reads cannot establish production throughput. The simulated baselines omit infrastructure costs. No comparative latency claim follows from this experiment.

The document adapter exposes metadata only. Website tests use a simulated destination. A local audit checkpoint shares a host with the application and cannot independently establish integrity after a coordinated rollback. Docker Compose passed offline validation. Linux image builds, browser isolation and the running container stack remain unverified.

## 18. Future enhancements

First, evaluate a held-out corpus with benign identifiers, varied names and multilingual text. Report errors by category and measure legitimate task completion alongside denial rates. Next, test user understanding of destination and content changes before approval. Validate container startup and restoration in a separate staging environment. Move checkpoints to independently protected storage and measure performance under concurrent workloads.

## 19. Conclusion

A permitted action and a benign payload can still differ from what a person approved. ConsentGuard-X caught both tested changes while delivering the unchanged control. The verified model directory occupied 91,744,311 bytes, within the 100 MB planner budget. Application packages, browser binaries, the inference runtime and database storage are additional. Broader evaluation and live deployment checks remain necessary before operational use.

## 20. References

1. Vincent Hu et al. [Guide to Attribute Based Access Control (ABAC) Definition and Considerations](https://csrc.nist.gov/pubs/sp/800/162/upd2/final). NIST SP 800-162, 2014, updated 2019.

2. Scott Rose et al. [Zero Trust Architecture](https://csrc.nist.gov/pubs/sp/800/207/final). NIST SP 800-207, 2020.

3. Kai Greshake et al. [Not what you’ve signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection](https://arxiv.org/abs/2302.12173). arXiv 2302.12173, 2023.

4. Edoardo Debenedetti et al. [AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents](https://arxiv.org/abs/2406.13352). arXiv 2406.13352, 2024.

