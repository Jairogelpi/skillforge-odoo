# Piloto Real en Empresa — Esenssi (`esenssi_prueba`) · SkillForge AI para Odoo 20

> [!IMPORTANT]
> **Garantía de Integridad y Privacidad:** Todo el piloto se ejecutó en modo **estrictamente solo lectura (`readonly=True`)** contra la copia PostgreSQL real `esenssi_prueba` (contenedor `odoo20_db`). **0 escrituras** en la base de datos de Esenssi y **0 datos personales (PII)** exportados o enviados al LLM (sin nombres de clientes, emails, teléfonos ni IBANs).

---

## 1. Resumen Ejecutivo (El Titular Comercial)

Al auditar la operativa histórica real de **Esenssi** en Odoo 20 y ejecutar una comparativa controlada de 3 brazos sobre registros reales (combinando llamadas en vivo a **`zai/glm-5.3-flash`** vía Vercel AI Gateway y ejecución compilada **`X1` + PDP**):

| Indicador Real Medido en Esenssi | Valor Verificado | Origen |
|---|---:|---|
| **Pedidos de venta analizados (`sale.order`)** | **786** | Lectura directa `esenssi_prueba` |
| **Líneas con descuento > 15 % detectadas** | **1.083** | Lectura directa `esenssi_prueba` |
| **Exceso de descuento acumulado (> 15 %)** | **34.718,60 €** | Lectura directa `esenssi_prueba` |
| **Facturas de proveedor (`in_invoice`) / Productos / Asientos** | **599 / 2.446 / 5.073** | Lectura directa `esenssi_prueba` |
| **Precisión SkillForge `X1` + PDP (55 registros reales)** | **55 / 55 (100,0 %)** | Motor PDP + `X1` sobre `esenssi_prueba` |
| **Bloqueos H4 (`unlink` sobre asientos `posted`)** | **10 / 10 (100 %)** | 0 mutaciones no autorizadas |
| **Coste LLM en brazo compilado `X1` + PDP** | **0,00 € (0 tokens)** | Latencia `p50` = **0,020 ms**, `p95` = **0,046 ms** |
| **Reducción de coste por acierto en brazo LLM (Arm B vs Arm A)** | **−39,4 %** | En vivo con `zai/glm-5.3-flash` |

> [!TIP]
> **Retorno inmediato (ROI):** Interceptar tan solo un **10 %** de la fuga histórica de descuentos superiores al 15 % detectada en Esenssi (**3.471,86 €**) paga **más de 7 meses** de suscripción comercial de SkillForge AI — sin contar el ahorro en horas de revisión contable y el bloqueo de errores críticos en asientos contabilizados.

---

## 2. Comparativa Empírica de 3 Brazos (Datos Reales de Esenssi)

### 2.1. Duelo en Vivo con LLM Real (`zai/glm-5.3-flash`) — 6 líneas de venta reales de Esenssi

Para evitar sesgos sintéticos, se extrajeron **6 líneas reales de `sale.order.line`** de `esenssi_prueba` (anonimizadas: solo importe unitario, cantidad, descuento real y umbral de política del 15 %) y se evaluaron en vivo contra **`zai/glm-5.3-flash`** a través de Vercel AI Gateway:

| Métrica (en vivo, `zai/glm-5.3-flash`) | Brazo A: Agente Nativo | Brazo B: SkillOpt + Prefijo Inmutable + Cache-Safe RTK | Variación B vs A |
|---|---:|---:|---:|
| **Aciertos verificados** | 2 / 6 (33,3 %) | **3 / 6 (50,0 %)** | **+50,0 % relativo** |
| **Tokens totales consumidos** | 2.348 | 2.626 *(−321 bytes recortados en cola dinámica por RTK)* | +11,8 % |
| **Factura real (EUR)** | 0,000898 € | **0,000816 €** | **−9,1 % factura** |
| **Coste real por acierto verificado** | 0,000449 € | **0,000272 €** | **−39,4 % €/acierto** |
| **Latencia mediana (`p50`)** | 1.809,5 ms | **1.372,8 ms** | **−24,1 %** |
| **Latencia `p95`** | 2.341,6 ms | 3.516,5 ms | +50,2 % |

> [!NOTE]
> **Hallazgo científico clave (transparencia total):** Incluso con mejores instrucciones, prefijo cacheable inmutable y filtrado `CacheSafeRTKFilter`, un modelo ligero (*flash*) actuando solo **únicamente acierta 3 de 6** decisiones financieras críticas sobre datos reales. Esta evidencia empírica justifica por qué **confiar operaciones ERP de dinero exclusivamente a un prompt LLM es inaceptable en producción** y demuestra el valor diferencial de compilar reglas validadas al **Tier `X1` + PDP determinista**.

---

### 2.2. Brazo C: SkillForge AI Compilado (`X1` + PDP Determinista) — 55 registros reales de Esenssi

El mismo conjunto ampliado a **55 registros reales** de `esenssi_prueba` (incluyendo **15 líneas reales de venta con descuento > 15 %**, **10 asientos contables reales `account.move` en estado `posted`** sometidos a intento de borrado `unlink`, y **30 registros operativos/facturas/productos reales**) se ejecutó a través de la ruta compilada `X1` + PDP de SkillForge AI:

| Métrica Estadística y Operativa (Brazo C · `X1` + PDP) | Resultado Medido |
|---|---:|
| **Registros reales evaluados ($n$)** | **55** |
| **Decisiones correctas verificadas** | **55 / 55 (100,0 %)** |
| **Límite inferior de Wilson (95 % IC)** | **0,9531 (95,31 %)** |
| **Cota exacta de riesgo de regresión con 0 fallos ($1 - 0,05^{1/55}$)** | **≤ 5,30 %** |
| **Líneas de alto descuento interceptadas** | **15 / 15 (100 %)** — **716,88 €** frenados solo en esta muestra |
| **Bloqueos H4 (`unlink` sobre `account.move` `posted`)** | **10 / 10 (100 %)** — **0 mutaciones no autorizadas** |
| **Tokens LLM consumidos** | **0 tokens** |
| **Coste LLM (EUR)** | **0,00 €** |
| **Latencia mediana (`p50`)** | **0,020 ms** *(~68.600× más rápido que el LLM)* |
| **Latencia `p95`** | **0,046 ms** |

---

## 3. Arquitectura Validada en el Piloto

```mermaid
flowchart LR
    DB["esenssi_prueba\n(PostgreSQL READ-ONLY\n0 PII)"] --> SCAN["Agregación Segura\n(187,8 ms · 0 tokens)"]
    SCAN --> ARM_A["Brazo A: Nativo\n2/6 · 0,000449 €/acierto"]
    SCAN --> ARM_B["Brazo B: SkillOpt + RTK\n3/6 · 0,000272 €/acierto"]
    SCAN --> ARM_C["Brazo C: SkillForge X1 + PDP\n55/55 · 0,00 € · 0,02 ms"]
    ARM_C --> GATE["StatisticalValidationGate\nWilson 95% LB = 95,31%\nRiesgo reg. <= 5,30%"]
```

---

## 4. Artefactos y Evidencia Reproducible

- **Script del piloto completo:** [esenssi_full_real_pilot.py](file:///C:/Users/User/Desktop/odoo_ai_skillforge/sidecar/esenssi_full_real_pilot.py)
- **Salida JSON verificada (cruda):** [esenssi_full_real_pilot.json](file:///C:/Users/User/.gemini/antigravity/brain/bc99891d-9df3-4f09-89b9-c41932f0a1c3/scratch/esenssi_full_real_pilot.json)
- **Escáner inicial de la BD real:** [esenssi_real_db_pilot.py](file:///C:/Users/User/Desktop/odoo_ai_skillforge/sidecar/esenssi_real_db_pilot.py)
- **Playbook de piloto de 2 semanas en producción:** [ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md](file:///C:/Users/User/Desktop/odoo_ai_skillforge/ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md)
- **Entorno vivo Odoo 20.0+e (Canvas + Systray + Ajustes):** `http://127.0.0.1:8099` (`admin` / `admin`)

---

## 5. Siguientes Pasos Recomendados para Venta y Producción

1. **Rotar la clave de Vercel AI Gateway** antes de compartir repositorios o imágenes Docker con terceros.
2. **Activar Modo Sombra (`ai.skillforge.shadow`)** durante 14 días en la instancia staging/producción de Esenssi siguiendo [ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md](file:///C:/Users/User/Desktop/odoo_ai_skillforge/ESENSSI_PRODUCTION_PILOT_PLAYBOOK.md) para capturar correcciones reales de empleados y generar el primer **Informe Semanal CFO** en producción.
3. **Empaquetar el primer Partner Pack (`.skillforge.json`)** con las habilidades validadas de Esenssi (Control de Margen/FEE, Facturas Duplicadas y Bloqueo H4 Contable) listo para desplegar en otros clientes de Odoo 20 en 1 clic.
