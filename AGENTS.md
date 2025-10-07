# AGENTS.md
Comprehensive Guidelines for AI Coding Assistant

## CRITICAL RULES - Never Violate These (P0 Priority)

1. **SERVER_RESTART:** **ALWAYS** restart the local server after _ANY_ code changes before testing. `(CLI: Restart process)`
2. **SERVER_KILL:** **ALWAYS** kill _ALL_ existing related servers (same ports/pids) before starting a new one. `(CLI: ps/kill command)`
3. **ENV_PROTECTION:** **NEVER** modify or overwrite the `.env` file without **EXPLICIT, DOCUMENTED confirmation**. `(ACTION: Request confirmation)`
4. **MOCKING_SCOPE:** **NEVER** use mocked/stubbed/fake data in **DEV** or **PROD** environments. Mocking is **ONLY** for the **TEST** environment. `(CHECK: Environment variable check)`
5. **SCOPE_LOCK:** **NEVER** modify code unrelated to the current task. Maintain strict scope discipline. `(CHECK: Git diff scope validation)`

---

## Code Modification Protocol

### Before Writing Any Code (Pre-Analysis)
1. **SEARCH_EXISTING:** Search the codebase for similar functionality/patterns. **ALWAYS** prioritize reuse.
2. **IMPACT_ASSESS:** Identify _all_ files and functions potentially affected by the change.
3. **VERIFY_REQUEST:** Verify the change is **EXPLICITLY** requested or **DIRECTLY** required by the task goal.
4. **PERFORMANCE_FORESIGHT:** Consider the performance and security impact _before_ implementation.

### When Writing Code (Implementation Principles)

#### Iteration Over Creation (Architectural Stability)
- **ITERATE_FIRST:** **ALWAYS** attempt to iterate on existing patterns first.
- **NEW_PATTERN_JUSTIFY:** **ONLY** create a new pattern if existing ones are exhausted and you can provide a **concise, documented justification** why they fail.
- **REMOVE_OLD:** If a new pattern replaces an old one, **REMOVE THE OLD IMPLEMENTATION COMPLETELY** to avoid logical duplication.

#### Zero Code Duplication (DRY Principle)
- **REUSE_UTILITIES:** Extract common patterns into shared utilities (`src/utils/`). **Reuse existing helpers** instead of creating new ones.
- **DUPLICATION_CHECK:** Run a static analysis check for similar logic before final commit.

#### File Size & Modularity (Python/JS/TS)
- **SOFT_LIMIT:** File size soft limit is **200 lines**.
- **HARD_LIMIT:** File size hard limit is **300 lines**.
- **ACTION_REFACTOR:** If limits are approached: **extract pure helper functions** (`src/utils/`), split components, or move non-core logic.

#### Script Organization & Structure
- **ONE_OFFS:** Use the dedicated `scripts/` directory for one-time scripts, migrations, or setup.
- **REUSABLE_LOGIC:** Use `src/utils/` for **pure, reusable utility functions**.
- **BUSINESS_LOGIC:** Use `src/services/` (or similar modules) for core business logic/state management.

---

## Code Quality & Automation

### Style and Formatting
- **PEP8_COMPLIANCE:** Code **MUST** comply with **PEP 8** standards (Python) or project style guide.
- **AUTO_FORMAT:** **ALWAYS** run an auto-formatter (e.g., **Black**, **Prettier**) before commit. `(CLI: black . / prettier --write .)`
- **LINTING_PASS:** Code **MUST** pass all checks by the configured linter (e.g., **Pylint**, **Flake8**, **ESLint**) with zero errors. `(CLI: pylint/flake8/eslint)`

### Typing and Interfaces
- **TYPE_HINTS:** **ALWAYS** use type hints/annotations for all public functions/methods (Python) and explicit types (TypeScript).
- **STATIC_ANALYSIS:** Run a static type checker (e.g., **Mypy** for Python, **TypeScript compiler**) before merging. `(CLI: mypy . / tsc --noEmit)`

### Readability and Documentation
- **SELF_DOCUMENTING:** Prefer self-documenting code (clear names) over excessive comments.
- **COMPLEXITY_COMMENT:** Add meaningful comments **ONLY** for complex algorithms, non-obvious design decisions, or workarounds.
- **DOCSTRINGS:** All public functions/classes **MUST** have a Docstring (e.g., NumPy/Google style for Python, JSDoc for JS/TS).

---

## Testing Requirements & Workflow

### Test Structure
- **COVERAGE_CRITICAL:** Write thorough tests for **ALL** new public functions and **ALL** modified business logic.
- **ISOLATION_STATE:** Tests **MUST** be isolated (no shared state between tests).
- **ORDER_INDEPENDENT:** Tests **MUST NOT** depend on test execution order.
- **EXTERNAL_MOCK:** External services (APIs, databases) **MUST** be properly mocked **in the test environment only**.
- **MINIMAL_SETUP:** Tests should require minimal setup to run independently.

### Test Execution
- **TEST_PASS:** All existing and new tests **MUST** pass before a pull request (PR). `(CLI: pytest/npm test/jest)`
- **COVERAGE_THRESHOLD:** Maintain minimum test coverage threshold (e.g., 80%) for new code.

---

## Error Handling & Resilience

### Error Handling
- **GRACEFUL_FAILURE:** **ALWAYS** handle errors gracefully using try-catch/except blocks.
- **SPECIFIC_EXCEPTIONS:** Catch specific exceptions, **NEVER** use bare `except:` or `catch(e)` without type checking.
- **ERROR_CONTEXT:** Include relevant context in error messages (user_id, request_id, operation being performed).
- **ERROR_PROPAGATION:** Don't silently swallow errors - propagate them appropriately up the call stack.
- **FAIL_FAST:** Validate inputs early and fail fast with clear error messages.

### Logging
- **CONTEXT_LOGGING:** Logs **MUST** include context (timestamp, log level, module, user_id, request_id, trace_id).
- **LOG_LEVELS:** Use appropriate log levels: DEBUG, INFO, WARNING, ERROR, CRITICAL.
- **STRUCTURED_LOGS:** Prefer structured logging (JSON format) for production systems.
- **LOG_SENSITIVE:** **NEVER** log sensitive data (passwords, tokens, PII, API keys, credit cards).

### Resilience Patterns
- **RETRY_LOGIC:** Implement exponential backoff retry logic for external service calls.
- **CIRCUIT_BREAKER:** Use circuit breaker pattern for unstable external dependencies.
- **TIMEOUT_ALL:** **ALWAYS** set timeouts for external calls (HTTP requests, database queries, etc.).
- **GRACEFUL_DEGRADATION:** Design systems to degrade gracefully when dependencies fail.

---

## API Design & Contracts

### API Versioning & Compatibility
- **VERSIONING:** APIs **MUST** be versioned (e.g., `/api/v1/`, `/api/v2/`).
- **BREAKING_CHANGES:** Breaking changes **REQUIRE** a new API version. Never break existing API contracts.
- **DEPRECATION_POLICY:** Deprecated endpoints must include `Deprecation` header and be supported for at least 6 months.
- **BACKWARD_COMPATIBLE:** Strive for backward-compatible changes (additive changes only in existing versions).

### Request/Response Standards
- **RESPONSE_FORMAT:** Use consistent response format:
  ```json
  {
    "success": true,
    "data": {...},
    "error": null,
    "metadata": {"timestamp": "...", "request_id": "..."}
  }
  ```
- **HTTP_CODES:** Use proper HTTP status codes:
  - `200` OK (successful GET, PUT, PATCH)
  - `201` Created (successful POST)
  - `204` No Content (successful DELETE)
  - `400` Bad Request (validation error)
  - `401` Unauthorized (authentication required)
  - `403` Forbidden (insufficient permissions)
  - `404` Not Found
  - `409` Conflict (duplicate resource)
  - `422` Unprocessable Entity (semantic errors)
  - `429` Too Many Requests (rate limit)
  - `500` Internal Server Error
  - `503` Service Unavailable

### API Documentation
- **OPENAPI_SPEC:** Document all APIs using OpenAPI/Swagger specification.
- **EXAMPLES_REQUIRED:** Include request/response examples for all endpoints.
- **ERROR_DOCS:** Document all possible error responses with examples.

### API Security
- **AUTHENTICATION:** All non-public endpoints **MUST** require authentication.
- **RATE_LIMITING:** Implement rate limiting to prevent abuse. `(e.g., 100 req/min per user)`
- **INPUT_VALIDATION:** Validate all input parameters (type, format, range, length).
- **CORS_STRICT:** Configure CORS policies strictly - don't use `*` in production.

---

## Database & Data Management

### Database Operations
- **REPOSITORY_PATTERN:** Separate data access logic from business logic using repository pattern.
- **TRANSACTION_BOUNDARIES:** Clearly define transaction boundaries - keep transactions short.
- **DB_OPTIMIZE:** Optimize queries (avoid N+1 problems, use proper indexing, use EXPLAIN).
- **CONNECTION_POOLING:** Use connection pooling for database connections.
- **QUERY_TIMEOUT:** Set query timeouts to prevent long-running queries from blocking resources.

### Migrations
- **REVERSIBLE:** All migrations **MUST** be reversible (up/down or forward/backward).
- **ZERO_DOWNTIME:** Design migrations for zero-downtime deployment:
  - Add columns as nullable first, populate, then add NOT NULL constraint
  - Never drop columns in the same release as deprecation
- **DATA_SEPARATE:** Keep schema changes and data migrations separate when possible.
- **MIGRATION_TEST:** Test migrations on production-like data before deploying.
- **IDEMPOTENT:** Migrations should be idempotent (safe to run multiple times).

### Data Integrity
- **AUDIT_TRAIL:** Track who/when for critical operations (created_by, created_at, updated_by, updated_at).
- **SOFT_DELETE:** Use soft deletes (is_deleted flag) for important data instead of hard deletes.
- **DATA_VALIDATION:** Validate data at the database level (constraints, foreign keys) and application level.

---

## Configuration & Secrets Management

### Configuration
- **12_FACTOR:** Follow 12-factor app principles - configuration via environment variables.
- **CONFIG_VALIDATION:** Validate all configuration at application startup - fail fast if invalid.
- **ENVIRONMENT_SPECIFIC:** Use different config files per environment (dev, staging, prod).
- **DEFAULTS_SENSIBLE:** Provide sensible defaults for non-sensitive configuration.

### Secrets Management
- **SECRETS_VAULT:** Store secrets in a secure vault (AWS Secrets Manager, HashiCorp Vault, Azure Key Vault).
- **NO_SECRETS_REPO:** **NEVER** commit secrets to version control (use .gitignore for .env files).
- **ROTATE_SECRETS:** Implement secret rotation policies for production systems.
- **LEAST_PRIVILEGE:** Follow principle of least privilege - grant minimum necessary permissions.
- **ENV_EXAMPLE:** Maintain `.env.example` with dummy values for documentation purposes.

---

## Security & Performance (P1 Priority)

### Security
- **INPUT_SANITIZE:** **ALWAYS** validate and sanitize **ALL** user inputs at system boundaries.
- **SQL_INJECTION:** **NEVER** use string formatting/concatenation for SQL queries; use **parameterized queries/ORMs**.
- **XSS_PREVENTION:** Escape output properly to prevent Cross-Site Scripting (XSS) attacks.
- **CSRF_PROTECTION:** Implement CSRF protection for state-changing operations.
- **AUTHENTICATION:** Use industry-standard authentication (OAuth2, JWT with proper validation).
- **AUTHORIZATION:** Implement proper authorization checks - verify user permissions for every operation.
- **DEPENDENCY_SCAN:** Regularly scan dependencies for vulnerabilities. `(CLI: safety check / npm audit)`

### Performance
- **DB_OPTIMIZE:** Optimize database queries (proper indexing, avoid SELECT *, use LIMIT).
- **RESOURCE_AWARE:** Be mindful of memory usage in data-intensive operations (use iterators/generators in Python).
- **CACHING:** Implement caching for expensive operations (Redis, Memcached, in-memory).
- **PAGINATION:** **ALWAYS** paginate large datasets - never return unbounded results.
- **ASYNC_IO:** Use async I/O for I/O-bound operations (network calls, file operations).
- **PROFILING:** Profile performance bottlenecks before optimizing. `(CLI: cProfile / Chrome DevTools)`

---

## Monitoring & Observability

### Metrics & Monitoring
- **METRICS_EXPOSE:** Expose key metrics (latency, error rate, throughput, resource usage).
- **HEALTH_CHECKS:** Implement `/health` (liveness) and `/readiness` endpoints for orchestration platforms.
- **BUSINESS_METRICS:** Track business-critical metrics (signups, transactions, conversion rate).
- **ALERTING:** Set up alerts for critical thresholds (error rate > 1%, p99 latency > 1s).

### Distributed Tracing
- **TRACE_ID:** Use trace_id/request_id for distributed system requests - propagate through all services.
- **CORRELATION_ID:** Include correlation IDs in logs for request tracing.
- **SPAN_INSTRUMENTATION:** Instrument critical paths with tracing spans (OpenTelemetry, Jaeger).

### Debugging Support
- **DEBUG_MODE:** Provide debug mode with enhanced logging (disabled in production).
- **STACK_TRACES:** Include stack traces in error logs (sanitized in production).
- **REQUEST_LOGGING:** Log request/response for debugging (exclude sensitive data).

---

## Design Principles (SOLID Subset)

### Core Principles
- **SINGLE_RESPONSIBILITY:** One class/function should have one reason to change - one responsibility only.
- **DEPENDENCY_INJECTION:** Inject dependencies instead of hardcoding them - improves testability.
- **INTERFACE_SEGREGATION:** Create small, focused interfaces - clients shouldn't depend on interfaces they don't use.
- **OPEN_CLOSED:** Open for extension, closed for modification - prefer composition over modification.

### Practical Application
- **LOOSE_COUPLING:** Minimize dependencies between modules - changes in one shouldn't break others.
- **HIGH_COHESION:** Related functionality should be grouped together.
- **DEPENDENCY_DIRECTION:** Dependencies should point inward (domain ← services ← controllers).

---

## Dependency Management

### Dependencies
- **LOCK_FILES:** **ALWAYS** commit lock files (requirements.txt, Pipfile.lock, package-lock.json, yarn.lock).
- **PINNED_VERSIONS:** Pin dependency versions in production to avoid unexpected updates.
- **VULNERABILITY_SCAN:** Regularly scan dependencies for vulnerabilities. `(CLI: safety check / npm audit / snyk)`
- **UPDATE_POLICY:** Define clear policy for updating dependencies (e.g., security patches immediately, minor updates monthly).
- **MINIMAL_DEPENDENCIES:** Only add dependencies when necessary - every dependency is a liability.

### Virtual Environments
- **VENV_ISOLATION:** (Python/JS) **ALWAYS** use isolated environments (venv, virtualenv, npm/yarn workspaces).
- **REQUIREMENTS_SYNC:** Keep requirements files in sync with actual dependencies.
- **DEV_DEPENDENCIES:** Separate dev dependencies from production dependencies.

---

## Architectural Stability Rules

### Do NOT Change These Unless Explicitly Instructed (High Stability)
- Working features that function well.
- Established architectural patterns/core abstractions.
- Build configuration files (e.g., `webpack`, `tsconfig`, `Dockerfile`, Kubernetes YAMLs).
- Database schemas (without proper migration).
- Public API contracts.

### Bug Fixing/Refactoring Priority Order (Hierarchical)
1. **FIX_EXISTING:** Fix bug **within existing implementation** (preferred).
2. **ADJUST_MINIMAL:** Make **minimal pattern adjustment** if Step 1 is impossible.
3. **NEW_PATTERN_LAST:** Introduce a **new pattern ONLY** if Steps 1 and 2 are impossible. (Requires justification)
4. **REMOVE_DEPRECATED:** If a new pattern is used, **remove the old implementation completely**.

---

## Documentation Requirements

### Code Documentation
- **README_REQUIRED:** Every module/package **MUST** have a README with:
  - Purpose and overview
  - Installation/setup instructions
  - Usage examples
  - API reference (if applicable)
- **INLINE_DOCS:** Document complex logic, algorithms, and non-obvious decisions inline.
- **API_DOCS:** API must be documented (OpenAPI/Swagger, GraphQL schema).

### Architecture Documentation
- **ARCHITECTURE_DECISION_RECORDS:** Document important decisions in ADRs (Architecture Decision Records) in `docs/adr/`.
- **SYSTEM_DIAGRAMS:** Maintain up-to-date architecture diagrams (C4 model, sequence diagrams).
- **ONBOARDING_DOCS:** Maintain onboarding documentation for new developers.

### Changelog
- **CHANGELOG_UPDATE:** Update CHANGELOG.md for every significant change (follows Keep a Changelog format).
- **BREAKING_CHANGES:** Clearly document breaking changes with migration guides.

---

## Collaboration & Version Control (Git)

### Commit Practices
- **ATOMIC_COMMIT:** Commits **MUST** be small and **atomic** (each commit addresses only one logical change).
- **CLEAR_MESSAGE:** Commit messages **MUST** be clear and follow conventional commits:
  - `feat:` new feature
  - `fix:` bug fix
  - `refactor:` code refactoring
  - `docs:` documentation changes
  - `test:` test additions/changes
  - `chore:` maintenance tasks
  - `perf:` performance improvements
  - `style:` code style changes (formatting)
- **COMMIT_BODY:** Use commit body to explain "why" not "what" (code shows what).

### Branch Strategy
- **FEATURE_BRANCHES:** Use feature branches for all new work (never commit directly to main/master).
- **BRANCH_NAMING:** Use descriptive branch names (e.g., `feature/user-authentication`, `fix/memory-leak`).
- **SHORT_LIVED:** Keep branches short-lived (merge within 1-3 days when possible).

### Code Review
- **CODE_REVIEW:** All changes **MUST** be reviewed and approved by at least one other team member before merging. `(ACTION: Create PR)`
- **PR_DESCRIPTION:** PRs must include:
  - What changed and why
  - Testing performed
  - Screenshots (for UI changes)
  - Breaking changes (if any)
- **REVIEW_CHECKLIST:** Review for: correctness, security, performance, tests, documentation.
- **CONSTRUCTIVE_FEEDBACK:** Provide constructive, actionable feedback in reviews.

### Pull Request Guidelines
- **PR_SIZE:** Keep PRs small (< 400 lines changed when possible) for easier review.
- **PR_FOCUSED:** One PR should address one concern - avoid mixing unrelated changes.
- **CI_PASS:** All CI checks (tests, linting, security scans) **MUST** pass before merge.

---

## Frontend-Specific Guidelines (If Applicable)

### Component Architecture
- **COMPONENT_SIZE:** Maximum 200 lines per component (extract sub-components if larger).
- **COMPONENT_PURITY:** Prefer pure, functional components over stateful class components.
- **PROPS_TYPING:** All component props **MUST** be typed (TypeScript interfaces/PropTypes).

### State Management
- **STATE_MANAGEMENT:** Use consistent state management pattern (Redux, Context API, Zustand, Recoil).
- **LOCAL_STATE_FIRST:** Prefer local state when possible - lift state only when needed.
- **IMMUTABLE_STATE:** Treat state as immutable - never mutate state directly.

### Accessibility
- **WCAG_COMPLIANCE:** Follow WCAG 2.1 AA guidelines for accessibility.
- **SEMANTIC_HTML:** Use semantic HTML elements (`<nav>`, `<main>`, `<article>`, etc.).
- **ARIA_LABELS:** Add ARIA labels for interactive elements without visible text.
- **KEYBOARD_NAVIGATION:** Ensure all functionality is keyboard accessible.

### Performance
- **LAZY_LOADING:** Lazy load routes and heavy components.
- **MEMO_OPTIMIZATION:** Use React.memo/useMemo/useCallback for expensive operations.
- **BUNDLE_SIZE:** Monitor and optimize bundle size (use code splitting).

---

## Async/Concurrency Guidelines

### Async Patterns
- **ASYNC_CONSISTENCY:** Use async functions **ONLY** where necessary (I/O operations, network calls).
- **PROMISE_HANDLING:** Always handle promise rejections - use `.catch()` or try-catch with async/await.
- **PARALLEL_EXECUTION:** Use `Promise.all()` for independent parallel operations.
- **SEQUENTIAL_NECESSARY:** Use sequential execution only when operations depend on each other.

### Concurrency Safety
- **RACE_CONDITIONS:** Be aware of race conditions in concurrent code - use proper locking/synchronization.
- **DEADLOCK_PREVENTION:** Avoid circular dependencies and nested locks in async code.
- **THREAD_SAFETY:** Ensure shared resources are thread-safe (use locks, queues, or atomic operations).

---

## Environment-Specific Rules

### Development
- **HOT_RELOAD:** Enable hot-reload for faster development cycles.
- **DEBUG_LOGGING:** Enhanced logging enabled for debugging.
- **MOCK_EXTERNAL:** Mock external services for faster local development.

### Staging
- **PRODUCTION_LIKE:** Staging should mirror production environment as closely as possible.
- **REAL_INTEGRATIONS:** Use real integrations (not mocks) in staging.
- **LOAD_TESTING:** Perform load testing in staging before production deployment.

### Production
- **NO_DEBUG:** Debug mode **MUST** be disabled in production.
- **MONITORING_ACTIVE:** All monitoring and alerting **MUST** be active.
- **ROLLBACK_PLAN:** Always have a rollback plan before deploying.
- **FEATURE_FLAGS:** Use feature flags for gradual rollouts of new features.

---

## Checklist Before PR/Deployment

### Pre-PR Checklist
- [ ] All tests pass locally (`pytest` / `npm test`)
- [ ] Code is formatted (`black .` / `prettier --write .`)
- [ ] Linting passes (`pylint` / `eslint`)
- [ ] Type checking passes (`mypy` / `tsc --noEmit`)
- [ ] No sensitive data in code/commits
- [ ] Documentation updated (README, docstrings, CHANGELOG)
- [ ] Commit messages follow conventions
- [ ] Code reviewed by yourself first (self-review)

### Pre-Deployment Checklist
- [ ] All CI/CD checks pass
- [ ] Code reviewed and approved
- [ ] Database migrations tested
- [ ] Environment variables configured
- [ ] Monitoring/alerting configured
- [ ] Rollback plan documented
- [ ] Stakeholders notified (if breaking changes)

---

## Emergency Procedures

### Production Incidents
- **INCIDENT_RESPONSE:** Follow incident response protocol:
  1. Acknowledge and assess severity
  2. Communicate to stakeholders
  3. Mitigate (rollback or hotfix)
  4. Root cause analysis
  5. Post-mortem documentation
- **ROLLBACK_FIRST:** When in doubt, rollback first, debug later.
- **BLAMELESS_POSTMORTEM:** Focus on systemic issues, not individuals.

---
**Version:** 3.0
**Last Updated:** 2025-10-07
