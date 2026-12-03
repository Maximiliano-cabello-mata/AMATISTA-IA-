"""Investigador Web Diurno con Gemini API + Google Search Grounding.

Diseñado para ejecutarse de DÍA en lotes pequeños y conservadores (sin tocar
límites de cuota de la API), dejando la destilación masiva para la NOCHE
(`destilador_gemini.yml`).

Reglas anti-alucinación:
- Usa `tools: [{"google_search": {}}]` sobre `gemini-2.5-flash`.
- Exige citas reales verificables en `groundingMetadata.groundingChunks` (>= 1 URL).
- Deduplica por `doc_id` en `conocimiento_3d.conocimiento_auditado` y respeta
  `conocimiento_3d.conocimiento_retirado`.
- Se detiene de forma limpia ante un error HTTP 429 sin reintentos agresivos.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

MODELO_POR_DEFECTO = "gemini-3.5-flash-lite"
MODELOS_RESPALDO = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-3-flash-preview",
)
ENDPOINT_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

TEMAS_INVESTIGACION_53: list[dict[str, str]] = [
    {
        "slug": "macro_lighting_eevee_cycles_53",
        "titulo": "Calibración física de iluminación macro (AREA/POINT, spread, exposición AgX) en Blender 5.3",
        "consulta": (
            "Investiga con fuentes oficiales y técnicas cómo calibrar potencias de luces AREA y POINT "
            "(ley del inverso del cuadrado, parámetro spread, tamaño de luz y exposición AgX) en escenas "
            "macro/producto de 5 a 20 cm en Blender 5.x (Cycles y EEVEE). Incluye rangos numéricos reales "
            "y código bpy válido en Blender 5.3."
        ),
    },
    {
        "slug": "volumetria_eevee_vs_cycles_53",
        "titulo": "Volumetría Principled Volume en Blender 5.3: EEVEE vs Cycles (humo, niebla, límites de dominio)",
        "consulta": (
            "Investiga las diferencias prácticas de ShaderNodeVolumePrincipled entre Blender 5.3 EEVEE "
            "(volumetric_tile_size, volumetric_samples, volumetric_start, volumetric_end, use_volumetric_shadows) "
            "y Cycles (volume_step_rate, volume_bounces), y cómo evitar bordes visibles en dominios cúbicos "
            "usando coordenadas Object. Incluye código bpy válido en Blender 5.3."
        ),
    },
    {
        "slug": "exportacion_video_mp4_ffmpeg_53",
        "titulo": "Exportación de video MP4 H.264 por Python en Blender 5.3 (media_type VIDEO y FFMPEG)",
        "consulta": (
            "Investiga el cambio de API en Blender 5.0-5.3 para renderizar animaciones a MP4 H.264 desde "
            "Python (scene.render.image_settings.media_type = 'VIDEO', file_format = 'FFMPEG', ffmpeg.format, "
            "codec, constant_rate_factor, ffmpeg_preset). Incluye ejemplo completo en bpy 5.3."
        ),
    },
    {
        "slug": "action_slots_channelbag_animacion_53",
        "titulo": "Sistema Action, ActionSlot y channelbag en animación Python de Blender 5.3",
        "consulta": (
            "Investiga cómo funciona la API oficial de Action, ActionSlot y channelbag en Blender 5.0-5.3 "
            "para insertar keyframes, modificar curvas F-Curve e interpolación sin usar el obsoleto action.fcurves. "
            "Incluye código bpy 5.3 verificado."
        ),
    },
    {
        "slug": "compositor_gpu_tiempo_real_53",
        "titulo": "Compositor GPU en tiempo real en Blender 5.3 (Glare, Fog Glow, Denoise, Cryptomatte)",
        "consulta": (
            "Investiga los nodos y API Python del Compositor GPU en Blender 5.x/5.3 (use_nodes, Glare Fog Glow, "
            "Color Balance, Denoise, Cryptomatte) para acabado cinematográfico limpio. Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "principled_bsdf_v2_materiales_avanzados_53",
        "titulo": "Principled BSDF v2 en Blender 5.3: sockets exactos para vidrio, telas, metales y piel",
        "consulta": (
            "Investiga los nombres exactos de sockets de ShaderNodeBsdfPrincipled en Blender 5.3 "
            "(Transmission Weight, Coat Weight, Sheen Weight, Subsurface Weight, Specular IOR Level, Thin Film) "
            "y valores físicamente plausibles para vidrio, metal cepillado, tela y piel en bpy 5.3."
        ),
    },
    {
        "slug": "geometry_nodes_atributos_smooth_angle_53",
        "titulo": "Geometry Nodes en Blender 5.3: Smooth by Angle, atributos, instancias y curvas procedurales",
        "consulta": (
            "Investiga el uso oficial de Geometry Nodes en Blender 5.3 desde Python (bpy.data.node_groups, "
            "GeometryNodeSetShadeSmooth, Smooth by Angle sin mesh.use_auto_smooth, instancias y curvas). "
            "Incluye código bpy 5.3 limpio."
        ),
    },
    {
        "slug": "agx_color_management_lookdev_53",
        "titulo": "Gestión de color AgX y OpenColorIO en Blender 5.3 para iluminación cinematográfica",
        "consulta": (
            "Investiga cómo configurar AgX, looks (Medium High Contrast, Punchy), exposure y gamma en "
            "scene.view_settings de Blender 5.3 para evitar luces quemadas y lograr alto rango dinámico "
            "en escenas noir y de producto. Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "mantaflow_openvdb_humo_realista_53",
        "titulo": "Simulación de humo y caché OpenVDB en Blender 5.3 (Mantaflow + importación VDB)",
        "consulta": (
            "Investiga las mejores prácticas para simular o importar humo en formato OpenVDB en Blender 5.3 "
            "(densidad, vorticity, dissolve, temperatura, Principled Volume y shader de atributos density/flame). "
            "Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "bmesh_hardsurface_bevel_weighted_normals_53",
        "titulo": "Modelado hard-surface limpio con BMesh, Bevel ANGLE y Weighted Normal en Blender 5.3",
        "consulta": (
            "Investiga las mejores prácticas de modelado hard-surface procedural con bmesh en Blender 5.3 "
            "(bevel con limit_method='ANGLE', Weighted Normal, recalc_face_normals, sin bpy.ops innecesarios). "
            "Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "eevee_raytracing_sombras_reflejos_53",
        "titulo": "EEVEE Next / BLENDER_EEVEE en Blender 5.3: Raytracing, sombras suaves y reflejos",
        "consulta": (
            "Investiga las propiedades Python exactas de scene.eevee en Blender 5.3 (use_raytracing, "
            "taa_render_samples, shadow_resolution_scale, gi_diffuse_bounces) y qué propiedades heredadas "
            "de 3.x/4.1 ya no existen. Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "grease_pencil_v3_api_53",
        "titulo": "Grease Pencil v3 en Blender 5.3: capas, trazos y materiales por Python",
        "consulta": (
            "Investiga la nueva API Python de Grease Pencil v3 en Blender 4.3-5.3 (bpy.data.grease_pencils_v3 "
            "o GreasePencil, layers, frames, drawings, strokes) y cómo migrar scripts antiguos. Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "gltf_usd_exportacion_pbr_53",
        "titulo": "Exportación glTF 2.0 y OpenUSD con materiales PBR en Blender 5.3",
        "consulta": (
            "Investiga las opciones oficiales de bpy.ops.export_scene.gltf y bpy.ops.wm.usd_export en Blender 5.3 "
            "para preservar materiales Principled BSDF (sheen, clearcoat, transmission), animaciones y cámaras."
        ),
    },
    {
        "slug": "cycles_optimizacion_denoising_light_tree_53",
        "titulo": "Optimización de render Cycles en Blender 5.3 (Adaptive Sampling, OIDN, Light Tree)",
        "consulta": (
            "Investiga cómo configurar Cycles en Blender 5.3 desde Python para equilibrar velocidad y calidad "
            "(use_adaptive_sampling, adaptive_threshold, use_denoising, denoiser='OPENIMAGEDENOISE', "
            "use_light_tree, max_bounces). Incluye código bpy 5.3."
        ),
    },
    {
        "slug": "rigging_constraints_camara_cinematografica_53",
        "titulo": "Rigs de cámara cinematográfica en Blender 5.3 (TRACK_TO, Follow Path, Depth of Field)",
        "consulta": (
            "Investiga cómo construir rigs de cámara cinematográfica en Blender 5.3 con bpy: lentes 50-85 mm, "
            "dof.use_dof, dof.focus_object, dof.aperture_fstop, TRACK_TO y FOLLOW_PATH suaves con curvas Bezier."
        ),
    },
    {
        "slug": "uv_unwrapping_baking_pbr_53",
        "titulo": "UV Unwrapping y Baking de mapas PBR (Normal, Roughness, AO) en Blender 5.3",
        "consulta": (
            "Investiga el flujo automatizado en Python para UV unwrap/pack y baking de mapas PBR "
            "(Normal, Roughness, Ambient Occlusion, Combined) en Cycles de Blender 5.3."
        ),
    },
]


def construir_prompt_investigacion(tema: dict[str, str]) -> str:
    return (
        "Eres un ingeniero técnico senior de Blender 5.3 y gráficos 3D.\n"
        "Usa Google Search para verificar información ACTUAL y REAL antes de responder.\n"
        f"Tema: {tema['titulo']}\n"
        f"Objetivo: {tema['consulta']}\n\n"
        "Entrega una receta técnica densa, limpia y ejecutable en español con esta estructura exacta:\n"
        "1. Principio técnico y parámetros verificados (con números reales).\n"
        "2. Trampas o APIs obsoletas a evitar en Blender 5.3.\n"
        "3. Fragmento mínimo ejecutable en Python (`bpy`) compatible con Blender 5.3.\n"
        "No inventes propiedades ni sockets que no hayas verificado."
    )


def extraer_citas_grounding(respuesta_api: dict) -> list[dict[str, str]]:
    """Extrae URLs y títulos reales desde groundingMetadata.groundingChunks."""
    cands = respuesta_api.get("candidates") or []
    if not cands:
        return []
    gm = cands[0].get("groundingMetadata") or {}
    chunks = gm.get("groundingChunks") or []
    citas: list[dict[str, str]] = []
    vistas: set[str] = set()
    for ch in chunks:
        web = ch.get("web") or {}
        uri = str(web.get("uri") or "").strip()
        titulo = str(web.get("title") or "").strip()
        if uri and uri not in vistas:
            vistas.add(uri)
            citas.append({"titulo": titulo or uri, "url": uri})
    return citas


def extraer_texto_respuesta(respuesta_api: dict) -> str:
    cands = respuesta_api.get("candidates") or []
    if not cands:
        return ""
    partes = (cands[0].get("content") or {}).get("parts") or []
    return "\n".join(str(p.get("text") or "") for p in partes if p.get("text")).strip()


def consultar_gemini_con_busqueda(
    tema: dict[str, str],
    api_key: str,
    modelo: str = MODELO_POR_DEFECTO,
    timeout_s: int = 60,
) -> dict:
    """Ejecuta una consulta a Gemini API con Google Search Grounding activado y respaldo de modelo."""
    candidatos = [modelo] + [m for m in MODELOS_RESPALDO if m != modelo]
    ultimo_error: Exception | None = None
    for mod in candidatos:
        url = f"{ENDPOINT_BASE}/{mod}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": construir_prompt_investigacion(tema)}]}],
            "tools": [{"google_search": {}}],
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
            citas = extraer_citas_grounding(data)
            queries = ((data.get("candidates") or [{}])[0].get("groundingMetadata") or {}).get("webSearchQueries") or []
            return {"texto": texto, "citas": citas, "queries": queries, "modelo": mod}
        except urllib.error.HTTPError as exc:
            ultimo_error = exc
            if exc.code in (404, 400, 429):
                continue
            raise
    if ultimo_error is not None:
        raise ultimo_error
    raise RuntimeError("No se pudo consultar ningún modelo Gemini")


def construir_documento_mongo(tema: dict[str, str], resultado: dict) -> dict | None:
    """Construye el documento listo para `conocimiento_auditado`, o None si no pasa
    la puerta anti-alucinación (mínimo 1 cita web real y >= 60 palabras).
    """
    texto = str(resultado.get("texto") or "").strip()
    citas = resultado.get("citas") or []
    if not citas or len(texto.split()) < 60:
        return None
    lineas_citas = "\n".join(f"- [{c['titulo']}]({c['url']})" for c in citas[:8])
    receta_completa = f"{texto}\n\n### Fuentes web verificadas (Google Search Grounding)\n{lineas_citas}"
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")
    return {
        "doc_id": f"google_search_53::{tema['slug']}",
        "titulo": tema["titulo"],
        "fuente": "gemini-google-search",
        "tipo": "investigacion_web_53",
        "receta_53": receta_completa,
        "compatibilidad_53": "vigente_5_3",
        "fuentes_grounding": citas[:10],
        "consultas_busqueda": resultado.get("queries") or [],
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
    llamador=consultar_gemini_con_busqueda,
) -> dict:
    """Ejecuta un lote conservador de investigación web diurna y guarda en MongoDB."""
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
        try:
            res = llamador(tema, api_key, modelo=modelo)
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
