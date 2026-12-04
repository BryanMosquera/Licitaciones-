# Licitaciones de web, software e IA

Sistema automático que detecta cada día las licitaciones públicas de España sobre desarrollo web, software e inteligencia artificial con importe inferior a 70.000 € (sin IVA). Descarga sus pliegos, extrae lo importante y lo publica en un panel web.

**Panel:** `https://TU_USUARIO.github.io/TU_REPOSITORIO/` (se actualiza solo cada mañana)

## Cómo funciona

```
Datos abiertos de la PLACSP  →  filtro (fecha, tema, importe)  →  descarga de pliegos PCAP/PPT
→  fragmentos clave por reglas  →  panel web (docs/)  →  GitHub Pages
```

1. **Fuente oficial, sin scraping:** feeds ATOM/CODICE de datos abiertos de la Plataforma de Contratación del Sector Público. Incluye los perfiles alojados en la Plataforma y las plataformas autonómicas agregadas (Euskadi, Cataluña, Galicia...).
2. **Filtros:**
   - Anuncio de licitación (`DOC_CN`) publicado ese día.
   - CPV 72 (servicios informáticos) o 48 (software), o palabras clave en el título.
   - Se excluyen falsos positivos habituales: telecomunicaciones, megafonía, anuncios de empleo.
   - Presupuesto sin IVA menor de 70.000 €.
3. **Pliegos:** descarga el PCAP y el PPT de cada licitación y extrae su texto.
4. **Fragmentos clave por reglas:** localiza en el texto, en castellano y catalán, las frases sobre presupuesto, duración y prórrogas, forma de pago, criterios y puntos, fórmula del precio, baja temeraria y presentación. No usa servicios de pago.
5. **Panel web:** una sola página con todo el histórico:
   - indicadores (total, importe, abiertas, que cierran en 7 días, nuevas);
   - gráficas por día de publicación y por comunidad autónoma, que también sirven de filtro;
   - filtros combinables (texto, tipo, comunidad, fechas, importe, solo abiertas) y orden;
   - ficha de cada licitación con los fragmentos clave del pliego;
   - descarga en CSV para Excel.
6. **Automatización:** GitHub Actions lo ejecuta cada mañana (`.github/workflows/diario.yml`) y publica el resultado.

## Uso en local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python licitaciones.py                          # licitaciones publicadas ayer
python licitaciones.py 2026-11-24               # una fecha concreta
python licitaciones.py 2026-11-01 2026-11-30    # un rango (rellena el histórico)
python licitaciones.py 2026-11-01 2026-11-30 --sin-pliegos   # más rápido, sin descargar pliegos
```

Abre `docs/index.html` en el navegador para ver el panel.

## Archivos

- `licitaciones.py`: descarga, filtrado, pliegos y fragmentos clave.
- `panel.py` y `panel_plantilla.html`: generan el panel web estático (`docs/index.html`).
- `docs/datos/`: los datos de cada día (el histórico que se va acumulando).
- `.github/workflows/diario.yml`: ejecución diaria automática.
- `PROMPT.md`: prompt para el análisis completo de los pliegos con IA.
- `RETO.md`: resultado del reto (24/11/2026) con los 4 bloques de cada licitación.

## Siguientes pasos

- Análisis completo de los pliegos con un modelo de IA (API o modelo local) para rellenar automáticamente los 4 bloques.
- Avisos diarios por correo o Telegram.
- Puntuación de encaje según la solvencia de la empresa, y SaaS multiempresa.
