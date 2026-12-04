"""
Genera el panel web estático (docs/index.html) con todas las licitaciones guardadas en docs/datos/*.json.

La página lleva los datos dentro y hace los filtros, las gráficas y la exportación en el navegador,
así que funciona igual abriéndola en local que publicada en GitHub Pages.
"""
import json
from datetime import datetime
from pathlib import Path

PLANTILLA = Path(__file__).with_name("panel_plantilla.html")


def generar_web(carpeta_datos, carpeta_web):
    licitaciones = []
    for archivo in sorted(Path(carpeta_datos).glob("*.json")):
        for lic in json.loads(archivo.read_text(encoding="utf-8")):
            lic.setdefault("publicada", archivo.stem)  # datos antiguos sin este campo
            lic.setdefault("comunidad", "Sin datos")
            licitaciones.append(lic)

    datos = json.dumps(licitaciones, ensure_ascii=False).replace("</", "<\\/")
    html = (PLANTILLA.read_text(encoding="utf-8")
            .replace("__DATOS__", datos)
            .replace("__GENERADO__", datetime.now().strftime("%d/%m/%Y %H:%M")))
    Path(carpeta_web).mkdir(parents=True, exist_ok=True)
    (Path(carpeta_web) / "index.html").write_text(html, encoding="utf-8")

    # Las páginas por día de la versión anterior ya no se usan
    for antigua in Path(carpeta_web).glob("20??-??-??.html"):
        antigua.unlink()
