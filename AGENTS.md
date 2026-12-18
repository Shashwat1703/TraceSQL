# TraceSQL working instructions

- Before significant work, read [PROJECT_STATE.md](PROJECT_STATE.md), [TASKS.md](TASKS.md), and the relevant project documentation. Run `git status` before making changes.
- Work on one approved task at a time. Follow the official lifecycle in order: Understand, Plan, Build, Test, Review, Document, Ship, Automate.
- Investigate and plan before implementing complex features. Explain alternatives and trade-offs and obtain owner approval before finalizing important technical decisions.
- Distinguish observed facts from owner reports, assumptions, and recommendations. Explain important findings in beginner-friendly language.
- Verify SQL behavior with adequate evidence before calling it correct. Write and execute relevant tests when implementation begins. Report actual command results and failures. Never weaken tests merely to obtain passing results.
- Never fabricate evidence, test results, model settings, or development history. Update project progress and relevant evidence after meaningful tasks.
- Never use confidential employer SQL, proprietary datasets, credentials, or production information. Use synthetic or approved public examples and keep machine-specific paths and private information out of public documentation.
- Use narrowly scoped permissions. Obtain explicit owner approval before committing, pushing, merging, or deploying.

## Code Review Rules

- Flag changes that hide unsupported SQL or present partial analysis as complete. Preserve the report and exit-status contracts when checks or bindings cannot be assessed.
- Flag debugger changes that alter the original SQL or its typed input snapshot, or change join multiplicity, NULL handling, or exact decimal reconciliation without an independently derived regression expectation.
- Flag changes that let public routes execute caller-supplied SQL or load uploaded data outside the approved public mode, or bypass worker isolation, admission limits, or deadlines.
