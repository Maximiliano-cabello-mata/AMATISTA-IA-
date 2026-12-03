"""Pruebas unitarias sin red para el investigador web diurno con Google Search Grounding."""

from pathlib import Path

from laboratorio_24h import investigador_google as inv


def test_extraer_citas_grounding_deduplica_urls():
    respuesta = {
        "candidates": [
            {
                "content": {"parts": [{"text": "Contenido tecnico verificado."}]},
                "groundingMetadata": {
                    "webSearchQueries": ["blender 5.3 volume"],
                    "groundingChunks": [
                        {"web": {"title": "Blender Docs", "uri": "https://docs.blender.org/manual/en/5.3/"}},
                        {"web": {"title": "Blender Docs dup", "uri": "https://docs.blender.org/manual/en/5.3/"}},
                        {"web": {"title": "Dev Docs", "uri": "https://developer.blender.org/docs/"}},
                    ],
                },
            }
        ]
    }
    citas = inv.extraer_citas_grounding(respuesta)
    assert len(citas) == 2
    assert citas[0]["url"] == "https://docs.blender.org/manual/en/5.3/"
    assert inv.extraer_texto_respuesta(respuesta) == "Contenido tecnico verificado."


def test_construir_documento_rechaza_sin_citas_o_muy_corto():
    tema = inv.TEMAS_INVESTIGACION_53[0]
    texto_largo = " ".join(["blender"] * 80)
    assert inv.construir_documento_mongo(tema, {"texto": texto_largo, "citas": []}) is None
    assert inv.construir_documento_mongo(
        tema,
        {"texto": "muy corto", "citas": [{"titulo": "Doc", "url": "https://docs.blender.org/"}]},
    ) is None


def test_construir_documento_valido_incluye_fuentes():
    tema = inv.TEMAS_INVESTIGACION_53[0]
    texto_largo = " ".join(["parametro"] * 80)
    doc = inv.construir_documento_mongo(
        tema,
        {
            "texto": texto_largo,
            "citas": [{"titulo": "Blender 5.3", "url": "https://docs.blender.org/manual/en/5.3/"}],
            "queries": ["blender 5.3 lighting"],
            "modelo": "gemini-2.5-flash",
        },
    )
    assert doc is not None
    assert doc["doc_id"] == f"google_search_53::{tema['slug']}"
    assert doc["fuente"] == "gemini-google-search"
    assert "Fuentes web verificadas" in doc["receta_53"]
    assert len(doc["fuentes_grounding"]) == 1


def test_ejecutar_ciclo_diurno_con_llamador_falso(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    monkeypatch.delenv("MONGO_URI_LECTURA", raising=False)
    monkeypatch.delenv("MONGO_URI", raising=False)

    def llamador_falso(tema, api_key, modelo="gemini-2.5-flash"):
        return {
            "texto": " ".join(["receta"] * 80),
            "citas": [{"titulo": "Oficial", "url": "https://docs.blender.org/manual/en/5.3/"}],
            "queries": [tema["slug"]],
            "modelo": modelo,
        }

    res = inv.ejecutar_ciclo_diurno(
        max_temas=2,
        pausa_s=0.0,
        carpeta_salida=tmp_path,
        llamador=llamador_falso,
    )
    assert res["pendientes_evaluados"] == 2
    assert res["guardados_mongo"] == 2
    assert res["rechazados_sin_citas"] == 0
    assert (tmp_path / "estado_investigador_diurno.json").is_file()
