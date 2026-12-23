# Originality & provenance

- **Codebase:** written from scratch for this competition, starting October 2026. No source files were copied from earlier personal repositories (OrchestratorX, GuardrailAI, ProtoBridge, Agent Rehearsal) or from any third-party repository.
- **Architectural inspiration (ideas, not code):** deterministic policy gating and hash-chained audit logs from my earlier work in agent governance.
- **Dependencies and licences verified from installed package metadata on 27 October 2026:** Anthropic Python SDK (MIT), FastAPI (MIT), Pydantic (MIT), PyYAML (MIT), Uvicorn (BSD-3-Clause), HTTPX (BSD-3-Clause, dev only), and pytest (MIT, dev only).
- **E-invoice dependency licence VERIFIED on 5 November 2026 from installed package metadata:** defusedxml 0.7.1; `License: PSFL`, classifier `License :: OSI Approved :: Python Software Foundation License` (Python Software Foundation License). Checked with `python -c "import importlib.metadata as m; d=m.distribution('defusedxml'); print(d.version, d.metadata.get('License'), d.metadata.get_all('Classifier'))"`.
- **Data:** all invoices, vendors and purchase orders are synthetic. No real company or personal data.
- **AI assistance:** code drafted with AI coding assistants (Claude, Codex) under my direction; reviewed and tested by me.

_Update this file whenever a dependency, dataset or generated asset is added._
