# agentic-hooks

Shared Claude Code hooks: edit guard by session role, notification sounds. This repository is a single-plugin Claude Code marketplace. Each project that wants these shared settings mounts it as a git submodule under `.claude/shared/hooks` and enables the plugin in its `.claude/settings.json`, so the same content is available in every project without copying files. Project-specific hooks stay in the project's own `.claude/` directory; only content that applies to all projects belongs here.

Install from GitHub with a marketplace add and install:

```
/plugin marketplace add Tesla2000/agentic-hooks
/plugin install agentic-hooks@agentic-hooks
```

Or mount it as a submodule and point the project settings at it:

```bash
git submodule add -b main git@github.com:Tesla2000/agentic-hooks.git .claude/shared/hooks
```

```json
"extraKnownMarketplaces": {"agentic-hooks": {"source": {"source": "directory", "path": "./.claude/shared/hooks"}}},
"enabledPlugins": {"agentic-hooks@agentic-hooks": true}
```

After changing this repository, bump `version` in `.claude-plugin/plugin.json` and run `claude plugin marketplace update agentic-hooks` so the plugin cache picks up the change.
