"""Investigador Web Diurno (Fetch directo de documentación oficial 5.3 + Gemini API).

Diseñado para ejecutarse de DÍA en lotes conservadores sin tocar límites de
cuota del Free Tier de Gemini (sin depender de `google_search` de pago),
dejando la destilación masiva de Zyte/MongoDB para la NOCHE (`destilador_gemini.yml`).

Flujo verificado anti-alucinación:
1. Descarga directamente las páginas oficiales reales (docs.blender.org/manual/en/5.3,
   docs.blender.org/api/5.3, developer.blender.org/docs) vía HTTP en Python.
2. Extrae el texto técnico limpio (HTMLParser) y exige contenido real (>= 200 caracteres).
3. Envía ese texto real a `gemini-3.5-flash-lite` (con rotación sobre el pool activo)
   para sintetizar una receta ejecutable en Blender 5.3 citando las URLs reales.
4. Guarda en `conocimiento_3d.conocimiento_auditado` respetando `conocimiento_retirado`.
"""

from __future__ import annotations

import argparse
import html.parser
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

MODELO_POR_DEFECTO = "gemini-3.5-flash-lite"
MODELOS_RESPALDO = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-3-flash-preview",
    "gemma-4-31b-it",
)
ENDPOINT_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
USER_AGENT = "AmatistaInvestigador/1.0 (+https://github.com/Maximiliano-cabello-mata/AMATISTA-IA-)"

TEMAS_INVESTIGACION_53: list[dict] = [
    {
        "slug": "macro_lighting_eevee_cycles_53",
        "titulo": "Calibración física de iluminación macro (AREA/POINT, spread, exposición AgX) en Blender 5.3",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/lights/light_object.html",
            "https://docs.blender.org/manual/en/5.3/render/color_management/index.html",
        ],
        "objetivo": (
            "Sintetiza cómo calibrar potencias de luces AREA y POINT (ley del inverso del cuadrado, "
            "parámetro spread, tamaño de luz y exposición AgX) en escenas macro/producto en Blender 5.3 "
            "con código bpy verificado."
        ),
    },
    {
        "slug": "volumetria_eevee_vs_cycles_53",
        "titulo": "Volumetría Principled Volume en Blender 5.3: EEVEE vs Cycles (humo, niebla, límites de dominio)",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/eevee/render_settings/volumetrics.html",
            "https://docs.blender.org/manual/en/5.3/render/shader_nodes/shader/volume_principled.html",
        ],
        "objetivo": (
            "Sintetiza parámetros exactos de ShaderNodeVolumePrincipled y ajustes de volumetría en "
            "EEVEE 5.3 (volumetric_tile_size, volumetric_samples, start/end) vs Cycles, con código bpy 5.3."
        ),
    },
    {
        "slug": "exportacion_video_mp4_ffmpeg_53",
        "titulo": "Exportación de video MP4 H.264 por Python en Blender 5.3 (media_type VIDEO y FFMPEG)",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/output/properties/output.html",
            "https://docs.blender.org/api/5.3/bpy.types.ImageFormatSettings.html",
        ],
        "objetivo": (
            "Sintetiza las propiedades exactas de Blender 5.3 para renderizar animaciones a MP4 H.264 "
            "por Python (image_settings.media_type, file_format, ffmpeg.format, codec, CRF) con código bpy 5.3."
        ),
    },
    {
        "slug": "action_slots_channelbag_animacion_53",
        "titulo": "Sistema Action, ActionSlot y channelbag en animación Python de Blender 5.3",
        "urls": [
            "https://docs.blender.org/api/5.3/bpy.types.ActionSlot.html",
            "https://docs.blender.org/api/5.3/bpy.types.Action.html",
        ],
        "objetivo": (
            "Sintetiza el uso oficial de Action, ActionSlot y channelbag en Blender 5.3 Python API "
            "para insertar keyframes y manipular curvas sin APIs deprecadas."
        ),
    },
    {
        "slug": "principled_bsdf_v2_materiales_avanzados_53",
        "titulo": "Principled BSDF v2 en Blender 5.3: sockets exactos para vidrio, telas, metales y papel",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/shader_nodes/shader/principled.html",
            "https://docs.blender.org/manual/en/5.3/render/shader_nodes/shader/translucent.html",
        ],
        "objetivo": (
            "Sintetiza los sockets exactos de Principled BSDF v2 en Blender 5.3 (Transmission Weight, "
            "Coat Weight, Sheen Weight, Specular IOR Level, Emission Color/Strength) con recetas PBR y código bpy."
        ),
    },
    {
        "slug": "eevee_raytracing_sombras_reflejos_53",
        "titulo": "EEVEE en Blender 5.3: Raytracing, sombras suaves y propiedades scene.eevee",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/eevee/render_settings/raytracing.html",
            "https://docs.blender.org/api/5.3/bpy.types.SceneEEVEE.html",
        ],
        "objetivo": (
            "Sintetiza las propiedades Python exactas de scene.eevee en Blender 5.3 (use_raytracing, "
            "taa_render_samples, sombras) y qué propiedades legadas ya no existen."
        ),
    },
    {
        "slug": "cycles_optimizacion_denoising_53",
        "titulo": "Optimización de Cycles en Blender 5.3 (Adaptive Sampling, OIDN, Light Tree)",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/sampling.html",
            "https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/light_paths.html",
        ],
        "objetivo": (
            "Sintetiza cómo configurar Cycles en Blender 5.3 desde Python para máxima calidad/velocidad "
            "(adaptive sampling, OpenImageDenoise, bounces, volumetría)."
        ),
    },
    {
        "slug": "camara_dof_cinematografica_53",
        "titulo": "Cámara cinematográfica y Depth of Field óptico en Blender 5.3",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/render/cameras.html",
            "https://docs.blender.org/api/5.3/bpy.types.CameraDOFSettings.html",
        ],
        "objetivo": (
            "Sintetiza cómo configurar lentes, dof.use_dof, focus_object, aperture_fstop y constraints "
            "TRACK_TO para encuadres cinematográficos limpios en Blender 5.3."
        ),
    },
    {
        "slug": "geometry_nodes_atributos_smooth_53",
        "titulo": "Geometry Nodes en Blender 5.3: Smooth by Angle, atributos e instancias",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/modeling/geometry_nodes/index.html",
            "https://docs.blender.org/manual/en/5.3/modeling/geometry_nodes/mesh/write/set_shade_smooth.html",
        ],
        "objetivo": (
            "Sintetiza cómo configurar Geometry Nodes y sombreado suave en Blender 5.3 por Python "
            "sin usar el eliminado mesh.use_auto_smooth."
        ),
    },
    {
        "slug": "compositor_gpu_tiempo_real_53",
        "titulo": "Compositor GPU en Blender 5.3: Glare, Denoise y postprocesado limpio",
        "urls": [
            "https://docs.blender.org/manual/en/5.3/compositing/introduction.html",
            "https://docs.blender.org/manual/en/5.3/compositing/types/filter/glare.html",
        ],
        "objetivo": (
            "Sintetiza cómo activar el compositor GPU y nodos Glare (Fog Glow) en Blender 5.3 por Python "
            "como reemplazo moderno del antiguo eevee.use_bloom."
        ),
    },
]


class _ExtractorTextoHTML(html.parser.HTMLParser):
    """Extrae texto limpio ignorando scripts, estilos y navegación."""

    def __init__(self) -> None:
        super().__init__()
        self._ignorar = 0
        self._partes: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style", "nav", "footer", "header", "noscript"):
            self._ignorar += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "nav", "footer", "header", "noscript") and self._ignorar > 0:
            self._ignorar -= 1

    def handle_data(self, data: str) -> None:
        if self._ignorar == 0:
            t = data.strip()
            if t:
                self._partes.append(t)

    def texto(self) -> str:
        bruto = " ".join(self._partes)
        return re.sub(r"\s+", " ", bruto).strip()


def descargar_fuentes_tema(urls: list[str], max_chars_por_url: int = 5500, timeout_s: int = 20) -> list[dict[str, str]]:
    """Descarga y extrae texto real de cada URL oficial (HTTP 200)."""
    descargadas: list[dict[str, str]] = []
    for url in urls:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                if resp.status != 200:
                    continue
                raw = resp.read().decode("utf-8", errors="ignore")
        except Exception:
            continue
        parser = _ExtractorTextoHTML()
        parser.feed(raw)
        txt = parser.texto()
        if len(txt) >= 200:
            m_tit = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
            titulo = re.sub(r"\s+", " ", m_tit.group(1)).strip() if m_tit else url
            descargadas.append({"url": url, "titulo": titulo, "texto": txt[:max_chars_por_url]})
    return descargadas


def construir_prompt_investigacion(tema: dict, fuentes_descargadas: list[dict[str, str]]) -> str:
    bloques = "\n\n".join(
        f"--- FUENTE REAL: {f['titulo']} ({f['url']}) ---\n{f['texto']}"
        for f in fuentes_descargadas
    )
    return (
        "Eres un ingeniero técnico senior de Blender 5.3 y gráficos 3D.\n"
        "A continuación tienes extractos REALES recién descargados de la documentación oficial de Blender 5.3.\n"
        "Usa ÚNICAMENTE hechos, propiedades y APIs respaldados por estos extractos.\n\n"
        f"Tema: {tema['titulo']}\n"
        f"Objetivo: {tema['objetivo']}\n\n"
        f"{bloques}\n\n"
        "Entrega una receta técnica densa, limpia y ejecutable en español con esta estructura:\n"
        "1. Principio técnico y parámetros verificados.\n"
        "2. Trampas o APIs obsoletas a evitar en Blender 5.3.\n"
        "3. Fragmento mínimo ejecutable en Python (`bpy`) compatible con Blender 5.3.\n"
    )


def extraer_texto_respuesta(respuesta_api: dict) -> str:
    cands = respuesta_api.get("candidates") or []
    if not cands:
        return ""
    partes = (cands[0].get("content") or {}).get("parts") or []
    return "\n".join(str(p.get("text") or "") for p in partes if p.get("text")).strip()


def consultar_gemini_con_fuentes(
    tema: dict,
    fuentes_descargadas: list[dict[str, str]],
    api_key: str,
    modelo: str = MODELO_POR_DEFECTO,
    timeout_s: int = 60,
) -> dict:
    """Sintetiza el texto oficial descargado usando el pool gratuito activo de Gemini."""
    candidatos = [modelo] + [m for m in MODELOS_RESPALDO if m != modelo]
    prompt = construir_prompt_investigacion(tema, fuentes_descargadas)
    ultimo_error: Exception | None = None
    for mod in candidatos:
        url = f"{ENDPOINT_BASE}/{mod}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            texto = extraer_texto_respuesta(data)
            citas = [{"titulo": f["titulo"], "url": f["url"]} for f in fuentes_descargadas]
            return {"texto": texto, "citas": citas, "modelo": mod}
        except urllib.error.HTTPError as exc:
            ultimo_error = exc
            if exc.code in (404, 400, 429):
                continue
            raise
    if ultimo_error is not None:
        raise ultimo_error
    raise RuntimeError("No se pudo consultar ningún modelo Gemini")


def construir_documento_mongo(tema: dict, resultado: dict) -> dict | None:
    """Construye el documento listo para `conocimiento_auditado`, exigiendo >= 1 cita real y >= 60 palabras."""
    texto = str(resultado.get("texto") or "").strip()
    citas = resultado.get("citas") or []
    if not citas or len(texto.split()) < 60:
        return None
    lineas_citas = "\n".join(f"- [{c['titulo']}]({c['url']})" for c in citas[:8])
    receta_completa = f"{texto}\n\n### Fuentes oficiales verificadas\n{lineas_citas}"
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")
    return {
        "doc_id": f"google_search_53::{tema['slug']}",
        "titulo": tema["titulo"],
        "fuente": "gemini-docs-oficiales-53",
        "tipo": "investigacion_web_53",
        "texto": receta_completa,
        "receta_53": receta_completa,
        "compatibilidad_53": "vigente_5_3",
        "fuentes_grounding": citas[:10],
        "modelo_destilacion": resultado.get("modelo") or MODELO_POR_DEFECTO,
        "origen_destilacion": "github_actions_investigador_diurno",
        "actualizado_en": ahora,
    }


def ejecutar_ciclo_diurno(
    max_temas: int = 5,
    pausa_s: float = 6.0,
    modelo: str = MODELO_POR_DEFECTO,
    forzar: bool = False,
    simulacro: bool = False,
    carpeta_salida: Path | None = None,
    descargador=descargar_fuentes_tema,
    llamador=consultar_gemini_con_fuentes,
) -> dict:
    """Ejecuta un lote conservador de extracción oficial + síntesis Gemini y guarda en MongoDB."""
    api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not api_key and not simulacro:
        raise RuntimeError("Falta GOOGLE_API_KEY en el entorno")

    uri_lectura = os.environ.get("MONGO_URI_LECTURA") or os.environ.get("MONGO_URI") or ""
    uri_promo = os.environ.get("MONGO_URI_PROMOCION") or uri_lectura
    db_nombre = os.environ.get("MONGO_DATABASE", "conocimiento_3d")

    ya_existentes: set[str] = set()
    col_destino = None
    if uri_lectura and not simulacro:
        from pymongo import MongoClient

        cli_lec = MongoClient(uri_lectura, serverSelectionTimeoutMS=15000)
        db_lec = cli_lec[db_nombre]
        for col_n in ("conocimiento_auditado", "conocimiento_retirado"):
            for d in db_lec[col_n].find({"doc_id": {"$regex": "^google_search_53::"}}, {"_id": 0, "doc_id": 1}):
                if d.get("doc_id"):
                    ya_existentes.add(str(d["doc_id"]))
        if uri_promo:
            cli_pro = MongoClient(uri_promo, serverSelectionTimeoutMS=15000)
            col_destino = cli_pro[db_nombre]["conocimiento_auditado"]

    pendientes = [
        t for t in TEMAS_INVESTIGACION_53
        if forzar or f"google_search_53::{t['slug']}" not in ya_existentes
    ][:max_temas]

    resumen = {
        "modelo": modelo,
        "pendientes_evaluados": len(pendientes),
        "guardados_mongo": 0,
        "rechazados_sin_citas": 0,
        "errores_429": 0,
        "detalles": [],
    }

    for idx, tema in enumerate(pendientes):
        if simulacro:
            resumen["detalles"].append({"slug": tema["slug"], "estado": "simulacro"})
            continue

        fuentes = descargador(tema["urls"])
        if not fuentes:
            resumen["rechazados_sin_citas"] += 1
            resumen["detalles"].append({"slug": tema["slug"], "estado": "sin_fuentes_descargadas"})
            continue

        try:
            res = llamador(tema, fuentes, api_key, modelo=modelo)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                resumen["errores_429"] += 1
                resumen["detalles"].append({"slug": tema["slug"], "estado": "429_pausado"})
                break
            resumen["detalles"].append({"slug": tema["slug"], "estado": f"http_{exc.code}"})
            continue
        except Exception as exc:
            resumen["detalles"].append({"slug": tema["slug"], "estado": f"error:{exc}"})
            continue

        doc = construir_documento_mongo(tema, res)
        if doc is None:
            resumen["rechazados_sin_citas"] += 1
            resumen["detalles"].append({"slug": tema["slug"], "estado": "rechazado_sin_citas"})
        else:
            if col_destino is not None:
                col_destino.update_one({"doc_id": doc["doc_id"]}, {"$set": doc}, upsert=True)
            resumen["guardados_mongo"] += 1
            resumen["detalles"].append({
                "slug": tema["slug"],
                "estado": "guardado",
                "modelo": res.get("modelo"),
                "citas": len(doc["fuentes_grounding"]),
                "urls": [c["url"] for c in doc["fuentes_grounding"][:3]],
            })

        if idx + 1 < len(pendientes) and pausa_s > 0:
            time.sleep(pausa_s)

    if carpeta_salida is not None:
        carpeta_salida.mkdir(parents=True, exist_ok=True)
        (carpeta_salida / "estado_investigador_diurno.json").write_text(
            json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return resumen


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-temas", type=int, default=5)
    parser.add_argument("--pausa-s", type=float, default=6.0)
    parser.add_argument("--modelo", default=MODELO_POR_DEFECTO)
    parser.add_argument("--forzar", action="store_true")
    parser.add_argument("--simulacro", action="store_true")
    args = parser.parse_args(argv)

    carpeta = Path("laboratorio_24h/resultados/investigador_diurno")
    res = ejecutar_ciclo_diurno(
        max_temas=args.max_temas,
        pausa_s=args.pausa_s,
        modelo=args.modelo,
        forzar=args.forzar,
        simulacro=args.simulacro,
        carpeta_salida=carpeta,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
