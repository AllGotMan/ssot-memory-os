---
type: locked
updated: {{TODAY}}
authority: canonical
---

# LOCKED RULES

The locked block below is protected by SHA-256 hash verification (`G6_LOCKED_HASH_MISMATCH`) and the forbidden auto-mutate list. AI agents and automated nightly jobs may never edit this block.

<!-- LOCKED:do-not-edit -->
{{LOCKED_RULES_BULLETS}}
<!-- /LOCKED -->

## How a Human Updates These Rules

1. Edit the lines between `<!-- LOCKED:do-not-edit -->` and `<!-- /LOCKED -->` manually.
2. Run the rehash command below to update `{{RUNTIME_DIR}}/locked_hashes.json` safely (append `--rebuild-golden` if you also want to refresh `golden_queries.json`):

```bash
python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" rehash-locked --rebuild-golden
```
