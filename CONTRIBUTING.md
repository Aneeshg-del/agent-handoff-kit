# Contributing

Keep changes small, standard-library-only, and free of paid API dependencies or telemetry.

## Workflow

1. Create a feature branch from `main`.
2. Make minimal, well-scoped edits with unit tests using temporary Git repositories (never modify user projects).
3. Run locally:
   ```sh
   python3 -m unittest discover -s tests -v
   python3 -m agent_handoff validate docs/HANDOFF.md
   python3 -m agent_handoff snapshot
   ```
4. Open a pull request against `main` with exact commands run, exit codes, limitations, and review notes. Do not merge or publish releases without maintainer approval.

Contributions are licensed under MIT (see [LICENSE](LICENSE)). Never commit credentials, personal data, private paths, or fabricated metrics.
