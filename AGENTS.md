<!-- TRELLIS:START -->
# Trellis Instructions

These instructions are for AI assistants working in this project.

This project is managed by Trellis. The working knowledge you need lives under `.trellis/`:

- `.trellis/workflow.md` — development phases, when to create tasks, skill routing
- `.trellis/spec/` — package- and layer-scoped coding guidelines (read before writing code in a given layer)
- `.trellis/workspace/` — per-developer journals and session traces
- `.trellis/tasks/` — active and archived tasks (PRDs, research, jsonl context)

If a Trellis command is available on your platform (e.g. `/trellis:finish-work`, `/trellis:continue`), prefer it over manual steps. Not every platform exposes every command.

If you're using Codex or another agent-capable tool, additional project-scoped helpers may live in:
- `.agents/skills/` — reusable Trellis skills
- `.codex/agents/` — optional custom subagents

Managed by Trellis. Edits outside this block are preserved; edits inside may be overwritten by a future `trellis update`.

<!-- TRELLIS:END -->

## Local Computer Use Routing

- For Windows desktop applications, use the `mcp__node_repl` channel, initialize `@oai/sky`, and then select the target from `sky.list_apps()` / `sky.list_windows()` before capturing or acting.
- Do not use `cua_repl` to diagnose missing Windows applications in this environment. It is configured with `CUA_REPL_ENABLED_SURFACES="browser"`, so an empty desktop app list there is expected and does not mean the application, screenshot components, or Windows policy are missing.
- When this symptom recurs, consult `.trellis/workspace/yangxing/journal-1.md` before changing system settings or repairing Computer Use.
