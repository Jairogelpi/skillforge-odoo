# SkillForge for Odoo 20

**AI in Odoo with visible costs and reviewable changes.**

[Reviewed multi-record procedures](docs/procedure-integration.md) · Chat, native agents and MCP share approved examples. 50 linked combinations passed in Odoo. Local retrieval solved 147 of 200 new Spanish requests, including 27 of 63 distinct unseen forms.

[ERP-Bench results](docs/erp_bench.md) compare 300 complete tasks with and without savings enabled. Fewer tokens did not guarantee lower subscription usage.

[Odoo + Vercel study](docs/field-study.md) · 1,000 controlled requests across 50 two-field templates. The 72.4% reduction concerns inference quota per success on repetitive tasks. Total business cost remains unmeasured.

[Español más abajo](#español)

Review proposed changes in manual mode. Automatic mode can apply approved procedures directly. Undo is available for eligible operations. See [validation and limitations](docs/validation.md).

![What the AI has cost, what was not paid and where that comes from](addons/odoo_ai_skillforge/static/description/savings.png)

## How it saves

| | |
|---|---|
| **What you ask often costs nothing** | When the AI answers something that you will ask again, keep it. From then on Odoo looks at the data by itself: with what there is at that moment, with the permissions of whoever asks, and without any AI. |
| **What was already sent is not paid in full again** | The conversation only grows at the end, so the provider recognizes the beginning and charges the reduced price for it. |
| **A quick model goes first** | You choose a cheap one and the main one. If the cheap one gets stuck, the main one goes on. With only one model, it starts thinking just enough. |
| **The data travels without padding** | The same data with fewer letters: tables in place of repeated names, and nothing that is empty. Also for Claude, ChatGPT and Codex. |
| **Old data goes out** | When a conversation has rested and the provider no longer remembers it, what is not needed is not sent again. |
| **A limit for the month** | In dollars, for each company. When it is reached, the assistant stops. |
| **You see where each figure comes from** | What the provider charged, what was not paid and why. What cannot be known in money is not turned into money. |

### What was measured

With Claude signed in, the same questions with the saving on and off, twice each (December 2026):

| | Off | On |
|---|---|---|
| Data for five questions, connector of SkillForge | 12,171 letters | 5,244 letters (−57 %) |
| Data for five questions, connector of Odoo Enterprise | 9,398 letters | 6,315 letters (−33 %) |
| Cost of those five questions in Claude Code, Community | $0.0091 | $0.0082 (−10 %) |
| A question that was kept | about 8 seconds and its cost | less than 0.05 seconds, without AI |
| Seven questions thinking just enough, not the usual | 6,022 tokens written | 5,466 (−9 %), with the same answers |

In Claude Code most of the cost is its own instructions, not the data of Odoo, so less data is a small saving there, and in Enterprise it was too small to tell in money. What was already sent and the quick model work in the assistant with your own key: they are tested with automatic tests, and the **Savings** screen shows what they save with your provider.

To compare by yourself, an administrator can turn the saving off with the system parameter `skillforge.no_saving`.

## How you stay in control

![Two changes that wait for a yes](addons/odoo_ai_skillforge/static/description/assistant.png)

| | |
|---|---|
| **Shows it first** | Each change waits with the document, the field, what it says now and what it would say. It is a real rehearsal: Odoo makes the change, SkillForge looks at everything that it touches, and nothing of it stays until you say yes. |
| **Rules** | "Discounts above 15 % need an OK." There are 14 ready to turn on, or you write yours with the same buttons as any Odoo filter. A rule can wait for an OK, not allow it, or let it pass and point it out. It can apply to the AI only, or to the employees too. |
| **How often it happens** | While you write a rule, you see how many documents of the last 90 days are like that. |
| **One place to decide** | What the AI wants to do and what a colleague needs your OK for. Whoever decides gets a normal Odoo activity. |
| **Undo** | Each change is written down with what was there before. It goes back with one click during 30 days, unless somebody has changed the same thing later. |
| **Guides** | How your company does things, in plain words. Every AI reads the guide when it needs it. You can try a guide without changing anything, and go back to an older version. |
| **Skills** | What it has learned from your approvals: what each one does, who taught it, how many times it has worked and failed, and what it has saved. Turn one off, or go back to an earlier version, with one click. |
| **Learn from corrections** | When people correct the same thing three times after the AI, you see the cases and decide if it becomes a guide or a rule. |
| **A history that shows if it is touched** | Each step is sealed with the one before. One button checks the whole chain. |
| **An invented shop** | One click shows how everything looks, and another one takes it away. |

## The AI

| | Community | Enterprise with the AI app |
|---|---|---|
| Talk inside Odoo | The assistant of SkillForge, with the key of any provider | The AI of Odoo, or the assistant with your own key |
| Claude, ChatGPT, Claude Code | The connector of SkillForge | The connector of Odoo, with your rules on top |
| Codex and other MCP apps | The connector of SkillForge | The connector of SkillForge |

What SkillForge can save depends on who pays the AI:

| | It saves | It does not control |
|---|---|---|
| The assistant, with your own key | What it has learned runs without AI, and the rest costs less | The price of the provider |
| The AI of Odoo Enterprise | Shorter data, and learned work in one call | The model, its instructions and its quota |
| Claude, ChatGPT, Codex and others | Shorter data, and learned work in one call | How the app thinks, its own instructions and the limits of your plan |

- **Signing in:** each person connects the AI that they already use with their Odoo user. There are no keys to copy. **Configuration → Connect Claude or ChatGPT** shows the steps. Claude and ChatGPT need an Odoo that is open to the internet with HTTPS; Claude Code and Codex also work with an Odoo in your computer.
- **With a key:** any address with the API of OpenAI (OpenRouter, OpenAI, Gemini, Mistral, a local model) or of Anthropic. An administrator writes it in the settings.
- **Ask me first** is how it starts. **Do it at once** makes the changes directly, but the rules, deleting and what cannot be undone still ask.
- The AI never has more access than the person who uses it. What it reads to answer is sent to the provider that you choose.

## Modules

| | What for | Installs |
|---|---|---|
| `odoo_ai_skillforge` | Everything. It only needs the base of Odoo and Discuss | You |
| `odoo_ai_skillforge_ai` | The AI of Odoo Enterprise follows the rules | By itself, with the AI app |
| `odoo_ai_skillforge_ai_mcp` | The connector of Odoo Enterprise follows the rules | By itself, with that connector |

## Install

1. Put the folder `addons` in the `addons_path` of an Odoo 20. In Odoo.sh, add this repository as a submodule (not tested yet).
2. In **Apps**, install **SkillForge**.
3. Open it: it helps you connect an AI and asks what has to pass through your hands.
4. With your own key, choose a quick model and a limit for the month in **Configuration → Settings**.

### Learned updates

Install `requirements.txt` in the Odoo Python environment and upgrade `odoo_ai_skillforge`.
The assistant can learn repeated updates to one record with up to five fields.
Use a record number after # or an exact name in quotes. Include numbers directly and put text in quotes.
Review and enable it under **SkillForge → Skills → Learned updates**. See the [scope and lab procedure](docs/learned_updates.md).

## Tests

```bash
odoo -d test -i odoo_ai_skillforge --test-tags /odoo_ai_skillforge --stop-after-init
```

They include clicks in a real browser. In Enterprise add `/odoo_ai_skillforge_ai,/odoo_ai_skillforge_ai_mcp`.

## Limits

- The rules look at what goes through Odoo. Somebody who writes directly in the database is out of their reach.
- An email that was sent, a payment in the bank or a call to another program does not come back with Undo.
- An AI can be wrong. That is why it shows each change before it is made.
- What has been measured, what has not and how far it is from the goals: [scorecard](research/SCORECARD.md) (in Spanish).

---

## Español

[Estudio de Odoo y Vercel](docs/field-study.md) · 1.000 solicitudes controladas y 50 plantillas de dos campos. La reducción del 72,4 % corresponde a la cuota de inferencia por acierto en tareas repetitivas. El coste empresarial total sigue sin medirse.

**IA en Odoo con costes visibles y cambios que puedes revisar.**

Consulta la [comparación de 300 tareas de ERP-Bench](docs/erp_bench.md) con y sin las mejoras de ahorro. Usar menos tokens no garantizó consumir menos cuota.

En modo manual puedes revisar las propuestas. El modo automático puede aplicar procedimientos aprobados directamente. Las operaciones reversibles permiten deshacer cambios. Consulta la [validación y sus límites](docs/validation.md).

### Cómo ahorra

- **Lo que preguntas a menudo no cuesta nada.** Cuando la IA responda algo que vas a volver a preguntar, guárdalo. Desde entonces lo responde Odoo por sí solo, con los datos de ese momento y los permisos de quien pregunta.
- **Lo que ya se envió no se vuelve a pagar entero.** La conversación solo crece por el final, así que el proveedor reconoce el principio y lo cobra a precio reducido.
- **Primero va un modelo rápido.** Si se atasca, sigue el principal. Con un solo modelo, empieza pensando lo justo.
- **Los datos viajan sin relleno.** Los mismos datos con menos letras, también para Claude, ChatGPT y Codex. Medido con cinco preguntas reales: un 57 % menos con el conector de SkillForge y un 33 % menos con el de Odoo Enterprise.
- **Un límite para el mes.** Cuando se alcanza, el asistente para.
- **Ves de dónde sale cada cifra.** Lo que cobró el proveedor, lo que no se pagó y por qué.

En Claude Code la mayor parte del coste son sus propias instrucciones, no los datos de Odoo: allí esas cinco preguntas costaron un 10 % menos en Community, y en Enterprise la diferencia fue demasiado pequeña para medirla en dinero.

### Cambios aprendidos

Instala `requirements.txt` en el entorno Python de Odoo y actualiza `odoo_ai_skillforge`.
Pide por ejemplo «Pon el color del contacto #42 en 3» o «Cambia la ciudad de "Taller Norte" a "Zamora"».
Repite la petición con otros registros, incluso dentro de la misma conversación. En **SkillForge → Habilidades → Cambios aprendidos**
puedes ver los aciertos y decidir si activas el cambio. Consulta el [alcance y el laboratorio](docs/learned_updates.md).

### Cómo mantienes el control

- **Lo enseña antes.** Cada cambio espera con el documento, el campo, lo que pone ahora y lo que pondría. Es un ensayo de verdad: Odoo hace el cambio, SkillForge mira todo lo que toca, y no queda nada hasta que dices que sí.
- **Reglas.** «Los descuentos de más del 15 % necesitan un visto bueno.» Hay 14 preparadas, o escribes la tuya con los mismos botones que cualquier filtro de Odoo. Se aplican a la IA, o también a los empleados.
- **Deshacer.** Cada cambio guarda lo que había antes. Vuelve atrás con un clic durante 30 días, salvo que alguien haya cambiado lo mismo después.
- **Guías.** Cómo hace las cosas tu empresa, con palabras sencillas. Toda IA las lee cuando le hacen falta.
- **Habilidades.** Lo que ha aprendido de tus aprobaciones: qué hace cada una, quién la enseñó, cuántas veces ha funcionado o fallado y qué ha ahorrado. Con un clic la apagas o vuelves a una versión anterior.
- **Aprender de las correcciones.** Cuando las personas corrigen lo mismo tres veces después de la IA, lo ves y decides si se convierte en una guía o en una regla.
- **La IA que ya usas.** Cada persona conecta Claude, ChatGPT, Claude Code o Codex entrando con su usuario de Odoo, sin copiar claves. O un administrador escribe la clave de cualquier proveedor.
- **Community y Enterprise.** En Enterprise, la IA de Odoo y su conector siguen las mismas reglas. En Odoo.sh todavía no se ha probado.
- **Qué ahorra en cada sitio.** Con tu propia clave, lo aprendido no llama a la IA y el resto cuesta menos. Con la IA de Odoo, Claude, ChatGPT o Codex viajan menos datos y lo aprendido se hace en una llamada, pero su razonamiento y su cuota no dependen de SkillForge.

Para instalarlo, pon la carpeta `addons` en el `addons_path` de un Odoo 20 e instala **SkillForge** desde Aplicaciones.

## License

`odoo_ai_skillforge` is [LGPL-3](LICENSE). The two modules for Enterprise are OPL-1, because they depend on modules of Odoo Enterprise.
