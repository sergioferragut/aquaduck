# Platform

## Technical posture
- The project is intentionally scaffolded in a lightweight, framework-agnostic way.
- No application runtime has been chosen yet, so the first implementation should stay simple until the product direction is clearer.
- When the first feature is scoped, the stack can be chosen to match the need rather than forcing a premature architecture.

## Repository conventions
- Keep secrets out of source control.
- Prefer environment variables and local configuration over hardcoded values.
- Favor small modules and clear boundaries as the codebase grows.
