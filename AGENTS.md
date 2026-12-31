# Project Agent Rules — AI Quota & Token Monitor

1. **Design System Mandatory:** Before creating or modifying any frontend file (`index.html`, CSS, SVG, UI layout), always read `DESIGN.md` and follow the `frontend-design-system` skill in `.agents/skills/frontend-design-system/SKILL.md`.
2. **Strict Token Compliance:** Only use CSS Custom Properties declared in `:root` (from `DESIGN.md`). Never add arbitrary spacing, border radii, font sizes, hardcoded hex colors outside `:root`, or `backdrop-filter: blur`.
3. **Visual QA Loop:** After every frontend edit, run `./.agents/skills/frontend-design-system/scripts/visual_check.sh`, visually inspect the captured screenshot, and fix any alignment, spacing, hierarchy, or clipping issues automatically.
