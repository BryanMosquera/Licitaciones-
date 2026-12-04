# Prompt de extracción de pliegos

Se usa en Claude Code, abierto en la carpeta del proyecto, después de ejecutar `python licitaciones.py 2026-11-24`.

---

Lee `resultado/licitaciones.csv` y, para cada licitación, los archivos `.txt` de `resultado/pliegos/<expediente>/` (el texto de su PCAP y su PPT).

Crea `RETO.md` con esta estructura para cada licitación:

**Datos básicos:** número de expediente, órgano de contratación, título y enlace directo.

1. **Qué piden:** objeto del contrato y trabajos, en 3-4 líneas.
2. **Cuánto pagan:** importe sin IVA y con IVA, duración, prórrogas (si las hay y cuánto) y forma de pago.
3. **Baremo:** tabla `criterio | puntos | cómo se calcula`. Incluye la fórmula del precio tal como aparece en el pliego, explicando cada variable, y el criterio de oferta anormalmente baja (baja temeraria). Comprueba que los puntos suman el total.
4. **Cierre:** fecha y hora exactas del fin de presentación y dónde se presenta (Plataforma de Contratación, sede electrónica, registro...).

Reglas:
- Usa solo datos de los pliegos. No inventes nada.
- Si un dato no aparece, escribe "No consta en pliegos".
- Indica de dónde sale cada dato (documento y página; los `.txt` marcan `=== archivo · pág. N ===`).
- Si una carpeta no tiene `.txt` o el texto está vacío (PDF escaneado), indícalo y deja la licitación marcada para revisarla a mano.

Agrupa las licitaciones en tres apartados:
- **Desarrollo y servicios de software**
- **Licencias y suscripciones de software**
- **Descartadas:** las que no son de web, software o IA, con una línea que explique por qué.

Al principio del documento pon un resumen: fecha, fuentes usadas (datos abiertos de la Plataforma de Contratación del Sector Público: perfiles de contratante y plataformas agregadas), filtros aplicados y cuántas licitaciones hay en cada apartado.

---
