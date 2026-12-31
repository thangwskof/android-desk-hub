---
name: frontend-design-system
description: >-
  Enforces the unified DESIGN.md token system (IBM Carbon 2x spacing, Apple HIG
  visual hierarchy & concentric geometry, Material Design 3 breakpoints) and runs
  a mandatory real-render screenshot visual QA loop whenever creating or editing
  any frontend HTML/CSS/UI file in this project.
---

# Frontend Design System & Visual QA Skill

Use this skill **before and after** every frontend creation or modification in `ai-token-dashboard`.

## Mandatory Workflow

### 1. Read the Design Spec First
Before editing any `.html`, `.css`, or UI template:
1. Read [DESIGN.md](../../../DESIGN.md) at the project root.
2. Confirm every spacing, border-radius, color, surface layer, and font-size value comes strictly from the `:root` CSS custom properties defined in `DESIGN.md`.
3. Never introduce magic numbers (`5px`, `7px`, `9px`, `13px`, hardcoded hex colors outside `:root`, or `backdrop-filter: blur`).

### 2. Implement with Unified Tokens
- Keep the layout zero-dependency (pure HTML5 + CSS3 + Vanilla JS + Inline SVG).
- Apply `font-variant-numeric: tabular-nums` on every live numeric readout.
- Maintain `used% + remaining% == 100%` integer consistency.
- Ensure concentric border radii (`--r-lg` outer card containing `--r-md` inner wells separated by `--sp-3`/`--sp-4`).
- Support all 3 Material Design 3 window classes:
  - `Compact` (`< 600px` portrait mobile)
  - `Medium Landscape` (`600px–839px` & `height ≤ 450px` — vivo V2134 desk cockpit)
  - `Expanded / Desktop` (`≥ 840px`)

### 3. Static Token Audit & Real Render Screenshot Verification
After saving frontend changes, run the verification script:
```bash
./.agents/skills/frontend-design-system/scripts/visual_check.sh
```
This script:
1. Audits `index.html` for forbidden patterns (`backdrop-filter`, external CDN links, inline hardcoded hex colors outside `:root`).
2. Reloads `http://127.0.0.1:8787` on the connected Android monitor (`vivo V2134`) via ADB (if connected) and captures a fresh screenshot to `/tmp/ai_dashboard_qa.png` (or a specified path).

### 4. Inspect Screenshot & Auto-Fix Loop
Open the captured screenshot with `read_file` (`MediaResolution: high`) and grade against all 5 `DESIGN.md` Visual QA gates:
1. **Framing & Safe Area:** Zero clipped text/edges at top, bottom, left, or right; fits 100% on one landscape screen without scrolling.
2. **Alignment & Symmetry:** Left and right provider cards, ring gauge centers, and bottom dock align cleanly on the 8px grid.
3. **Visual Hierarchy:** 1-second glanceability (`Hero %` > `Provider` > `5H / Weekly` > `Reset & Metadata`).
4. **Whitespace & Contrast:** No text collisions, generous breathing room, crisp contrast on dark AMOLED surfaces.
5. **Mobile Fit:** Touch targets readable, no horizontal overflow, zero visual conflict across components.

If **any** issue is detected:
- Fix the CSS/markup strictly using `DESIGN.md` tokens.
- Re-run `visual_check.sh` and re-inspect the new screenshot until all 5 gates pass cleanly.
