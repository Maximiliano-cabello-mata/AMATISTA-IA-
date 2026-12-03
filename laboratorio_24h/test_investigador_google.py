"""Pruebas unitarias sin red para el investigador web diurno (fetch oficial + Gemini)."""

from pathlib import Path

from laboratorio_24h import investigador_google as inv


def test_extractor_html_ignora_scripts_y_nav():
    html = (
        "<html><head><title>Blender 5.3 Docs</title><style>.a{}</style></head>"
        "<body><nav>menu</nav><main><h1>Volumetrics</h1><p>Principled Volume en 5.3.</p></main>"
        "<script>var x=1;</script></body></html>"
    )
    p = inv._ExtractorTextoHTML()
    p.feed(html)
    txt = p.texto()
    assert "Volumetrics" in txt and "Principled Volume" in txt
    assert "menu" not in txt and "var x=1" not in txt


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
            "modelo": "gemini-3.5-flash-lite",
        },
    )
    assert doc is not None
    assert doc["doc_id"] == f"google_search_53::{tema['slug']}"
    assert doc["fuente"] == "gemini-docs-oficiales-53"
    assert "Fuentes oficiales verificadas" in doc["receta_53"]


def test_ejecutar_ciclo_diurno_con_dobles(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key")
    monkeypatch.delenv("MONGO_URI_LECTURA", raising=False)
    monkeypatch.delenv("MONGO_URI", raising=False)

    def descargador_falso(urls):
        return [{"url": urls[0], "titulo": "Oficial 5.3", "texto": "contenido oficial " * 40}]

    def llamador_falso(tema, fuentes, api_key, modelo="gemini-3.5-flash-lite"):
        return {
            "texto": " ".join(["receta"] * 80),
            "citas": [{"titulo": f["titulo"], "url": f["url"]} for f in fuentes],
            "modelo": modelo,
        }

    res = inv.ejecutar_ciclo_diurno(
        max_temas=2,
        pausa_s=0.0,
        carpeta_salida=tmp_path,
        descargador=descargador_falso,
        llamador=llamador_falso,
    )
    assert res["pendientes_evaluados"] == 2
    assert res["guardados_mongo"] == 2
    assert res["rechazados_sin_citas"] == 0
    assert (tmp_path / "estado_investigador_diurno.json").is_file()
