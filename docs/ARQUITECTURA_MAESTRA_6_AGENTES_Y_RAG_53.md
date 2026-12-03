# Arquitectura Maestra Amatista IA + G7B: Qué tenemos, qué planteamos, cómo y por qué

**Versión del documento:** 2.0 (Especificación técnica detallada)  
**Última actualización:** 2026-11-28  
**Repositorios cubiertos:** `AMATISTA-IA-`, `amatista-g7b-etl`, `amatista-nucleo-blender`, `amatista-api-`, `amatista-motor-`

---

## 1. Propósito y Tesis de Ingeniería (Qué planteamos y por qué)

Amatista busca que un estudiante o creador pueda aprender y construir escenas, materiales y animaciones profesionales en **Blender 5.3** asistido por un modelo de lenguaje pequeño y gratuito ejecutado en hardware modesto (`qwen3:8b` local o modelos ligeros en nube), sin depender de APIs costosas ni de generadores de video por difusión.

### 1.1 Los 4 problemas reales que impiden a un LLM `8B` trabajar bien en Blender 5.3

| Problema | Síntoma concreto en modelos `8B` | Cómo lo resuelve nuestra arquitectura |
| :--- | :--- | :--- |
| **1. API obsoleta (`2.79 / 3.x / 4.x`)** | El modelo genera `mesh.use_auto_smooth = True`, `ShaderNodeTexMusgrave`, `action.fcurves` o `eevee.use_bloom = True`, rompiendo la ejecución en Blender 5.3. | **Piedra Rosetta 5.3** (`24,700` símbolos vigentes + `3,298` eliminados + 14 reglas de traducción) + cosecha directa del **Manual 5.3** y la **API Python 5.3** vía `objects.inv`. |
| **2. Teoría desconectada de escenas reales** | El manual explica qué hace cada nodo aislado, pero no cómo se conectan 40 nodos en una escena funcional de producción. | **Decompilador `.blend` Headless 5.3** (`78` escenas `CC0` → `4,735` enlaces `socket → socket`) + **Extractor AST** (`241` algoritmos `GPLv3/MIT`). |
| **3. Ruido de foros y límite de cuota gratuita** | Los foros traen respuestas largas en inglés, código roto o versiones viejas; además, las APIs gratuitas limitan las **peticiones por día (`RPD`)**. | **Destilación Maestro → Estudiante** en Google AI Studio: rotación de **4 pools independientes** + empaquetado de **`8` documentos por llamada** generando síntesis `receta_53` en español y `pista_para_8b`. |
| **4. Ceguera espacial y pérdida de continuidad** | Un RAG textual no impide que el `8B` atraviese muros o haga desaparecer personajes entre tomas. | **Fase siguiente planificada:** Radiografía espacial viva (`bound_box` mundial + `BVHTree.overlap` + `ray_cast`) y Biblia de Continuidad (`estado_mundo.json` + tiras **NLA / Action Slots 5.3** + validador AST pre-ejecución). |

### 1.2 Por qué NO inferimos video ni raspamos contenido propietario
1. **Costo vs. densidad de información:** inferir miles de horas de video en YouTube excede el cómputo disponible y produce ruido visual; en cambio, **el código AST, los grafos `.blend` reales, los inventarios Sphinx `objects.inv` y los pares Q&A aceptados** contienen la verdad ejecutable exacta a una fracción del costo.
2. **Blindaje legal estricto (Regla 4 del Canon):** ninguna fuente entra a texto completo sin licencia abierta verificada (`CC-BY-SA-4.0`, `CC0-1.0`, `GPL-3.0-or-later`, `MIT`, `Apache-2.0`). Sitios con derechos reservados o foros Discourse (`blenderartists`, `devtalk`, `threejs`) entran únicamente en modo `solo_metadatos` o `senales`, respetando `robots.txt`.
3. **Ventaja creativa y de monetización:** las escenas construidas vía `bpy` y renderizadas localmente en **Cycles / EEVEE** producen video 3D nativo con consistencia geométrica absoluta entre episodios y sin marcas ni artefactos de difusión.

---

## 2. Diagrama de Flujo Distribuido (6 Agentes · 4 Infraestructuras)

```mermaid
flowchart LR
    subgraph NUBE1["1. VM Oracle ARM64 (158.101.118.222)"]
        A1["Agente 1: recolector_vm_24h.py\n(/dev/shm · nice 15 · 0 llaves DB)"]
        API["amatista-api (uvicorn)\nProducción intacta (0.1% CPU)"]
    end

    subgraph NUBE2["2. GitHub Actions + Zyte Cloud + Azure"]
        A2["Agente 2: Geodar Radar (27 sensores)\n+ Zyte blender_docs / paginas"]
        AZ["Azure Blob Storage\n(bronce -> plata -> oro)"]
        A2 --> AZ
    end

    subgraph LOCAL["3. PC Local + Disco D:\Amatista_Nucleo_RAG"]
        A3["Agente 3: relevo_github_24h.py\nSHA-256 + agente_curador + Rosetta 5.3"]
        A5["Agente 5: decompilador_blend_53.py\n+ extractor_repos_bpy.py (tandas)"]
        DB["SQLite WAL + FTS5\nnucleo_conocimiento.sqlite\n+ Parquet Lake + LanceDB + DuckDB"]
        A3 -->|"documentacion_53"| DB
        A5 --> DB
    end

    subgraph NUBE3["4. Google AI Studio (4 Pools Independientes)"]
        A4["Agente 4: banco_limites.py\n4 modelos round-robin x 8 docs/llamada"]
        DB -->|"docs sin receta_53"| A4
        A4 -->|"receta_53 (peso 1.35) + pista_para_8b"| DB
    end

    subgraph NUBE4["5. MongoDB Atlas Cluster1 (8.0.39) + GitHub"]
        GH["GitHub telemetria-vm-24h\n(351,141 benchmarks aislados)"]
        ATLAS["conocimiento_3d.conocimiento_auditado\nvec_auditado (voyage-4-lite)\n+ busqueda_auditado ($rankFusion)"]
    end

    A1 -->|"SSH/SCP + rm -f remoto"| A3
    A3 -->|"solo telemetria (si se activa)"| GH
    DB -.->|"promocion auditada"| ATLAS
```

---

## 3. Inventario Real de Qué Tenemos Hoy (Corte 2026-11-28)

### 3.1 Núcleo RAG en `D:\Amatista_Nucleo_RAG`
- **Base maestra (`indices/nucleo_conocimiento.sqlite`, modo `WAL` + `FTS5 unicode61`):**
  - **`5,323+` documentos curados** y **`22,036+` fragmentos indexados** (creciendo continuamente por la VM).
  - **`524+` fragmentos de `Receta Destilada Blender 5.3`** inyectados en vivo por Google AI Studio (`peso_confianza = 1.35`, `prioridad_vector = 0`).
  - **Distribución verificada por fuente principal:**
    - `blender-stackexchange-clasicos`: `1,690` | `blender-stackexchange` recientes: `108`
    - `blender-manual` (oficial 5.3): `1,303` *(y avanzando hacia `2,077` del inventario Sphinx)*
    - `stackoverflow-web3d` (`three.js`, `gltf`, `webgl`, `webgpu`): `604`
    - `computergraphics-stackexchange-clasicos`: `412` | recientes: `104`
    - `stackoverflow-blender`: `242` | `gamedev-stackexchange`: `204`
    - `blender-extensions-ast-gpl` + `github-blender-ast-open`: `244` algoritmos `bpy/bmesh`
    - `blender-api-python` (`5.3` oficial): `210` *(avanzando hacia `2,216` módulos)*
    - `blender53-decompilador-headless`: `78` escenas `.blend` `CC0` (`613` mallas `bmesh`, `263` Shader trees, `78` Geometry Node trees, `4,735` enlaces `socket → socket`)
    - `blender-notas-version` (`4.0` → `5.3`): `78` notas con contenido real (`140/140` secciones barridas)
    - `polyhaven-radiografia`: `19` | `canon-*`: `20`
- **Piedra Rosetta 5.3 (`indices/piedra_rosetta_53.json`):** `24,700` símbolos activos de Blender 5.3, `3,298` eliminados y 14 reglas de traducción automática.
- **Lago Parquet y Grafo (`parquet_lake/`, `lancedb_store/`, `duckdb_store/`):** `4,316+` notas Obsidian, `11,914+` aristas de grafo, `10,199+` vectores ONNX (`Recall@5 = 100 %`, `Hits@1 = 86.7 %`, calificación del auditor `98.2 / 100`).

### 3.2 Clúster Cloud (`MongoDB Atlas Cluster1`, `MongoDB 8.0.39`, `FLEX`, AWS `US_EAST_1`)
- **`conocimiento_3d.conocimiento_auditado` (`1,182` documentos aprobados):**
  - Índice vectorial automático **`vec_auditado`**: `autoEmbed` sobre `texto` con **`voyage-4-lite`** + pre-filtro en `fuente` (`READY`).
  - Índice léxico **`busqueda_auditado`**: `lucene.standard`, `autocomplete` en `titulo`, facetas `stringFacet` en `fuente`/`dominio`/`metadatos.programa`, filtro booleano `auditoria.vigente` y diccionario de sinónimos **`equivalencias_3d`** (`sinonimos_3d`, p. ej. `TurboSmooth → subsurf`) (`READY`).
  - **Búsqueda Híbrida `$rankFusion`** verificada en vivo en español/inglés con `0 %` de carga en tu PC o VM.

### 3.3 Telemetría de Hardware para Geoda (Aislada)
- **`351,141` benchmarks de Blender Open Data (`CC0-1.0`)** cubriendo desde `2022-03-01` hasta `2026-11-27`, almacenados en `23` lotes comprimidos (`104.5 MB` `.gz` / `216.5 MB` con matrices de percentiles `p25/mediana/p75/p90`) en la rama huérfana `amatista-g7b-etl#telemetria-vm-24h`.

### 3.4 Producción de Amatista (`158.101.118.222` · `api.amatista-3dt.tech`)
- `amatista-api` en `a19b46e` + `amatista-motor` en `45ee7ec` (`536 passed, 1 skipped`, Oracle 23ai `31` tablas verificadas, `42.06 MB / 20 GB`, `/api/salud` → `{"estado":"ok","motor":"oracle"}`, respaldo previo `amatista-20261128-170350`).

---

## 4. Especificación Técnica Detallada de los 6 Agentes

### 4.1 Agente 1 — Cosechador Documental ARM64 (`laboratorio_24h/vm_telemetria/recolector_vm_24h.py`)
- **Ubicación en producción:** `/home/opc/g7b-telemetria-vm/recolector_vm_24h.py`
- **Modo activo:** `solo_documentacion_53` (telemetría apagada por defecto; reactivable solo con `--incluir-telemetria`).
- **Cómo funciona internamente:**
  1. **Deduplicación previa:** al arrancar lee `/home/opc/g7b-telemetria-vm/estado/urls_existentes_d.txt.gz` (`5,026+` claves normalizadas desde `D:\`, colapsando versiones `/manual/en/4.5/` y `/manual/en/latest/` a `/manual/en/_ver_/`) más `urls_emitidas_vm.txt` para no descargar ni emitir duplicados.
  2. **Inventarios Sphinx v2 en RAM (`/dev/shm/g7b-sphinx-inv/`):** descomprime con `zlib` los archivos `objects.inv` de `docs.blender.org/manual/en/latest/objects.inv` (`5.3`) y `docs.blender.org/api/current/objects.inv` (`5.3`), filtrando entradas `std:doc` (excluyendo índices vacíos) y ordenando por prefijos prioritarios (`modeling/geometry_nodes/`, `render/shader_nodes/`, `render/cycles/`, `render/eevee/`, `compositing/`, `bmesh.`, `mathutils`, `gpu.`, `bpy.ops.*`, `bpy.types.GeometryNode*`).
  3. **Extracción `O(N)` sin backtracking:** localiza `<article id="furo-main-content">` mediante búsqueda lineal `str.find` (descartando los ~`350 KB` de barra lateral Sphinx) y convierte a Markdown limpio con `_HTMLATexto` usando una pila `_pila_ignorar` que descarta `script`, `style`, `nav`, `svg`, `button` y enlaces `headerlink` (`¶`) sin truncar el cuerpo del artículo.
  4. **Composición de cada lote (`cada 120 s`, `~11.5 s` de proceso):**
     - Hasta `8` páginas nuevas del Manual Oficial `5.3` (`CC-BY-SA-4.0`)
     - Hasta `6` módulos nuevos de la API Python `5.3` (`GPL-3.0-or-later`)
     - Hasta `2` secciones nuevas de Release Notes `4.0–5.3` (`CC-BY-SA-4.0`)
     - Hasta `20` pares `Pregunta + Respuesta Aceptada` rotando 6 colas de Stack Exchange (`blender`, `stackoverflow[blender]`, `stackoverflow[three.js]`, `stackoverflow[gltf]`, `computergraphics`, `gamedev`)
  5. **Entrega atómica y cero retención:** escribe `.part` → `os.replace` a `/tmp/g7b-bandeja-salida/lote_vm_NNNN_documentacion_53.jsonl.gz` + `.informe.json` con `sha256_gz`, `por_fuente` y `progreso_sphinx`. Si la bandeja llega a `--max-bandeja 8`, pausa automáticamente (contrapresión).

### 4.2 Agente 2 — Radar Geodar + Arañas Zyte (`amatista-g7b-etl`)
- **Ejecución:** GitHub Actions (`vigilar.yml`) + Zyte Scrapy Cloud (`project 883618`).
- **Responsabilidad:** vigilar `27` sensores (`sphinx`, `stackexchange`, `atom`, `rss`, `discourse`, `json_api`, `github_releases`), lanzar `blender_docs` (`5.3`, `5.2`, `4.5`, `3.6`) y `paginas` (blindada para `<article>` de MkDocs), y depositar crudos verificados en Azure `bronce`.

### 4.3 Agente 3 — Aduanero Local + Piedra Rosetta 5.3 (`laboratorio_24h/vm_telemetria/relevo_github_24h.py`)
- **Ejecución:** demonio local en PC (`--horas 24 --intervalo-s 60`, `0 %` GPU).
- **Seguridad y verificación:** usa `~/.ssh/oracle_vm_amatista.key` + `known_hosts` fijado (`StrictHostKeyChecking=accept-new`), descarga por `scp` y valida `SHA-256` local contra `informe.json` antes de procesar o borrar el archivo remoto (`rm -f`).
- **Bifurcación estricta por `meta["tipo"]`:**
  - `documentacion_53` / `comunidad_conocimiento_53` → `_ingestar_lote_comunidad_en_rag_d()`: evalúa con `evaluar_documento_heuristica_canon()`, traduce sintaxis legada con `enriquecer_texto_con_rosetta()`, clasifica dominio, trocea con `fragmentar_documento()`, guarda respaldo `.jsonl.gz` en `D:\Amatista_Nucleo_RAG\bandeja_comunidad_vm\` e inserta en `nucleo_conocimiento.sqlite` (`FTS5` actualizado vía triggers).
  - `blender-open-data` / `web3d_y_fallas_hw` → `puente-telemetria-vm` → `git push origin telemetria-vm-24h` (`[skip ci]`). Jamás entra al RAG documental.

#### Tabla de reglas principales de la Piedra Rosetta 5.3
| Sintaxis legada (`2.8 / 3.x / 4.x`) | Equivalente obligatorio en Blender 5.3 |
| :--- | :--- |
| `mesh.use_auto_smooth` / `calc_normals_split` | Modificador **Smooth by Angle** o `GeometryNodeSetShadeSmooth` |
| Principled BSDF: `Transmission`, `Specular`, `Clearcoat`, `Emission` | `Transmission Weight`, `Specular IOR Level`, `Coat Weight`, `Emission Color` + `Emission Strength` |
| `ShaderNodeTexMusgrave` | `ShaderNodeTexNoise` (`noise_type='FBM'`, `'RIDGED_MULTIFRACTAL'`, etc.) |
| EEVEE `use_bloom` | `CompositorNodeGlare` en Viewport Compositor |
| EEVEE `use_ssr` / `use_gtao` | `scene.eevee.use_raytracing = True` |
| `material.blend_method` | `material.surface_render_method` (`'DITHERED'` \| `'BLENDED'`) |
| Geometry Nodes `Transfer Attribute` | `Sample Nearest Surface` / `Sample Index` |
| `Align Euler to Vector` | `FunctionNodeAlignRotationToVector` |
| `action.fcurves` / `actions[i].fcurves` | `action.layers` (Slotted/Layered Actions → `channelbag(slot).fcurves`) |
| Módulo `bgl` | Módulo `gpu` (`gpu.shader`, `gpu.types`, `gpu_extras.batch`) |
| Dict override en `bpy.ops.*(override_dict)` | `with bpy.context.temp_override(...):` |

### 4.4 Agente 4 — Destilador Maestro Multi-Pool × 8 Docs (`laboratorio_24h/banco_limites.py`)
- **Por qué se rediseñó:** en Google AI Studio Free Tier el techo real es **RPD (peticiones/día)**, no **TPM (`250,000` tokens/min)**. Enviar `1` doc por llamada gastaba `~1,800` tokens (`0.17 %` de la ventana de `1M`) y repetía el prompt del Canon en cada documento.
- **Rotación de 4 cubetas independientes (`POOLS_ROTACION_ACTIVOS`):**
  1. `gemini-3.5-flash-lite` (`1M` ctx, `~0.6 s` solo / `~5.5 s` paquete ×8)
  2. `gemini-3.1-flash-lite-preview` (`1M` ctx, `~0.8 s`)
  3. `gemini-3-flash-preview` (`1M` ctx, `~1.1 s`)
  4. `gemma-4-31b-it` (`256k` ctx, adaptación automática: inyecta el sistema dentro de `contents[0]` y omite `responseMimeType` para evitar HTTP `400`, usando parseo tolerante de vallas Markdown)
- **Resiliencia ante `429` y `503`:** cada modelo tiene su propio temporizador en `enfriamientos[modelo]` (`90 s` en `429`, `45 s` en `503`/timeout). Si un pool se satura, los otros 3 continúan sin detener la cola.
- **Contrato JSON del paquete `×8`:**
  ```json
  {
    "resultados": [
      {
        "doc_id": "vmman53::modeling::geometry_nodes::mesh::operations::extrude_mesh",
        "decision": "aceptar",
        "cita": "g7b/seleccion-documental · Objetivo de utilidad del 80 %",
        "problema_detectado": "ninguno",
        "motivo": "Explica sockets y modo de extrusión en Geometry Nodes 5.3.",
        "pista_para_8b": "Verificar siempre el dominio (Faces/Edges/Vertices) antes de escalar Offset.",
        "compatibilidad_53": "vigente_5_3",
        "receta_53": "Problema -> Combinación de nodos/API en Blender 5.3 -> Parámetros clave"
      }
    ]
  }
  ```
- **Inyección directa en `D:\` (`inyectar_recetas_en_sqlite_d`):** cada resultado con `decision == "aceptar"` y `receta_53 >= 20 palabras` se inserta en `fragmentos` con `clave_unica = f"{doc_id}::receta_gemini_53"`, `seccion = 'Receta Destilada Blender 5.3'`, `nivel_confianza = 'destilado_maestro_53'`, `peso_confianza = 1.35`, `prioridad_vector = 0`, quedando buscable en `FTS5` al instante.
- **Desempeño real medido:** `600` documentos procesados en `35` minutos (`~1,030 docs/hora`, `0.57–0.68 s/doc`, **`1` solo `429`** en `75` paquetes, `0` errores).

### 4.5 Agente 5 — Ingeniero Inverso 3D (`decompilador_blend_53.py` + `extractor_repos_bpy.py`)
- Corre en PC local por tandas (o vía `Ejecutar_Expansion_Comunidad_53.bat`) para no competir por RAM/GPU con el trabajo interactivo.
- **`decompilador_blend_53.py`:** ejecuta Blender 5.3 Headless dentro de `entorno_aislado()` (`BLENDER_USER_CONFIG` temporal, sin addons de usuario) para radiografiar archivos `.blend` `CC0` y guardar en `decompilaciones_blend.parquet` topología de nodos (`nodo_origen.socket → nodo_destino.socket`), modificadores y métricas `bmesh`.
- **`extractor_repos_bpy.py`:** analiza el árbol AST de extensiones `GPLv3` (`extensions.blender.org`) y repos `MIT/GPL` validando cada llamada contra `piedra_rosetta_53.json`.

### 4.6 Agente 6 — Indexador Híbrido Cloud (`MongoDB Atlas Cluster1`)
- **Colección:** `conocimiento_3d.conocimiento_auditado` (`MongoDB 8.0.39`).
- **Pipeline `$rankFusion` validado en producción:**
  ```python
  pipeline = [
      {
          "$rankFusion": {
              "input": {
                  "pipelines": {
                      "semantica": [
                          {
                              "$vectorSearch": {
                                  "index": "vec_auditado",
                                  "path": "texto",
                                  "query": {"text": consulta_usuario},
                                  "numCandidates": 60,
                                  "limit": 10,
                              }
                          }
                      ],
                      "lexica": [
                          {
                              "$search": {
                                  "index": "busqueda_auditado",
                                  "compound": {
                                      "filter": [{"equals": {"path": "auditoria.vigente", "value": True}}],
                                      "should": [
                                          {"text": {"query": consulta_usuario, "path": ["titulo", "texto"]}},
                                          {"text": {"query": consulta_usuario, "path": "texto", "synonyms": "equivalencias_3d"}},
                                      ],
                                      "minimumShouldMatch": 1,
                                  },
                              }
                          },
                          {"$limit": 10},
                      ],
                  }
              }
          }
      },
      {"$addFields": {"puntaje_rrf": {"$meta": "score"}}},
      {"$limit": 5},
      {"$unset": "embedding"},
  ]
  ```
- **Reglas obligatorias en `Cluster1` (`8.0.39`):** usar `$rankFusion` (no `$scoreFusion`/`$rerank` que requieren `8.2+`/`8.3+`), usar `query: {"text": ...}` (nunca `queryVector`) porque `vec_auditado` es `autoEmbed`, no colocar `$project`/`$unset` dentro de sub-pipelines y cerrar siempre con `$unset`.

---

## 5. Runbook de Operación, Monitoreo y Recuperación ante Fallos

### 5.1 Comandos rápidos de operación (PowerShell local)
```powershell
$py = "C:\Users\KANEDA\.gemini\antigravity\scratch\amatista-nucleo-blender\.venv\Scripts\python.exe"
cd C:\Users\KANEDA\.gemini\antigravity\scratch\lab-limites-gemini

# 1. Pruebas unitarias sin red ni consumo de cuota
& $py -m pytest -q test_banco_limites.py

# 2. Probar un solo paquete x8 en vivo hacia D:\
& $py banco_limites.py --modo ciclo-24h --docs-por-llamada 8 --una-vez-paquete

# 3. Arrancar destilador 24h (4 pools x 8 docs, pausa 8.5 s)
& $py banco_limites.py --modo ciclo-24h --horas 24 --docs-por-llamada 8 --pausa-ms 8500

# 4. Arrancar relevo continuo desde VM Oracle hacia D:\
& $py vm_telemetria\relevo_github_24h.py --horas 24 --intervalo-s 60

# 5. Ver estado vivo de ambos demonios
Get-Content resultados\ciclo_24h\estado_ciclo_24h.json
Get-Content resultados\ciclo_24h\estado_relevo_vm_github.json
```

### 5.2 Comandos en la VM de Oracle (`158.101.118.222`)
```bash
# Salud integral de Amatista producción (API + Motor + Oracle + Caddy + disco)
~/amatista-api-/despliegue/amatista estado

# Respaldo verificado y actualización segura (con pytest + diagnostico_oracle + rollback automático)
~/amatista-api-/despliegue/amatista respaldo
~/amatista-api-/despliegue/amatista actualizar main

# Ver salud y avance del cosechador 100 % documental
ps -eo pid,ppid,ni,pcpu,pmem,etime,args | grep -E "recolector_vm_24h|uvicorn" | grep -v grep
tail -n 15 ~/g7b-telemetria-vm/estado/recolector_24h.log
cat ~/g7b-telemetria-vm/estado/cursor_vm.json
```

### 5.3 Resolución de incidentes conocidos
| Síntoma | Causa probable | Solución inmediata |
| :--- | :--- | :--- |
| `429` o `503` en un modelo de Google | Pico de demanda o techo diario en una cubeta | Automático: el pool entra en enfriamiento (`45–90 s`) y rotan los otros 3 pools. |
| `SHA-256 no coincide` en `relevo_github_24h.py` | Corte de red durante `scp` | Automático: borra el archivo local incompleto, conserva el remoto y reintenta al siguiente ciclo (`60 s`). |
| `database is locked` en SQLite `D:\` | Escritura simultánea larga | `WAL` + `timeout=45–60 s` y transacciones cortas por lote (`contextlib.closing`) lo previenen. |
| `pytest` falla en `amatista actualizar` | Cambio incompatible en rama | `actualizar.sh` revierte automáticamente `amatista-api-` y `amatista-motor-` sin reiniciar `uvicorn`. |

---

## 6. Hoja de Ruta Técnica (Siguiente Fase: De RAG Textual a Agente 3D Espacial)

1. **Módulo `radiografia_colisiones_bvhtree.py` (Cero colisiones):**
   - Contrato de entrada para el `8B`: lista de objetos con `bound_box` mundial (`min_xyz`, `max_xyz`, `center`, `dims_m`, `collection`).
   - Verificación post-script: `mathutils.bvhtree.BVHTree.FromObject(obj, depsgraph)` + `bvh_a.overlap(bvh_b)` y `scene.ray_cast()` para devolver vectores de corrección si dos sólidos se penetran.
2. **Módulo `biblia_continuidad_nla_53.py` (Coherencia entre tomas):**
   - `estado_mundo.json`: inventario cerrado de `bpy.data.objects`, visibilidad (`hide_viewport`, `hide_render`) y keyframes de anclaje del último frame de la toma $N$ inyectados como frame inicial de la toma $N+1$.
   - Encapsulado obligatorio en **NLA Strips** + **Action Slots 5.3** (`action.layers`).
   - Validador AST pre-ejecución que bloquea creaciones no pedidas (`primitive_*`), referencias a nombres inexistentes o teletransportes fuera de escena (`|coord| > limite`).
3. **Recetas AAA abiertas en el RAG:** separación estricta de mallas visuales vs. colisionadores simplificados (`_bounds`) y generación automática de `4` niveles **LOD** exportables a `glTF` / Web3D (`Geoda`).
