# SkillForge for Odoo 20

**Let the AI work in Odoo. You decide what goes through.**

[Español más abajo](#español)

Claude, ChatGPT or any other AI can create and change your documents. You see what it is going to do, your rules stop what they have to stop, and you can undo it.

![Two changes that wait for a yes](addons/odoo_ai_skillforge/static/description/assistant.png)

## What it does

| | |
|---|---|
| **Shows it first** | Each change waits with the document, the field, what it says now and what it would say. It is a real rehearsal: Odoo makes the change, SkillForge looks at everything that it touches, and nothing of it stays until you say yes. |
| **Rules** | "Discounts above 15 % need an OK." There are 14 ready to turn on, or you write yours with the same buttons as any Odoo filter. A rule can wait for an OK, not allow it, or let it pass and point it out. It can apply to the AI only, or to the employees too. |
| **How often it happens** | While you write a rule, you see how many documents of the last 90 days are like that. |
| **One place to decide** | What the AI wants to do and what a colleague needs your OK for. Whoever decides gets a normal Odoo activity. |
| **Undo** | Each change is written down with what was there before. It goes back with one click during 30 days, unless somebody has changed the same thing later. |
| **Guides** | How your company does things, in plain words. Every AI reads the guide when it needs it. You can try a guide without changing anything, and go back to an older version. |
| **Learn from corrections** | When people correct the same thing three times after the AI, you see the cases and decide if it becomes a guide or a rule. |
| **A history that shows if it is touched** | Each step is sealed with the one before. One button checks the whole chain. |
| **An invented shop** | One click shows how everything looks, and another one takes it away. |

## The AI

| | Community | Enterprise with the AI app |
|---|---|---|
| Talk inside Odoo | The assistant of SkillForge, with the key of any provider | The AI of Odoo, or the assistant with your own key |
| Claude, ChatGPT, Claude Code | The connector of SkillForge | The connector of Odoo, with your rules on top |
| Codex and other MCP apps | The connector of SkillForge | The connector of SkillForge |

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

1. Put the folder `addons` in the `addons_path` of an Odoo 20. In Odoo.sh, add this repository as a submodule.
2. In **Apps**, install **SkillForge**.
3. Open it: it asks what has to pass through your hands and helps you connect an AI.

## Tests

```bash
odoo -d test -i odoo_ai_skillforge --test-tags /odoo_ai_skillforge --stop-after-init
```

They include clicks in a real browser. In Enterprise add `/odoo_ai_skillforge_ai,/odoo_ai_skillforge_ai_mcp`.

## Limits

- The rules look at what goes through Odoo. Somebody who writes directly in the database is out of their reach.
- An email that was sent, a payment in the bank or a call to another program does not come back with Undo.
- An AI can be wrong. That is why it shows each change before it is made.

---

## Español

**Deja que la IA trabaje en Odoo. Tú decides qué pasa.**

Claude, ChatGPT o cualquier otra IA puede crear y cambiar tus documentos. Tú ves lo que va a hacer, tus reglas frenan lo que tienen que frenar y puedes deshacerlo.

- **Lo enseña antes.** Cada cambio espera con el documento, el campo, lo que pone ahora y lo que pondría. Es un ensayo de verdad: Odoo hace el cambio, SkillForge mira todo lo que toca, y no queda nada hasta que dices que sí.
- **Reglas.** «Los descuentos de más del 15 % necesitan un visto bueno.» Hay 14 preparadas, o escribes la tuya con los mismos botones que cualquier filtro de Odoo. Se aplican a la IA, o también a los empleados.
- **Deshacer.** Cada cambio guarda lo que había antes. Vuelve atrás con un clic durante 30 días, salvo que alguien haya cambiado lo mismo después.
- **Guías.** Cómo hace las cosas tu empresa, con palabras sencillas. Toda IA las lee cuando le hacen falta.
- **Aprender de las correcciones.** Cuando las personas corrigen lo mismo tres veces después de la IA, lo ves y decides si se convierte en una guía o en una regla.
- **La IA que ya usas.** Cada persona conecta Claude, ChatGPT, Claude Code o Codex entrando con su usuario de Odoo, sin copiar claves. O un administrador escribe la clave de cualquier proveedor.
- **Community, Enterprise y Odoo.sh.** En Enterprise, la IA de Odoo y su conector siguen las mismas reglas.

Para instalarlo, pon la carpeta `addons` en el `addons_path` de un Odoo 20 e instala **SkillForge** desde Aplicaciones.

## License

`odoo_ai_skillforge` is [LGPL-3](LICENSE). The two modules for Enterprise are OPL-1, because they depend on modules of Odoo Enterprise.
