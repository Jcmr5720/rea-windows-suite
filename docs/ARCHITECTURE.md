# Arquitectura

## Integración, no duplicación

ChatGPT conserva su túnel autorizado y daemon persistente. Claude y Codex pueden usar sesiones stdio locales independientes, cada una etiquetada por el proxy. Todos usan el Resource Gate implementado por REA. La suite no implementa un segundo gate ni anula sus garantías de limpieza.

```text
ChatGPT -> túnel autorizado existente -> daemon REA -> motor REA
                                  |
                                  +-- estado local autenticado + rea_analysis_list

Claude -> proxy stdio identificado -> mux REA -> motor REA
               |
               +-- metadatos locales de solicitudes/respuestas

Codex  -> proxy stdio identificado -> mux REA -> motor REA
               |
               +-- catálogo paginado: total y digest, sin esquemas

Windows WMI + netstat + diarios + estado daemon + eventos de proxy
                         -> Python -> dashboard loopback
```

La consulta de estado del daemon se limita a loopback y a un listener identificado por PID y ruta de script. El propietario global del gate se lee de la respuesta; la ausencia de respuesta no demuestra que el gate esté libre.

## Identidad
El daemon ChatGPT y el proxy Claude utilizan claves de investigación independientes. El gestor REA usa SHA-256 truncado a 16 caracteres de la clave para identificar diarios; los diarios no reconocidos no se asignan por similitud. La filiación de procesos usa marcadores específicos y árbol de procesos; es heurística y puede requerir configurar `pinned_client_pids`. Los túneles no asociados se presentan como candidatos.

La actividad MCP proviene exclusivamente de proxies que observan ese transporte. `tools/list` se acumula a través de `nextCursor`, sin un catálogo esperado de tamaño fijo; los eventos guardan cantidad, páginas, versión de protocolo y SHA-256, no nombres ni esquemas. La finalización de la respuesta MCP no equivale a la finalización de una investigación asíncrona; la operación se sigue mediante su diario o ID.

## Límites
No se captura ancho de banda real ni se certifica el runtime privado. El doctor es de solo lectura. El configurador pasa JAVA_HOME/GHIDRA_INSTALL_DIR solo a proveedores MCP nuevos y el instalador opcional descarga JDK/Ghidra; no modifica variables globales, no reinicia el daemon y no toca túneles. Los errores de worker se observan, pero su lifecycle y limpieza siguen bajo autoridad del runtime privado.

El actualizador valida el ZIP portable en staging y deja la carpeta previa para rollback. La configuración vive fuera del paquete. El respaldo de analysis_store es una acción explícita, local y verificable; el monitor no copia ni modifica esos datos.

El portable de CI incorpora colectores nativos con manifiesto de integridad SHA-256. Desde fuentes, el primer lanzamiento compila colectores de forma local cuando existen compiladores; si fallan, utiliza PowerShell/WMI y netstat. Se leen solo archivos de diarios recientes con límites de tamaño y caché. No hay dependencias externas del panel.

## Catálogo persistente de fuentes REA V4

El adaptador de desarrollo de REA V4 puede resolver fuentes locales con el prefijo `@<project-id>` sin añadir herramientas ni alterar el esquema MCP. Los IDs `mu-season6-reference` (solo lectura), `kantalibre` y `brawllibre` (borradores controlados) son perfiles de código; sus rutas absolutas se configuran únicamente en `%LOCALAPPDATA%\REA-Windows-Tunnel\source-catalog.json`, nunca en Git. Los borradores y el índice viven también fuera de los repositorios fuente.

`scripts/source_catalog.cjs` mantiene inventario incremental, hashes SHA-256 y candidatos léxicos de símbolos; no copia archivos fuente. Reutiliza hashes/símbolos cuando identidad, tamaño, fecha y archivo coinciden, y fuerza verificación completa periódica. Omite dependencias, artefactos compilados, cachés, secretos y rutas de enlace simbólico. Los recursos binarios se indexan por hash y no se leen como texto. La búsqueda es léxica, no demuestra semántica ni compatibilidad nativa.

En el MCP existente, `list` con `path: "@mu-season6-reference"`, `"@kantalibre"` o `"@brawllibre"` resuelve el proyecto; se puede añadir un prefijo relativo. `search` busca símbolos y retorna ruta, línea y hash del archivo. La referencia es de solo lectura. KantaLibre mantiene las tareas fijas existentes. BrawlLibre valida su remoto, permite drafts externos y reconoce `main` e `integration/vercel` para operaciones Git aisladas. Sincroniza únicamente entradas mediante fast-forward si el árbol está limpio y rechaza divergencias. Build/test usa los allowlists versionados del frontend, explorador y lanzador local-CI; no permite tareas arbitrarias. No se instala OpenCV: REA reutiliza sus herramientas existentes cuando haya evidencia compatible.

Configuración de ejemplo (las rutas reales permanecen en la máquina del usuario): [source-catalog.example.json](../config/source-catalog.example.json). Contrato y exclusiones: [source-catalog.md](source-catalog.md).
