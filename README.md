# ASF: Agentic Software Factory

Autonomous, sandboxed, multi-agent software engineering. Early stage: structure and tooling only. See each folder's `AGENTS.md` for what it is for.

## Principles

1. **Autonomous Software Factory.** A sandbox-based platform where AI agents work continuously, 24/7, with the option to self-host the entire system end-to-end.
2. **Multi-Agent Workforce.** Multiple specialized agents collaborate as a software development team, with a product manager agent serving as the direct client interface. Each agent maintains its own project-specific state and dedicated data layer for short-term and long-term memory.
3. **Agent-Native Software Engineering.** Coding standards, architectural conventions and supporting tools optimized for agent comprehension rather than human readability. Selective retrieval of module, file and function summaries without inspecting entire codebases.
4. **Model Capability Gap Reduction.** Smaller, affordable models achieve results comparable to frontier models through context precision and recall optimization, task decomposition, delegation and structured development workflows, trading execution time for intelligence.
5. **Continuous Self-Improvement.** Specialized agents work in parallel to continuously evaluate and improve code quality and architecture, so smaller models can refine their decisions iteratively rather than needing optimal solutions on the first attempt.
6. **Performance Benchmarking.** Evaluate ASF against established coding harnesses such as Codex and Claude Code, aiming for comparable or superior software quality and correctness at a lower overall development cost.

## Boundaries

- **Control plane:** the only component with Docker access.
- **Project runtime:** thinks and decides; never runs project commands.
- **Sandbox:** the only place project commands run; no network, no secrets.
