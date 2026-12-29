# Guía de Instalación Rápida (1 Página) — Partners Odoo 20

## Requisitos previos
- **Odoo 20.0** (Community o Enterprise, Python 3.14, Owl 3).
- **PostgreSQL 16+** con extensión `pgvector` recomendada (si no está disponible, el módulo hace *fallback* automático sin error).
- Acceso a **Vercel AI Gateway**, **Ollama/vLLM local** o clave BYOK (OpenAI / Anthropic).

## Instalación en 3 pasos (5 minutos)
1. **Añadir módulos:** Coloca `odoo_ai_skillforge` (y `odoo_ai_skillforge_enterprise` en instancias Enterprise) en tu `addons_path` o rama de `Odoo.sh`.
2. **Instalar y configurar LLM:**
   - Instala `odoo_ai_skillforge` desde **Aplicaciones**.
   - Ve a **Ajustes → SkillForge AI**, elige proveedor y modelo económico (ej. `zai/glm-5.3-flash`), introduce tu API key (campo oculto) y pulsa **Probar Conexión LLM Ahora**.
3. **Activar plantillas base:** Abre **SkillForge AI → Morning Review** y pulsa **Activar Plantillas Esenssi (60s)**.

## Checklist de Seguridad antes de Producción (Obligatorio)
- [ ] **Rotar API keys de pruebas:** Genera una clave dedicada por cliente en Vercel AI Gateway (con límite mensual de gasto configurado, ej. $10/mes) y nunca reutilices claves pegadas en chats o tickets.
- [ ] **Base de datos plantilla para el Sidecar:** Crea una copia anonimizada (`odoo20_sandbox_tpl`) ejecutando `PostgresSandboxManager.build_anonymize_sql()` para que el sidecar nunca toque la BD de producción.
- [ ] **Verificar cadena SHA-256:** Ejecuta `/skillforge/api/v1/audit/verify` tras el despliegue inicial para confirmar integridad `{"valid": true}`.
- [ ] **Permisos:** Asigna `base.group_system` solo a los responsables autorizados a aprobar propuestas y operaciones `R2`.
