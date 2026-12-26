# Contributing

Thank you for looking at Phantom. Bug reports and small fixes are welcome. For something
bigger, please open an issue first, so that no work is wasted.

1. Set the project up as described in the [README](../README.md#run-it).
2. Make your change on a branch. Name commits like the ones already there:
   `fix(guides): …`, `feat(web): …`, `docs: …`.
3. Run the checks. GitHub runs them again on your pull request.

   ```bash
   cd apps/api && uv run pytest && uv run ruff check . && uv run ruff format --check .
   cd apps/web && pnpm lint && pnpm exec tsc --noEmit && pnpm build
   ```

**Please do not change the study files.** The checker, its questions, the cases and the saved
answers under `apps/api/evals/drift` are locked by fingerprints, because a result is only worth
something if nothing changed afterwards. The study refuses to run if one of them is edited.
