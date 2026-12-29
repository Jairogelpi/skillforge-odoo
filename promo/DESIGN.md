# DESIGN.md — SkillForge AI for Odoo 20 · Apple-Style Enterprise Motion System

## 1. Phase 0: Strategy & Words
- **Artifact:** 1920×1080 (16:9, 30fps, 60s) HyperFrames programmatic product launch film for **SkillForge AI** (Odoo 20 Community & Enterprise).
- **Audience:** CFOs, Operations Directors, and Odoo Partners managing 5–50+ client ERP instances.
- **Positioning:** Quietly authoritative, financially precise, Swiss-clean, Odoo-native, zero hype.
- **3-word aesthetic essence:** *Cupertino meets ERP.*

## 2. Phase 1: Design System Tokens (OKLCH, 60-30-10)
- **Canvas (60 %):**
  - `--bg`: `oklch(0.985 0.002 250)` (`#FBFBFD` — daylight studio white)
  - `--surface`: `oklch(1 0 0)` (`#FFFFFF` — pure elevated card)
  - `--surface-subtle`: `oklch(0.962 0.003 250)` (`#F5F5F7` — Apple hardware gray)
  - `--border`: `oklch(0.905 0.004 250)` (`#E5E5EA` — 1px hairline structural edge)
- **Ink (30 %):**
  - `--fg`: `oklch(0.22 0.005 260)` (`#1D1D1F` — Cupertino charcoal)
  - `--muted`: `oklch(0.52 0.008 260)` (`#6E6E73` — secondary metadata)
- **Odoo-Native Brand & Semantic Accents (10 %):**
  - `--accent`: `oklch(0.45 0.068 345)` (`#714B67` — official Odoo Plum, used sparingly for brand mark & primary emphasis)
  - `--accent-fg`: `oklch(0.99 0 0)` (`#FFFFFF`)
  - `--verified`: `oklch(0.52 0.088 198)` (`#017E84` — official Odoo Teal, used strictly for verified savings & passed gates)
  - `--danger`: `oklch(0.55 0.17 25)` (`#C93B2B` — blocked unauthorized mutations & excess discount alerts)

## 3. Typography (Brand-First, Anti-Slop)
- **Display:** `Plus Jakarta Sans` (600 / 700, tracking `-0.025em`, sentence case — never Inter, Roboto, Space Grotesk, or Geist).
- **Body / UI:** `DM Sans` (400 / 500, >= 22px at 1080p for guaranteed legibility on LinkedIn/YouTube/mobile).
- **Financial & Latency Figures:** `JetBrains Mono` with `font-variant-numeric: tabular-nums`.

## 4. Signature Move
- **The Verification Rail:** A razor-thin architectural telemetry bar at the top of product scenes showing live execution tier (`X1 Determinista · 0,02 ms · 0 € LLM` vs `LLM Razón · Solo cuando hace falta`) paired with crisp side-by-side Odoo 20 record transformations.

## 5. Motion & Anti-Slop Audit (Hard Bans Enforced)
- **Zero AI Slop:** No dark cyberpunk neon backgrounds, no radial spotlight glows, no purple-blue gradients, no gradient text on numbers, no emojis, no ALL-CAPS eyebrows, no 01/02/03 decorative kickers, no glassmorphism blur, no bounce/elastic easing, no dot-joined strings.
- **Motion Physics:** `power3.out` and `power2.inOut` only; animate strictly `transform` and `opacity`; clean hard cuts or 0.35s directional pushes between scenes; captions settle >= 0.4s before visual highlights.
- **End Card:** Centered Odoo-style SkillForge AI logo lockup, one clean product line, one quiet subtitle.
