# [REVISION 2026-11-27] Pruebas sin red del laboratorio Gemini.
"""Pruebas unitarias del sandbox lab-limites-gemini (sin red ni gasto de cuota)."""
import banco_limites as B


def test_deteccion_proveedor_y_endpoints():
    """Prueba: deteccion proveedor y endpoints."""
    assert B.detectar_proveedor("AQ.abc123") == "aistudio"
    assert B.detectar_proveedor("AQ.abc123", "vertex") == "vertex"
    assert B.detectar_proveedor("AIzaSy123") == "aistudio"
    assert "aiplatform.googleapis.com" in B.url_endpoint("gemini-3.5-flash", "vertex")
    assert "generativelanguage.googleapis.com" in B.url_endpoint("gemini-3.5-flash", "aistudio")


def test_construir_prompt_con_canon_y_busqueda():
    """Prueba: construir prompt con canon y busqueda."""
    canon = {
        "documentos": {"g7b/ingesta": {"titulo": "Ingesta"}},
        "fragmentos": [
            {"documento_id": "g7b/ingesta", "seccion": "4. El embudo", "texto": "Etapas del embudo."},
            {"documento_id": "g7b/seleccion-documental", "seccion": "Utilidad", "texto": "Parámetro y efecto."},
            {"documento_id": "ia/criterios", "seccion": "C1", "texto": "Solo datos del documento."},
        ],
    }
    prompt, citas = B.construir_prompt_con_canon(canon)
    assert "Etapas del embudo." in prompt and "g7b/ingesta · 4. El embudo" in citas
    assert len(B.buscar_fragmentos_canon(canon, "etapas del embudo")) == 1


def test_resumen_limites_y_429():
    """Prueba: resumen limites y 429."""
    llamadas = [
        {"ok": True, "status": 200, "latencia_s": 0.5, "tokens_entrada": 100, "tokens_salida": 20},
        {"ok": True, "status": 200, "latencia_s": 1.5, "tokens_entrada": 200, "tokens_salida": 40},
        {"ok": False, "status": 429, "latencia_s": 0.2, "tokens_entrada": 0, "tokens_salida": 0},
    ]
    r = B.resumir_limites(llamadas, 6.0)
    assert r["total_llamadas"] == 3 and r["exitosas"] == 2 and r["errores_429"] == 1
    assert r["rpm_efectivo"] == 30.0 and r["latencia_p50_s"] == 1.0


def test_calificar_y_renderizar_html(tmp_path):
    """Prueba: calificar y renderizar html."""
    clave = {"documentos": {"d1": {"esperado": "aceptar"}, "d2": {"esperado": "rechazar"}}}
    res = [
        {"doc_id": "d1", "titulo": "Bueno", "esperado": "aceptar", "tipo_sembrado": "bueno", "v3_decision": "aceptar",
         "status": 200, "latencia_s": 0.8, "ia": {"decision": "aceptar", "motivo": "ok", "pista_para_8b": "p1"}},
        {"doc_id": "d2", "titulo": "Malo", "esperado": "rechazar", "tipo_sembrado": "dato_invertido", "v3_decision": "aceptar",
         "status": 200, "latencia_s": 0.9, "ia": {"decision": "rechazar", "motivo": "dato al revés", "pista_para_8b": "p2"}},
    ]
    cal = B.calificar_contra_clave(res, clave)
    assert cal == {"buenos_aceptados": [1, 1], "malos_detenidos": [1, 1], "malos_que_pasan": 0}
    html_out = tmp_path / "reporte.html"
    B.renderizar_html({
        "fecha": "2026-11-24", "modelo": "gemini-2.5-flash", "proveedor": "vertex",
        "limites": B.resumir_limites([{"ok": True, "status": 200, "latencia_s": 0.8, "tokens_entrada": 50, "tokens_salida": 10}], 1.0),
        "calificacion_gemini": cal, "referencia_local_v3": {"malos_detenidos": "9/13", "buenos_aceptados": "13/22"},
        "resultados": res,
    }, html_out)
    texto = html_out.read_text(encoding="utf-8")
    assert "Bueno" in texto and "dato al revés" in texto and "gemini-2.5-flash" in texto


def test_ordenar_documentos_pesados_prioriza_manual_y_longitud():
    """Prueba: ordenar documentos pesados prioriza manual y longitud."""
    docs = [
        {"doc_id": "corto", "fuente": "blender-stackexchange", "texto": "uno dos tres"},
        {"doc_id": "privado", "fuente": "interna", "texto": "palabra " * 500},
        {"doc_id": "manual_pesado", "fuente": "blender-manual", "texto": "render cycles samples " * 200},
        {"doc_id": "manual_corto", "fuente": "blender-manual", "texto": "render cycles"},
        {"doc_id": "visto", "fuente": "blender-manual", "texto": "render " * 900},
    ]
    cola = B.ordenar_documentos_pesados(docs, {"visto"})
    # Round-robin entre fuentes: manual y foro alternan; dentro de cada fuente, el más pesado primero.
    assert [d["doc_id"] for d in cola] == ["manual_pesado", "corto", "manual_corto"]


def test_empaquetado_y_rotacion_multipool_e_inyeccion_sqlite(tmp_path):
    """Prueba sin red: empaquetado ×N, parseo tolerante (JSON + vallas Gemma), rotación 4-pools e inyección SQLite."""
    import sqlite3

    paq = [
        {"doc_id": "d_uno", "fuente": "blender-manual", "licencia": "CC-BY-SA-4.0", "titulo": "Extrude", "url": "https://x/1", "texto": "extrude mesh node " * 30},
        {"doc_id": "d_dos", "fuente": "blender-stackexchange", "licencia": "CC-BY-SA-4.0", "titulo": "Cycles", "url": "https://x/2", "texto": "cycles samples noise " * 30},
    ]
    prompt = B.armar_prompt_paquete(paq, palabras_max=20)
    assert "--- DOCUMENTO 1 ---" in prompt and "doc_id: d_dos" in prompt

    salida_fenced = """```json
    {"resultados": [
      {"doc_id": "d_uno", "decision": "aceptar", "compatibilidad_53": "vigente_5_3", "receta_53": "Problema: extruir caras. Solución en Blender 5.3: usar GeometryNodeExtrudeMesh conectado a Group Output con Offset Scale en 0.05 y modo Faces activado para extrusión limpia."},
      {"doc_id": "d_dos", "decision": "rechazar", "compatibilidad_53": "vigente_5_3", "receta_53": ""}
    ]}
    ```"""
    mapa = B.parsear_respuesta_paquete(salida_fenced, ["d_uno", "d_dos"])
    assert mapa["d_uno"]["decision"] == "aceptar" and mapa["d_dos"]["decision"] == "rechazar"

    enfriamientos = {"gemini-3.5-flash-lite": 9999999999.0}
    orden = B.elegir_pool_rotacion(enfriamientos, turno=0, pools=("gemini-3.5-flash-lite", "gemini-3.1-flash-lite-preview", "gemma-4-31b-it"))
    assert orden[0] == "gemini-3.1-flash-lite-preview" and orden[-1] == "gemini-3.5-flash-lite"

    sq = tmp_path / "test_rag.sqlite"
    con = sqlite3.connect(str(sq))
    con.executescript(
        """
        CREATE TABLE documentos (doc_id TEXT PRIMARY KEY, fuente TEXT, titulo TEXT, url TEXT, version_blender TEXT, dominio TEXT, peso_confianza REAL, metadatos_json TEXT);
        CREATE TABLE fragmentos (frag_id INTEGER PRIMARY KEY AUTOINCREMENT, clave_unica TEXT UNIQUE, doc_id TEXT, orden INTEGER, fuente TEXT, titulo TEXT, seccion TEXT, url TEXT, texto TEXT, texto_contextual TEXT, operadores_bpy TEXT, tiene_codigo INTEGER, nivel_confianza TEXT, peso_confianza REAL, version_blender TEXT, dominio TEXT, prioridad_vector INTEGER, tiene_vector INTEGER);
        INSERT INTO documentos VALUES ('d_uno', 'blender-manual', 'Extrude', 'https://x/1', '5.3', 'geometry_nodes', 1.2, '{}');
        """
    )
    con.commit()
    con.close()

    n_iny = B.inyectar_recetas_en_sqlite_d(
        [{"doc_id": "d_uno", "decision": "aceptar", "modelo": "gemini-3.5-flash-lite", "compatibilidad_53": "vigente_5_3", "receta_53": mapa["d_uno"]["receta_53"]}],
        ruta_sqlite=sq,
    )
    assert n_iny == 1


def test_inyeccion_valida_api_53_antes_de_inyectar(tmp_path):
    """Una receta con API inexistente en Blender 5.3 entra con nivel bajo y no sube su documento."""
    import json
    import sqlite3

    import pytest

    if B._validador_api_53() is None:
        pytest.skip("validador_api_53 o su volcado de la API no están disponibles")
    sq = tmp_path / "rag.sqlite"
    con = sqlite3.connect(str(sq))
    con.executescript(
        """
        CREATE TABLE documentos (doc_id TEXT PRIMARY KEY, fuente TEXT, titulo TEXT, url TEXT, version_blender TEXT, dominio TEXT, peso_confianza REAL, metadatos_json TEXT);
        CREATE TABLE fragmentos (frag_id INTEGER PRIMARY KEY AUTOINCREMENT, clave_unica TEXT UNIQUE, doc_id TEXT, orden INTEGER, fuente TEXT, titulo TEXT, seccion TEXT, url TEXT, texto TEXT, texto_contextual TEXT, operadores_bpy TEXT, tiene_codigo INTEGER, nivel_confianza TEXT, peso_confianza REAL, version_blender TEXT, dominio TEXT, prioridad_vector INTEGER, tiene_vector INTEGER);
        INSERT INTO documentos VALUES ('mala', 'blender-stackexchange', 'Compositor', '', '5.3', 'render', 1.0, '{}');
        INSERT INTO documentos VALUES ('buena', 'blender-manual', 'Raytracing', '', '5.3', 'render', 1.0, '{}');
        """
    )
    con.commit()
    relleno = " Ajusta los parámetros del nodo y verifica el resultado en el visor antes de renderizar la escena final."
    n = B.inyectar_recetas_en_sqlite_d([
        {"doc_id": "mala", "decision": "aceptar", "compatibilidad_53": "migrado_rosetta_5_3",
         "receta_53": "Con bpy habilita bpy.context.scene.use_nodes = True y accede a tree = bpy.context.scene.node_tree para añadir nodos." + relleno},
        {"doc_id": "buena", "decision": "aceptar", "compatibilidad_53": "vigente_5_3",
         "receta_53": "Con bpy activa bpy.context.scene.eevee.use_raytracing = True y bpy.context.scene.render.engine = 'BLENDER_EEVEE'." + relleno},
    ], ruta_sqlite=sq)
    assert n == 2
    filas = dict(con.execute("SELECT doc_id, nivel_confianza || '|' || peso_confianza FROM fragmentos").fetchall())
    assert filas["mala"] == "destilado_api_invalida|0.8" and filas["buena"] == "destilado_maestro_53|1.35"
    docs = {d: (p, json.loads(m)) for d, p, m in con.execute("SELECT doc_id, peso_confianza, metadatos_json FROM documentos")}
    assert docs["mala"][0] == 1.0 and docs["buena"][0] == 1.3          # la inválida no sube su documento
    assert "Scene.node_tree" in docs["mala"][1]["validacion_api_53"]["errores"][0]
    con.close()


def test_inyeccion_mongo_respeta_retirados_y_upsert():
    """Verifica que inyectar_recetas_en_mongo escriba solo aceptadas largas y omita retirados."""
    llamadas = []

    class _ColFalsa:
        def update_one(self, filtro, update, upsert=False):
            llamadas.append((filtro, update, upsert))

    receta_ok = "Problema: extruir malla en Blender 5.3. Solución: usar GeometryNodeExtrudeMesh con Offset Scale 0.05 en modo Faces para mantener topología limpia."
    n = B.inyectar_recetas_en_mongo(
        [
            {"doc_id": "d_ok", "decision": "aceptar", "modelo": "gemini-3.5-flash-lite", "compatibilidad_53": "vigente_5_3", "receta_53": receta_ok},
            {"doc_id": "d_ret", "decision": "aceptar", "modelo": "gemini-3.5-flash-lite", "compatibilidad_53": "vigente_5_3", "receta_53": receta_ok},
            {"doc_id": "d_rech", "decision": "rechazar", "modelo": "gemini-3.5-flash-lite", "receta_53": ""},
        ],
        {"d_ok": {"doc_id": "d_ok", "fuente": "blender-manual", "titulo": "Extrude", "url": "https://x", "texto": "contenido"}},
        _ColFalsa(),
        retirados={"d_ret"},
    )
    assert n == 1
    assert len(llamadas) == 1
    filtro, upd, upsert = llamadas[0]
    assert filtro == {"doc_id": "d_ok"} and upsert is True
    assert upd["$set"]["receta_53"] == receta_ok
    assert upd["$setOnInsert"]["auditoria"]["puerta"] == "amatista-ia/laboratorio_24h"


def test_filtro_calidad_53_y_prioridad_oleadas():
    """Verifica el filtrado determinista contra micro-stubs, índices, notas viejas y ruido web."""
    # Rechazos esperados
    assert B.es_candidato_calidad_53(
        {"doc_id": "apisym53::bpy.types.Region.tag_redraw", "fuente": "blender-api-python", "titulo": "tag_redraw", "texto": "tag_redraw()"}
    ) == (False, "apisym_stub_corto")
    assert B.es_candidato_calidad_53(
        {"doc_id": "apisym53::aud.CODEC_MP3", "fuente": "blender-api-python", "titulo": "aud", "texto": "x" * 600}
    ) == (False, "apisym_modulo_no_3d")
    assert B.es_candidato_calidad_53(
        {"doc_id": "id_icon", "fuente": "blender-api-python", "titulo": "Icon Items - Blender Python API", "texto": "NONE : NONE " * 200}
    ) == (False, "api_indice_o_modulo_no_3d")
    assert B.es_candidato_calidad_53(
        {"doc_id": "id_old", "fuente": "blender-notas-version", "titulo": "EEVEE", "url": "https://developer.blender.org/docs/release_notes/2.91/eevee/", "texto": "EEVEE legacy " * 100}
    ) == (False, "notas_version_obsoleta_lt45")
    assert B.es_candidato_calidad_53(
        {"doc_id": "id_chrome", "fuente": "stackoverflow-web3d", "titulo": "WebGPU Chrome", "texto": "Dump chrome://gpu ANGLE flags " * 80}
    ) == (False, "ruido_navegador_o_framework_ajeno")
    assert B.es_candidato_calidad_53(
        {"doc_id": "id_react", "fuente": "stackoverflow-web3d", "titulo": "CSS display none", "texto": "Just a React layout bug in browser " * 50}
    ) == (False, "web3d_no_alineado_3d")
    assert B.es_candidato_calidad_53(
        {"doc_id": "id_arxiv", "fuente": "arxiv-cs-gr", "titulo": "HiGS", "texto": "Abstract truncado de 300 chars."}
    ) == (False, "arxiv_truncado_lt500")

    # Aceptados esperados + oleadas
    doc_p1_notas = {"doc_id": "rn53", "fuente": "blender-notas-version", "titulo": "Blender 5.3 Release Notes", "url": "https://developer.blender.org/docs/release_notes/5.3/", "texto": "Cambios API 5.3 " * 80}
    doc_p1_api = {"doc_id": "obj_id", "fuente": "blender-api-python", "titulo": "Object(ID) - Blender Python API", "texto": "bpy.data.objects.new " * 200}
    doc_p2_manual = {"doc_id": "man_gltf", "fuente": "blender-manual", "titulo": "glTF 2.0", "texto": "Exportación PBR glTF " * 80}
    doc_p3_web3d = {"doc_id": "gltf_w", "fuente": "stackoverflow-web3d", "titulo": "glTF buffer from Blender", "texto": "Loading gltf exported from Blender with PBR normal map " * 30}

    for d in (doc_p1_notas, doc_p1_api, doc_p2_manual, doc_p3_web3d):
        assert B.es_candidato_calidad_53(d)[0] is True

    assert B.prioridad_oleada_53(doc_p1_notas) == 0
    assert B.prioridad_oleada_53(doc_p1_api) == 0
    assert B.prioridad_oleada_53(doc_p2_manual) == 1
    assert B.prioridad_oleada_53(doc_p3_web3d) == 2


def test_filtro_vigencia_temporal_2022_y_exentos():
    """Verifica corte >= 2022 en foros/arXiv, bloqueo BGE/pre-5.x y exención de matemática 3D."""
    # Foro Blender de 2018 (BGE y Question ID < 250_000) -> rechazado
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "vmse::blender::106972",
            "fuente": "blender-stackexchange",
            "titulo": "What will happen with Blender 2.8 game engine?",
            "url": "https://blender.stackexchange.com/questions/106972/what-will-happen-with-blender-2-8-game-engine",
            "texto": "Blender has purged the entire game engine from 2.8 " * 20,
        }
    ) == (False, "foro_anterior_a_2022")

    # Foro Blender 2013 (ID 2558 < 250_000) -> rechazado por año
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "vmse::blender::2558",
            "fuente": "blender-stackexchange",
            "titulo": "Glass darkness in Cycles",
            "url": "https://blender.stackexchange.com/questions/2558/glass",
            "texto": "Cycles shader glass transparency " * 20,
        }
    ) == (False, "foro_anterior_a_2022")

    # Foro Blender 2024+ (ID >= 250_000) -> aceptado
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "vmse::blender::349905",
            "fuente": "blender-stackexchange",
            "titulo": "Geometry Nodes chain 5.3",
            "url": "https://blender.stackexchange.com/questions/349905/chain",
            "texto": "Geometry Nodes curve resample instance on points " * 20,
        }
    ) == (True, "ok")

    # Matemática 3D atemporal (computergraphics-stackexchange ID 5152) -> EXENTA y aceptada
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "vmse::computergraphics::5152",
            "fuente": "computergraphics-stackexchange",
            "titulo": "Progressive Path Tracing with Explicit Light Sampling",
            "url": "https://computergraphics.stackexchange.com/questions/5152/progressive-path-tracing",
            "texto": "Monte Carlo BRDF Multiple Importance Sampling " * 20,
        }
    ) == (True, "ok")

    # Manual antiguo pre-5.x -> rechazado
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "man_old",
            "fuente": "blender-manual",
            "titulo": "Cycles",
            "url": "https://docs.blender.org/manual/en/3.6/render/cycles/",
            "texto": "Cycles legacy settings " * 20,
        }
    ) == (False, "doc_oficial_pre_5x")

    # arXiv 2019 -> rechazado; arXiv 2026 -> aceptado
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "arx_old",
            "fuente": "arxiv-cs-gr",
            "titulo": "Old paper",
            "url": "https://arxiv.org/abs/1905.01234",
            "texto": "Rendering algorithm paper body " * 40,
        }
    ) == (False, "arxiv_anterior_a_2022")
    assert B.es_candidato_calidad_53(
        {
            "doc_id": "arx_new",
            "fuente": "arxiv-cs-gr",
            "titulo": "New paper 2026",
            "url": "https://arxiv.org/abs/2612.06237",
            "texto": "Path tracing algorithm paper body " * 40,
        }
    ) == (True, "ok")
