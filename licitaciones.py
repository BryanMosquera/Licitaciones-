"""
Licitaciones de web, software e IA publicadas en la Plataforma de Contratación del Sector Público,
con importe inferior a 70.000 € (sin IVA).

Usa los datos abiertos oficiales (feeds ATOM/CODICE del Ministerio de Hacienda): perfiles alojados en la
PLACSP y plataformas autonómicas agregadas. Descarga los pliegos, extrae sus fragmentos clave y genera
un panel web en docs/ (publicable con GitHub Pages).

Uso:        python licitaciones.py                          (licitaciones publicadas ayer)
            python licitaciones.py 2026-11-24               (una fecha concreta)
            python licitaciones.py 2026-11-01 2026-11-30    (un rango: rellena el histórico)
            python licitaciones.py 2026-11-01 2026-11-30 --sin-pliegos   (más rápido: sin descargar pliegos)
Requisito:  pip install pypdf
Salida:     docs/index.html                             (panel web con todo el histórico)
            docs/datos/<fecha>.json                     (datos de cada día)
            resultado/licitaciones.csv                  (listado)
            resultado/pliegos/<expediente>/             (PDF y texto de los pliegos)
"""
import argparse
import csv
import io
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from pathlib import Path

from pypdf import PdfReader

from panel import generar_web

BASE = "https://contrataciondelsectorpublico.gob.es/sindicacion/"
FEEDS = {  # nombre local -> feed oficial (sin extensión)
    "feed": BASE + "sindicacion_643/licitacionesPerfilesContratanteCompleto3",  # perfiles alojados en la PLACSP
    "agregadas": BASE + "sindicacion_1044/PlataformasAgregadasSinMenores",      # plataformas autonómicas agregadas
}
IMPORTE_MAX = 70_000
# Comunidad autónoma a partir del código NUTS del lugar de ejecución (p. ej. ES300 -> Madrid)
COMUNIDADES = {
    "ES11": "Galicia", "ES12": "Asturias", "ES13": "Cantabria", "ES21": "País Vasco", "ES22": "Navarra",
    "ES23": "La Rioja", "ES24": "Aragón", "ES30": "Madrid", "ES41": "Castilla y León",
    "ES42": "Castilla-La Mancha", "ES43": "Extremadura", "ES51": "Cataluña", "ES52": "C. Valenciana",
    "ES53": "Illes Balears", "ES61": "Andalucía", "ES62": "Murcia", "ES63": "Ceuta", "ES64": "Melilla",
    "ES70": "Canarias",
}
CPV_TI = ("72", "48")  # 72: servicios informáticos y desarrollo · 48: software
PALABRAS_TI = re.compile(
    r"\b(web|portal|software|aplicacion|aplicaciones|app|inteligencia artificial|ia|chatbot|"
    r"plataforma digital|sede electronica|programacion|desarrollo informatico)\b"
)
# Falsos positivos frecuentes: telecomunicaciones, audio, anuncios de empleo
PALABRAS_EXCLUIDAS = re.compile(r"\b(megafonia|fibra|linea de internet|linea internet|telefonia|ofertas de (trabajo|empleo))\b")
SALIDA = Path("resultado")
DATOS_WEB = Path("docs/datos")
PAUSA = 1  # segundos entre descargas, para no cargar el servidor

# Reglas para localizar en los pliegos los fragmentos de cada bloque (castellano y catalán).
# Cada bloque: (qué buscar, qué debe contener además para ser útil, qué descartar)
REGLAS = {
    "Presupuesto": (r"presupuesto|pressupost|valor estimad|valor estimat|importe|import ",
                    r"\d[\d.]*,\d{2} ?(€|euros)", r"solvencia|solvència|volumen anual|volum anual|garant"),
    "Duración y prórrogas": (r"duraci|durada|plazo de ejecuci|termini d.execuci|vigencia|vigència|pr[oò]rrog",
                             r"\d+ ?(mes|meses|mesos|año|años|any|anys|días|dies)|\(\d+\) (mes|año|any)|pr[oò]rrog.{0,40}(no|sí|si)\b",
                             r"subrogaci|confidencial|garant|retard|demora"),
    "Forma de pago": (r"forma de pago|modalidad de pago|abono|pago del precio|forma de pagament|pagament del preu|factura",
                      r"mensual|trimestral|semestral|anual|mes vencido|mes vençut|30 d|treinta|trenta|recepci|conformi",
                      r"tributari|seguridad social|seguretat social|impuesto sobre actividades|IAE|subcontrat|penalidad|penalitat"),
    "Criterios y puntos": (r"\d+([.,]\d+)? ?(puntos|punts)\b", r".", r"tamaño|mida|letra|lletra|interlineado"),
    "Fórmula del precio": (r"=|f[oó]rmula", r"=|proporcional|baja|baixa|oferta m[aá]s|oferta més", r"sobre|DEUC|formulari"),
    "Baja temeraria": (r"anormal|desproporcionad|temerari",
                       r"\d+ ?%|unidades porcentuales|unitats percentuals|art[íi]c\w* 85|RGLCAP|media|mitjana", r"$^"),
    "Presentación": (r"presentaci[oó]n de (las )?(ofertas|proposiciones)|presentaci[oó] de (les )?(ofertes|proposicions)|fecha l[ií]mite|data l[ií]mit",
                     r"\d{1,2}[:.]\d{2}|electr[oó]nic|plataforma|registr|sede|sobre digital", r"$^"),
}
MAX_FRAGMENTOS = {"Criterios y puntos": 6}  # por defecto, 3 frases por bloque


# ---------- Descarga y lectura del feed ----------

def descargar(url):
    peticion = urllib.request.Request(url, headers={"User-Agent": "reto-licitaciones (datos abiertos)"})
    with urllib.request.urlopen(peticion, timeout=300) as respuesta:
        return respuesta.read()


def parsear(xml_bytes):
    """Parsea el XML y quita los espacios de nombres para buscar etiquetas por su nombre simple."""
    raiz = ET.parse(io.BytesIO(xml_bytes)).getroot()
    for elemento in raiz.iter():
        elemento.tag = elemento.tag.split("}")[-1]
    return raiz


def paginas_del_zip(ruta_zip):
    with zipfile.ZipFile(ruta_zip) as z:
        for nombre in z.namelist():
            if nombre.endswith(".atom"):
                yield parsear(z.read(nombre))


def paginas_del_feed_diario(feed, fecha):
    """Recorre el feed hacia atrás (enlace 'next') hasta pasar la fecha buscada."""
    url = feed + ".atom"
    while url:
        raiz = parsear(descargar(url))
        yield raiz
        fechas = [texto(e, "updated")[:10] for e in raiz.findall("entry")]
        if fechas and min(fechas) < fecha.isoformat():
            return
        siguiente = [l.get("href") for l in raiz.findall("link") if l.get("rel") == "next"]
        url = siguiente[0] if siguiente else None
        time.sleep(PAUSA)


def siguiente_mes(dia):
    return date(dia.year + dia.month // 12, dia.month % 12 + 1, 1)


def paginas(nombre, feed, desde, hasta):
    """Fechas recientes: feed diario. Fechas antiguas: ZIP mensual oficial (se guarda y no se repite)."""
    if (date.today() - desde).days <= 7:
        print(f"Leyendo feed diario ({nombre})...")
        yield from paginas_del_feed_diario(feed, desde)
        return
    mes = date(desde.year, desde.month, 1)
    while mes <= hasta:
        ruta_zip = SALIDA / f"{nombre}_{mes:%Y%m}.zip"
        if not ruta_zip.exists():
            try:
                print(f"Descargando ZIP mensual oficial ({nombre}, {mes:%m/%Y})...")
                ruta_zip.write_bytes(descargar(f"{feed}_{mes:%Y%m}.zip"))
            except urllib.error.HTTPError:
                print(f"El ZIP de {mes:%m/%Y} ({nombre}) aún no existe: recorriendo el feed diario...")
                yield from paginas_del_feed_diario(feed, max(desde, mes))
                mes = siguiente_mes(mes)
                continue
        yield from paginas_del_zip(ruta_zip)
        mes = siguiente_mes(mes)


# ---------- Extracción de cada licitación ----------

def texto(elemento, ruta):
    encontrado = elemento.find(ruta) if elemento is not None else None
    return (encontrado.text or "").strip() if encontrado is not None else ""


def importe(elemento, ruta):
    try:
        return float(texto(elemento, ruta))
    except ValueError:
        return None


def duracion_legible(elemento):
    """Convierte la duración del feed (p. ej. 2 ANN) en texto (2 años)."""
    if elemento is None or not elemento.text:
        return ""
    numero, codigo = elemento.text.strip(), elemento.get("unitCode", "")
    unidades = {"ANN": ("año", "años"), "MON": ("mes", "meses"), "DAY": ("día", "días"), "WEE": ("semana", "semanas")}
    singular, plural = unidades.get(codigo, (codigo, codigo))
    return f"{numero} {singular if numero in ('1', '1.0') else plural}".strip()


def leer_licitacion(entrada):
    datos = entrada.find("ContractFolderStatus")
    if datos is None:
        return None
    proyecto = datos.find("ProcurementProject")
    plazo = datos.find("TenderingProcess/TenderSubmissionDeadlinePeriod")
    duracion = datos.find(".//PlannedPeriod/DurationMeasure")
    enlace = entrada.find("link")
    codigo_nuts = texto(datos, ".//RealizedLocation/CountrySubentityCode") or texto(datos, ".//CountrySubentityCode")
    lugar = texto(datos, ".//RealizedLocation/CountrySubentity") or texto(datos, ".//CountrySubentity")
    return {
        "actualizado": texto(entrada, "updated"),
        "expediente": texto(datos, "ContractFolderID"),
        "organo": texto(datos, "LocatedContractingParty/Party/PartyName/Name"),
        "comunidad": COMUNIDADES.get(codigo_nuts[:4], lugar or "Sin datos"),
        "titulo": texto(proyecto, "Name"),
        "enlace": enlace.get("href", "") if enlace is not None else "",
        "importe_sin_iva": importe(proyecto, "BudgetAmount/TaxExclusiveAmount"),
        "importe_con_iva": importe(proyecto, "BudgetAmount/TotalAmount"),
        "duracion": duracion_legible(duracion),
        "cierre": f'{texto(plazo, "EndDate")} {texto(plazo, "EndTime")}'.strip(),
        "cpv": sorted({c.text for c in datos.findall(".//RequiredCommodityClassification/ItemClassificationCode") if c.text}),
        "pcap": [u.text for u in datos.findall("LegalDocumentReference/Attachment/ExternalReference/URI")],
        "ppt": [u.text for u in datos.findall("TechnicalDocumentReference/Attachment/ExternalReference/URI")],
        "fechas_anuncio": [  # fechas del anuncio de licitación (DOC_CN)
            texto(ref, "IssueDate")
            for aviso in datos.findall("ValidNoticeInfo") if texto(aviso, "NoticeTypeCode") == "DOC_CN"
            for ref in aviso.findall(".//AdditionalPublicationDocumentReference")
        ],
    }


# ---------- Filtros ----------

def sin_acentos(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def es_tecnologica(lic):
    titulo = sin_acentos(lic["titulo"])
    if PALABRAS_EXCLUIDAS.search(titulo):
        return False
    por_cpv = any(c.startswith(CPV_TI) for c in lic["cpv"])
    return por_cpv or bool(PALABRAS_TI.search(titulo))


def importe_valido(lic):
    return lic["importe_sin_iva"] is not None and lic["importe_sin_iva"] < IMPORTE_MAX


def tipo(lic):
    """Clasificación orientativa por CPV: servicios/desarrollo (72) o licencias/software (48)."""
    return "Servicios TI y desarrollo" if any(c.startswith("72") for c in lic["cpv"]) else "Software y licencias"


# ---------- Pliegos ----------

def nombre_carpeta(expediente):
    return re.sub(r"[^\w-]+", "-", expediente)[:50]


def descargar_pliegos(lic, solo_guardados=False):
    """Descarga PCAP y PPT, guarda su texto y devuelve el texto completo (vacío si no hay pliegos).
    Con solo_guardados=True no descarga nada: usa los textos ya guardados, si existen."""
    carpeta = SALIDA / "pliegos" / nombre_carpeta(lic["expediente"])
    carpeta.mkdir(parents=True, exist_ok=True)
    documentos = [("PCAP", u) for u in lic["pcap"]] + [("PPT", u) for u in lic["ppt"]]
    textos = []
    for n, (tipo_doc, url) in enumerate(documentos, 1):
        pdf = carpeta / f"{tipo_doc}_{n}.pdf"
        txt = pdf.with_suffix(".txt")
        if not txt.exists() and solo_guardados:
            continue
        if not txt.exists():  # si ya se descargó en otra ejecución, no se repite
            try:
                pdf.write_bytes(descargar(url))
                paginas_pdf = PdfReader(pdf).pages
                txt.write_text("".join(f"\n=== {pdf.name} · pág. {i} ===\n{p.extract_text() or ''}"
                                       for i, p in enumerate(paginas_pdf, 1)), encoding="utf-8")
            except Exception as error:
                print(f"   No se pudo procesar {tipo_doc} de {lic['expediente']}: {error}")
                continue
            time.sleep(PAUSA)
        textos.append(txt.read_text(encoding="utf-8"))
    return "\n".join(textos)


def frases(texto_pliego):
    """Divide el texto en frases limpias, sin índices, líneas de puntos ni pies de firma."""
    texto_pliego = re.sub(r"=== .*? ===", "\n", texto_pliego)
    for frase in re.split(r"(?<=[.;:])\s+|\n{2,}", texto_pliego):
        frase = re.sub(r"\s+", " ", frase).strip()
        ruido = re.search(r"https?://|C[oó]digo Seguro|Codi (de )?validaci|Firmado por|Signat electr", frase, re.I)
        if 30 < len(frase) and "....." not in frase and "____" not in frase and not ruido:
            yield frase[:350]


def fragmentos_clave(texto_pliego):
    """Para cada bloque, las frases del pliego que cumplen su regla, en el orden en que aparecen."""
    resultado = {bloque: [] for bloque in REGLAS}
    for frase in frases(texto_pliego):
        for bloque, (buscar, requisito, descartar) in REGLAS.items():
            if (len(resultado[bloque]) < MAX_FRAGMENTOS.get(bloque, 3) and re.search(buscar, frase, re.I)
                    and re.search(requisito, frase, re.I) and not re.search(descartar, frase, re.I)):
                resultado[bloque].append(frase)
                break
    return {bloque: lista for bloque, lista in resultado.items() if lista}


# ---------- Salida ----------

def guardar_csv(licitaciones):
    columnas = ["expediente", "organo", "titulo", "enlace", "importe_sin_iva", "importe_con_iva", "cierre", "cpv"]
    with open(SALIDA / "licitaciones.csv", "w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.writer(f, delimiter=";")
        escritor.writerow(columnas)
        for lic in licitaciones:
            escritor.writerow([", ".join(lic[c]) if c == "cpv" else lic[c] for c in columnas])


def guardar_datos_dia(fecha, licitaciones):
    """Guarda los datos del día para el panel (docs/datos/<fecha>.json)."""
    DATOS_WEB.mkdir(parents=True, exist_ok=True)
    campos = ["publicada", "expediente", "organo", "comunidad", "titulo", "enlace", "importe_sin_iva",
              "importe_con_iva", "duracion", "cierre", "cpv", "tipo", "fragmentos"]
    datos = [{c: lic.get(c) for c in campos} for lic in licitaciones]
    (DATOS_WEB / f"{fecha}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- Programa principal ----------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("desde", nargs="?", help="AAAA-MM-DD (por defecto, ayer)")
    parser.add_argument("hasta", nargs="?", help="AAAA-MM-DD (por defecto, igual que desde)")
    parser.add_argument("--sin-pliegos", action="store_true", help="no descargar pliegos nuevos")
    args = parser.parse_args()
    desde = date.fromisoformat(args.desde) if args.desde else date.today() - timedelta(days=1)
    hasta = date.fromisoformat(args.hasta) if args.hasta else desde
    dias = [(desde + timedelta(days=n)).isoformat() for n in range((hasta - desde).days + 1)]
    SALIDA.mkdir(exist_ok=True)

    # 1. Licitaciones anunciadas en esas fechas, en los dos feeds
    #    (cada actualización se repite en el feed: nos quedamos con la última)
    anunciadas = {}
    for nombre, feed in FEEDS.items():
        for raiz in paginas(nombre, feed, desde, hasta):
            for entrada in raiz.findall("entry"):
                lic = leer_licitacion(entrada)
                fechas = [f for f in lic["fechas_anuncio"] if f in dias] if lic else []
                if fechas:
                    lic["publicada"] = min(fechas)
                    anterior = anunciadas.get(lic["enlace"])
                    if anterior is None or lic["actualizado"] > anterior["actualizado"]:
                        anunciadas[lic["enlace"]] = lic

    # 2. Por cada día: solo web/software/IA y menos de 70.000 € sin IVA
    todas = []
    for dia in dias:
        del_dia = [l for l in anunciadas.values() if l["publicada"] == dia]
        seleccion = [l for l in del_dia if es_tecnologica(l) and importe_valido(l)]
        print(f"{dia}: anunciadas {len(del_dia)} · de web/software/IA y < {IMPORTE_MAX} €: {len(seleccion)}")

        # 3. Pliegos: descarga y fragmentos clave
        for i, lic in enumerate(seleccion, 1):
            print(f"   [{i}/{len(seleccion)}] {lic['expediente']} - {lic['titulo'][:60]}")
            lic["tipo"] = tipo(lic)
            lic["fragmentos"] = fragmentos_clave(descargar_pliegos(lic, solo_guardados=args.sin_pliegos))
        guardar_datos_dia(dia, seleccion)
        todas += seleccion

    # 4. Listado y panel web con todo el histórico
    guardar_csv(todas)
    generar_web(DATOS_WEB, Path("docs"))
    print(f"Listo: {SALIDA / 'licitaciones.csv'} y panel en docs/index.html")


if __name__ == "__main__":
    main()
