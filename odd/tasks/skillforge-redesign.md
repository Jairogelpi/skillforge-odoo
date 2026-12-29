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
- S12. The client name, client figures and invented results leave the module and its documents. (Until L10 it also said "simulated engines", and the whole layer that saves went away with them. That was a mistake: see S14.)
- S13. Assumption: nobody uses the first version yet (one commit, no release), so there is no data migration.
- S14. "el producto principal era como una capa de ahorro": saving on AI is the centre of the product. The rules, the permissions and the connectors support it.
- S15. A real meter: every answer of a model is written down with the tokens and the cost that the provider reports. Without a known price only the tokens are shown. No invented figure.
- S16. "tenía bastantes capas de ahorro, técnicas modernas de ahorro para la IA": they work inside the product and not only in tests: text already sent is not paid again (the conversation only grows at the end), the data goes compact, a quick model goes first and the main one follows when it gets stuck, old data is not sent for ever, and a question that has an answer kept is answered by Odoo without AI.
- S17. A saving in money is told only when it can be worked out from what the provider reported. What cannot be known is told as a count or as a percentage, and it says how it is worked out.
- S18. A limit of money for each month. It warns at 80 % and stops at 100 %.
- S19. An answer without AI is read live, with the permissions of whoever asks. It never repeats an old figure.
- S20. Saving never loosens a rule, and never takes away something that the person can see in Odoo.
- S21. The same tasks are measured with and without the layer, on Community and on Enterprise, and the figures of the film and the documents come from there.

## Tasks

- [x] T1 (S6, S7, S8, S11, S13) Rules, guard and operations. Inline. 7160322, d350745 (managers who are not administrators; nothing to confirm when nothing changes).
- [x] T2 (S9, S10) Corrections, suggestions and guides. Inline. 7160322.
- [x] T3 (S4, S5, S8) Tools, assistant with own key, sign-in connector. Inline. 7160322.
- [x] T4 (S2) Screens, starters, settings, translations, icon. Inline. 7160322, 3a4174a, f35e232, f1ac397, 77c77e7 (store page and README).
- [x] T5 (S1, S4, S6) Enterprise bridges: AI of Odoo and its MCP server. Inline. 57c70ed, 889991c.
- [x] T7 (S14, S15, S17, S18) Meter, prices and limit. Inline. 97af4df.
- [x] T8 (S16, S20) Reuse, compact data, quick model first, old data out. Inline. 97af4df.
- [x] T9 (S16, S19) Answers without AI. Inline. 97af4df.
- [x] T10 (S14, S17) Savings screen, home, settings, texts, translations, store page and README. Inline.
- [x] T11 (S21) Comparison with real AI and full suites on both editions. Inline.
- [x] T6 (S3, S12) Clean the old engine and documents, full suites on both editions, real AI. Inline.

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
- L10 (2026-12-29, the user): "pero no has mencionado nada de la capa de ahorro que tenía el producto. O sea, el producto principal era como una capa de ahorro. ¿Qué ha pasado con esa parte del producto desde que te lo he pasado?" / "Pero ¿y por qué has quitado toda la capa de ahorro? O sea, has enfocado el producto en una cosa totalmente diferente a lo que era. Y lo que era yo creo que estaba bien, ¿no? En plan, tenía bastantes capas de ahorro, técnicas modernas de ahorro para la IA, no sé. O lo has quitado porque consideras que era una puta mierda." / "Sí, reconstruilo", to: "¿Reconstruyo SkillForge en la rama `feat/redesign` con el ahorro como centro y mantengo el control como apoyo?"
- L11 What the first version had, and where each idea goes. Four counters of the bill: S15. Fixed start of the conversation: S16. Filter of data (RTK): compact data. Effort that goes up: quick model first. Exact cache (X0) and fixed answers (X1): answers without AI, but live and not a copy. Small model before the big one (X2, X3): quick model first. Left out: joining equal requests in flight (a conversation is already locked while it works) and batches (nothing here can wait 24 hours).
- L12 (2026-12-29) Comparison with Claude Code 2.1.291 signed in, Claude Haiku 5.5, five questions twice with the saving on and off. Letters of data: Community 12,171 to 5,244 (-57 %); connector of Odoo Enterprise 9,398 to 6,315 (-33 %). Money of the five questions, second round: Community $0.00905 to $0.00815 (-10 %); Enterprise $0.01241 to $0.01393, which is noise of one extra look-up and not a saving that can be told. The fixed instructions of the app weigh more than the data. Claude Sonnet 5.6, seven questions at low and medium effort: the same answers, 5,466 tokens written in place of 6,022, one look-up less. So starting at low effort stays. A kept question: about 7.7 seconds with AI, 4 to 43 milliseconds without it.
- L13 (2026-12-29) Full suites with the saving: Community 124 of 124, Enterprise 147 of 147, tours in a real browser included in both. Two more tests came after that run (24 of 24 in TestSaving). Not measured with real AI: the assistant with an own key, because there is no key in the lab.
