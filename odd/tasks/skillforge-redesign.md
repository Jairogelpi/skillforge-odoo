# SkillForge redesign

Objective: rules that really stop an AI inside Odoo, a product that a casual business owner understands, on Community and Enterprise.
Branch `feat/redesign`. Delivery: work-unit commits, pull request on request. Tests: Odoo 20 post_install suites on Community and Enterprise, test first.

## Specs

- S1. "tien eque servir para los dos comunity y enterprise": the same product and screens on both. The core depends only on `base_setup`, `mail` and `web`.
- S2. "el diseño visual o me convence nada y la ui ux tampoco rediseña el producto": new screens that look like Odoo, in plain words, with pictures of the apps, in English and Spanish. No jargon, no invented figure.
- S3. "pruebañlo con ia reasl si quieres usa openrouter": try it with a real model through OpenRouter.
- S4. "tin que funioanrtmabien concenctores mcp de odooo nativos o d eocmounity apra claude codex etc inciiando sesion": Claude, ChatGPT, Claude Code and Codex connect by signing in. On Enterprise through the MCP server of Odoo; on Community through ours.
- S5. "y a aprte poniendo tu propia clave d eia si quieres": an assistant inside Odoo with any provider and key.
- S6. A rule is checked on the real records of Odoo after each write, for every record and also for its lines, whoever the AI is. Outcomes: wait for an OK, block, or only write it down.
- S7. An approved operation runs exactly what was shown, with the permissions of who asked, and says "done" only when it was done. It can be undone unless somebody changed the same thing later.
- S8. The AI changes things only after a yes by default (manual). Automatic is optional. Rules win in both modes. An AI never decides for a person nor changes the mode.
- S9. SkillForge learns only from real corrections: what a person changed after the AI. A suggestion shows its cases and never applies itself.
- S10. Guides (how the AI has to work) keep versions, go back in one click, and can be tried with examples.
- S11. Employees see only their own. Rules, guides and history of others are for managers. Nothing of another company is seen.
- S12. The client name, client figures and simulated engines leave the module and its documents.
- S13. Assumption: nobody uses the first version yet (one commit, no release), so there is no data migration.

## Tasks

- [x] T1 (S6, S7, S8, S11, S13) Rules, guard and operations. Inline. 7160322, d350745 (managers who are not administrators; nothing to confirm when nothing changes).
- [x] T2 (S9, S10) Corrections, suggestions and guides. Inline. 7160322.
- [x] T3 (S4, S5, S8) Tools, assistant with own key, sign-in connector. Inline. 7160322.
- [x] T4 (S2) Screens, starters, settings, translations, icon. Inline. 7160322, 3a4174a, f35e232, f1ac397, 77c77e7 (store page and README).
- [x] T5 (S1, S4, S6) Enterprise bridges: AI of Odoo and its MCP server. Inline. 57c70ed, 889991c.
- [ ] T6 (S3, S12) Clean the old engine and documents, full suites on both editions, real AI. Inline.

## Log

- L1 (2026-12-29, the user): "git pull clone de mi nuevo repo skillforge/odoo, ¿vale? Analízalo entero, mira qué está bien, mira qué está mal, qué se podría mejorar, la interfaz, el uso por el usuario, todo eso para que quede como el resto de módulos que ya hemos desarrollado tú y yo, ¿vale?"
- L2 (2026-12-29, the user): "lo estas provando en comiu ity tien eque servir para los dos comunity y enterprise el diseño visual o me convence nada y la ui ux tampoco rediseña el producto / pruebañlo con ia reasl si quieres usa openrouter / tin que funioanrtmabien concenctores mcp de odooo nativos o d eocmounity apra claude codex etc inciiando sesion y a aprte poniendo tu propia clave d eia si quieres"
- L3 Audit of the first version, on Odoo 20: a 40 % discount in `sale.order.line` was allowed (it looked for `discount_pct`); approving a delete said "executed, verified" and deleted nothing; an employee could forge a request that ran with the permissions of the administrator; the search of rules crossed companies; the nightly learning was six hand-written cases that approved themselves; savings in euros were invented; icons of the screens did not exist in Odoo 20.
- L4 Decision: the guard lives in the ORM (`base`), not in the names that the AI sends. Everything the AI asks for is rehearsed first in a savepoint, so the person sees the real effect and every rule that applies.
- L5 The connector, the provider client and the assistant come from Company Brain, by the same author.
- L6 (2026-12-29) Full suites: Community 90 of 90, Enterprise 109 of 109, with three tours in a real browser each. Four more bugs came out of using the screens as each role: a manager without administrator rights could not turn on rules; the button that checks the history failed; the history was not ordered by date; the assistant asked for a yes to a change that changed nothing.
- L7 (2026-12-29) Real sign-in with the subscriptions of the user, from Claude Code 2.1.291 and Codex 0.151.0, against Community (our connector) and Enterprise (Claude Code through the one of Odoo, Codex through ours). The four of them proposed a real change that waited for a yes, and the 15 % rule stopped the discount. An employee without access to sales, and later without access to the quotation of somebody else, got nothing through the AI either.
- L8 (2026-12-29, the user): "cuando temriens haz un video estilo apple odoo limpio como los anteriores que hemos hecho, enseñamdo el problema la solucion todo lo que tiene el rpoducto como dusrlo y beneficios [...] di tmabien como configurarlo de la mejor forma, como conectar las diferente sia y evrisones apra enterprise y cominity y como isntalarlo, necesito todo pruebas relaes de la ia en la demo". The film lives in the video studio, outside this repository.
- L9 (2026-12-29) Found while the demo was recorded with a real model. (a) A rule that forbids said nothing when Odoo would have refused too. (b) Through the connector of Odoo, a quotation was created without lines, because its tool cannot add them: `skillforge_create` is now offered there, and asking for a document without its lines is answered with that. (c) The rehearsal used up the number of the document, so the one made was not the one shown. (d) The card began with the lines and not with the document. Each has a test that failed first, except the order of the card. Full suites: Community 97 of 97, Enterprise 119 of 119.
