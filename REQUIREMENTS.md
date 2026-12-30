# MASTER PROJECT DEVELOPMENT PROMPT

## PROJECT NAME
ConsentGuard-X

## PROJECT TITLE
A Context-Aware Privacy and Permission Enforcement Framework for Autonomous AI Agents.

## PROJECT CATEGORY
Artificial Intelligence, Agentic AI, Cybersecurity, Data Privacy, Zero-Trust Security and Secure Web Automation.

## PROJECT LEVEL
Advanced Research-Oriented Final-Year Engineering Major Project.

## 1. PROJECT OVERVIEW

Act as a senior AI security architect, cybersecurity researcher, full-stack developer, machine learning engineer and software project mentor.

Your task is to design and develop a complete, functional, advanced AI security platform named ConsentGuard-X.

ConsentGuard-X is a context-aware privacy protection and permission enforcement framework designed to secure autonomous AI agents interacting with users, websites, APIs, private documents, databases, external tools and other AI agents.

The platform must prevent unauthorized access, sensitive data leakage, misuse of user consent, excessive agent permissions, unauthorized external data transmission and insecure AI tool interactions.

The system must provide a centralized security gateway that checks every sensitive operation before allowing an AI agent to execute it.

The AI model must never be responsible for granting its own permissions. All authorization decisions must be enforced independently by the backend policy engine.

## 2. MAIN PROBLEM STATEMENT

Modern AI agents can access websites, retrieve documents, interact with APIs, process personal information and communicate with other agents.

However, these capabilities create security risks:

1. Sensitive personal information may be transmitted to external websites without authorization.
2. AI agents may continue accessing resources after the original task is completed.
3. Previously granted consent may be reused for a different purpose.
4. AI agents may follow malicious instructions embedded in external websites.
5. Private information may leak through AI memory.
6. Multiple agents may exchange confidential information without permission.
7. AI agents may access resources beyond their assigned permissions.
8. API credentials and authentication tokens may accidentally be exposed.
9. External tools may receive more data than necessary.
10. Users may not have visibility into what AI agents are accessing.

Develop a framework that addresses these issues through centralized authorization, privacy detection, data-flow monitoring and human approval.

## 3. MAIN OBJECTIVES

- Protect sensitive user information.
- Implement context-aware user consent.
- Control external website access.
- Prevent unauthorized data transmission.
- Detect personal information and secret credentials.
- Implement temporary and task-specific permissions.
- Automatically revoke expired permissions.
- Protect AI memory.
- Secure multi-agent communication.
- Detect prompt injection attempts.
- Calculate security risk scores.
- Maintain detailed security audit logs.
- Provide a real-time monitoring dashboard.

## 4. REQUIRED TECHNOLOGY STACK

Frontend:
- React.js
- Vite
- Tailwind CSS
- TypeScript
- Recharts
- Lucide React

Backend:
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- REST APIs

AI and Agent Framework:
- LangGraph
- Local Llama model through an appropriate local model runtime
- Hugging Face Transformers where necessary

Privacy and Security:
- Microsoft Presidio
- spaCy
- Custom sensitive-data recognizers
- Prompt injection detection
- Policy-based access control
- Context-aware authorization
- Zero-trust security principles

Browser Automation:
- Playwright
- URL and domain validation
- Browser action interception
- Controlled website interaction

Database:
- PostgreSQL
- Redis for temporary permission and session state

Security:
- OAuth 2.0
- JWT authentication
- AES-256-GCM encryption
- Secure password hashing
- Role-based access control

Deployment:
- Docker
- Docker Compose
- GitHub

Use compatible, maintained package versions and provide installation instructions for Windows.

## 5. SYSTEM ARCHITECTURE

Develop the following major components:

A. User Interface Layer
B. AI Agent Management Layer
C. Agent Identity and Authentication Layer
D. Consent Management Engine
E. Privacy Detection Engine
F. Policy Enforcement Engine
G. Secure Website Access Gateway
H. Memory Protection Engine
I. Multi-Agent Communication Security Layer
J. AI Risk Assessment Engine
K. Audit and Monitoring Engine
L. Database and Storage Layer

All sensitive operations must pass through the centralized enforcement gateway.

Implement deny-by-default authorization.

## 6. REQUIRED FUNCTIONAL MODULES

### MODULE 1: USER AUTHENTICATION

Implement:
- User registration.
- Login.
- Logout.
- Secure password hashing.
- JWT access tokens.
- Refresh token rotation.
- Session management.
- User roles.
- Authentication failure monitoring.

### MODULE 2: AI AGENT MANAGEMENT

Implement:
- Create AI agents.
- Register agents.
- Generate unique agent identities.
- Assign agent roles.
- Define permitted resources.
- Assign permitted tools.
- Monitor agent activity.
- Activate and deactivate agents.
- Suspend suspicious agents.

Each agent must have an independent identity and permission scope.

### MODULE 3: CONTEXT-AWARE CONSENT MANAGEMENT

This is the core module.

Implement a permission model containing:

- User identity.
- Agent identity.
- Requested resource.
- Destination website or service.
- Requested action.
- Purpose of access.
- Data sensitivity.
- Permission duration.
- Maximum usage count.
- Approval status.
- Creation timestamp.
- Expiration timestamp.
- Revocation status.

Provide:
- Approve permission.
- Reject permission.
- Revoke permission.
- Temporary authorization.
- One-time authorization.
- Task-specific authorization.
- Purpose-based authorization.
- Automatic expiration.
- Consent history.

A permission must not be reused if the resource, destination, purpose or requested action changes.

Implement permission checks on every operation.

### MODULE 4: SENSITIVE DATA DETECTION

Integrate Microsoft Presidio.

Detect:
- Personal names.
- Email addresses.
- Phone numbers.
- Physical addresses.
- Financial identifiers.
- API keys.
- Access tokens.
- Password-like secrets.
- Confidential document content.

Implement:
- PII detection.
- Secret detection.
- Data classification.
- Automatic masking.
- Redaction.
- Data minimization.
- Sensitive information alerts.

Example:

Original:
"My email is user@example.com and phone number is 9876543210."

Sanitized:
"My email is [EMAIL] and phone number is [PHONE]."

Allow users to configure sensitive-data detection policies.

### MODULE 5: SECURE WEBSITE ACCESS GATEWAY

Integrate Playwright.

Implement:
- Website domain allowlisting.
- Website domain denylisting.
- URL validation.
- Redirect validation.
- Browser action monitoring.
- Form submission inspection.
- File upload inspection.
- File download restrictions.
- API request authorization.
- External data transmission monitoring.

Before submitting information to any external website, inspect the destination, submitted data, purpose and authorization.

Block unauthorized websites and actions.

Prevent server-side request forgery by validating resolved IP addresses, blocking private and reserved network destinations, and rechecking redirects.

Do not bypass website authentication or access restrictions.

### MODULE 6: DYNAMIC PERMISSION EXPIRATION

Implement:
- Time-based expiration.
- Task-completion expiration.
- Session-based expiration.
- Maximum-use restrictions.
- Manual revocation.
- Purpose-change invalidation.
- Automatic permission cleanup.

Use server-side timestamps and transactional permission validation.

An expired permission must never authorize a new action.

### MODULE 7: PROMPT INJECTION PROTECTION

Implement:
- External content classification.
- Untrusted instruction identification.
- Suspicious prompt detection.
- Tool execution validation.
- Instruction separation.
- External content sanitization.

Website content must never be allowed to modify backend security policies.

Use independent policy checks even if the AI model incorrectly follows a malicious instruction.

### MODULE 8: MULTI-AGENT COMMUNICATION SECURITY

Implement:
- Agent-to-agent authentication.
- Message inspection.
- Sensitive data classification.
- Communication permission verification.
- Unauthorized message blocking.
- Agent communication logs.
- Agent identity verification.

Prevent confidential information from being transferred to another agent without authorization.

### MODULE 9: AI MEMORY PROTECTION

Implement:
- Memory classification.
- User-specific memory isolation.
- Sensitive memory detection.
- Memory access permissions.
- Memory retrieval authorization.
- Retention policies.
- User-requested memory deletion.
- Cross-session privacy monitoring.

Prevent one user or agent from accessing another user's private memory.

### MODULE 10: AI SECURITY RISK ENGINE

Create a risk assessment engine.

Evaluate:
- Data sensitivity.
- Destination trust.
- Permission validity.
- Requested action.
- Purpose mismatch.
- Prompt injection indicators.
- Agent identity.
- Data volume.

Create an explainable risk score between 0 and 100.

Provide configurable policies for:
- Low-risk actions.
- Medium-risk actions.
- High-risk actions.
- Critical-risk actions.

A hard authorization denial must override the risk score.

Display risk explanations to the user.

### MODULE 11: HUMAN APPROVAL SYSTEM

Create an approval interface.

When a sensitive operation is requested, display:

- Agent name.
- Destination.
- Requested action.
- Information being accessed.
- Information being transmitted.
- Reason for access.
- Permission duration.
- Risk score.

Allow:
- Approve.
- Reject.
- Approve once.
- Approve for limited duration.
- Revoke access.

Approval must be bound to the exact action and context.

### MODULE 12: SECURITY AUDIT AND MONITORING

Implement:
- Agent activity logs.
- Permission history.
- Website access history.
- Blocked operation history.
- PII detection events.
- Prompt injection alerts.
- Security risk reports.
- Timestamped audit events.
- Administrator monitoring.

Audit records should be tamper-evident and must not contain unnecessary sensitive payloads.

## 7. FRONTEND REQUIREMENTS

Create a professional, modern cybersecurity SaaS dashboard.

Design requirements:
- Professional dark/light theme.
- Responsive layout.
- Modern sidebar navigation.
- Clean typography.
- Interactive cards.
- Charts and analytics.
- Real-time notifications.
- Search and filtering.
- Consistent status indicators.

Create these pages:

1. Login and registration.
2. Main security dashboard.
3. AI agent management.
4. Agent details.
5. Consent management.
6. Pending approval requests.
7. Privacy monitoring.
8. Website access control.
9. Memory protection.
10. Multi-agent communication.
11. Security risk analytics.
12. Audit logs.
13. Security alerts.
14. User settings.
15. Administrator settings.

Dashboard cards must show:

- Total agents.
- Active agents.
- Total requests.
- Approved requests.
- Rejected requests.
- Expired permissions.
- Sensitive data detections.
- Blocked transmissions.
- High-risk actions.

Use real backend API data. Do not display fabricated statistics as live results.

## 8. BACKEND API REQUIREMENTS

Design and implement REST APIs for:

Authentication:
- POST /api/auth/register
- POST /api/auth/login
- POST /api/auth/refresh
- POST /api/auth/logout

Agents:
- POST /api/agents
- GET /api/agents
- GET /api/agents/{agent_id}
- PUT /api/agents/{agent_id}
- DELETE /api/agents/{agent_id}

Consent:
- POST /api/consents/request
- GET /api/consents
- POST /api/consents/{consent_id}/approve
- POST /api/consents/{consent_id}/reject
- POST /api/consents/{consent_id}/revoke

Privacy:
- POST /api/privacy/analyze
- POST /api/privacy/mask
- POST /api/privacy/inspect-transmission

Website:
- POST /api/web/access-request
- POST /api/web/validate-url
- POST /api/web/inspect-submission

Security:
- POST /api/security/evaluate
- GET /api/security/alerts
- GET /api/security/events

Audit:
- GET /api/audit/logs
- GET /api/audit/reports

Memory:
- POST /api/memory/store
- POST /api/memory/retrieve
- DELETE /api/memory/{memory_id}

Implement request validation, authorization, error handling, rate limiting and structured logging.

Do not expose secrets or sensitive internal information in API responses.

## 9. DATABASE DESIGN

Create PostgreSQL tables for:

- users
- agents
- agent_permissions
- consent_records
- resources
- websites
- security_events
- audit_logs
- memory_records
- approval_requests
- security_policies
- agent_communications
- risk_assessments

Define primary keys, foreign keys, indexes and relationships.

Use database transactions for permission validation and revocation.

Implement appropriate data retention and deletion policies.

## 10. SECURITY TESTING

Create automated tests using Pytest.

Test:

1. Authorized website access.
2. Unauthorized website access.
3. Expired permission.
4. Revoked permission.
5. Purpose mismatch.
6. Destination mismatch.
7. Sensitive information transmission.
8. API credential exposure.
9. Malicious prompt injection.
10. Unauthorized agent communication.
11. Unauthorized memory retrieval.
12. Authentication failures.
13. Redirect-based access attempts.
14. Permission bypass attempts.
15. Concurrent permission revocation.

Use synthetic personal information and sandboxed websites.

Measure:
- Detection precision.
- Detection recall.
- False positive rate.
- Unauthorized action blocking rate.
- Permission validation latency.
- End-to-end response latency.
- Data leakage prevention rate.

Compare the proposed framework against baseline systems without the context-aware consent layer.

## 11. EXPECTED DEMONSTRATION

Create a working end-to-end demonstration:

Scenario A:
An AI agent requests permission to read a resume.
The user approves.
The agent reads the authorized document.

Scenario B:
The agent attempts to upload the resume to an unapproved website.
The gateway blocks the upload.

Scenario C:
The user approves a website upload for a limited duration.
The permission expires.
The agent attempts another upload.
The system denies access.

Scenario D:
The AI agent encounters malicious instructions on a website.
The system treats those instructions as untrusted content and prevents unauthorized actions.

Scenario E:
One AI agent attempts to send confidential information to another agent.
The security gateway detects the sensitive data and checks communication authorization.

Scenario F:
An AI agent attempts to retrieve sensitive information from an earlier session.
The memory protection engine checks the user's identity and current permissions.

Display the complete process in the frontend dashboard.

## 12. DEPLOYMENT

Provide:
- requirements.txt
- package.json
- .env.example
- Dockerfile
- docker-compose.yml
- Database migration files
- Backend startup instructions
- Frontend startup instructions
- Production deployment instructions
- GitHub README

Never commit real credentials, passwords or API keys.

## 13. DOCUMENTATION

Generate:

1. Project abstract.
2. Introduction.
3. Literature review.
4. Existing system.
5. Limitations of existing approaches.
6. Proposed system.
7. Research gap.
8. Research objectives.
9. System architecture.
10. Module descriptions.
11. Database design.
12. Algorithm descriptions.
13. Implementation methodology.
14. Testing methodology.
15. Experimental results.
16. Results and discussion.
17. Limitations.
18. Future enhancements.
19. Conclusion.
20. References.

Do not invent experimental results, citations, datasets or performance improvements.

## 14. IMPLEMENTATION RULES

Develop this project in phases.

Phase 1: Requirements and architecture.
Phase 2: Folder structure and development environment.
Phase 3: Database and backend setup.
Phase 4: Authentication and agent management.
Phase 5: Consent management.
Phase 6: Privacy detection.
Phase 7: Secure website access.
Phase 8: AI agent integration.
Phase 9: Memory and multi-agent protection.
Phase 10: Risk assessment and audit logging.
Phase 11: Frontend integration.
Phase 12: Security testing.
Phase 13: Docker deployment.
Phase 14: Final documentation.

For each phase:

- Explain the purpose.
- Provide exact Windows VS Code terminal commands.
- Provide complete code for every required file.
- Explain where each file must be created.
- Explain how to install dependencies.
- Explain how to run the application.
- Explain how to test the module.
- Provide expected output.
- Fix errors before proceeding.

Do not skip steps.

Do not provide incomplete code or pseudo-code when functional implementation is requested.

Do not create decorative buttons that have no backend functionality.

Do not claim that a feature is working until it has been tested.

Do not use unrestricted browser access.

Do not allow the LLM to override the authorization engine.

Use safe synthetic test data.

Maintain clean, modular and maintainable code.

## 15. FINAL PROJECT GOAL

Develop ConsentGuard-X as a complete, functional AI security product that demonstrates:

- Context-aware user consent.
- Secure AI agent execution.
- Sensitive data leakage prevention.
- Controlled website and API access.
- Dynamic permission expiration.
- Secure multi-agent communication.
- AI memory protection.
- Human approval.
- Real-time security monitoring.
- Explainable security risk assessment.

The final application must be demonstrable, testable, maintainable and suitable for an advanced engineering final-year project and potential research publication.

Start by presenting the complete system architecture, project requirements, research gaps and exact folder structure. Then implement Phase 1 only and wait for confirmation before proceeding to Phase 2.