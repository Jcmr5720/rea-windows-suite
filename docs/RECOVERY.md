# Instalación y recuperación segura

Esta guía distingue fallos del monitor de fallos del motor REA. El repositorio público no distribuye ni reemplaza el daemon, el mux, el supervisor de workers o los túneles autorizados. `DOCTOR.cmd` es de solo lectura; no inicia, detiene ni repara esos procesos.

## Instalación y actualización

1. Ejecuta `DEMO.cmd` para comprobar el portable sin un runtime conectado.
2. Ejecuta `setup/install_toolchain.ps1` solo si eliges instalar JDK/Ghidra. El instalador usa Temurin y el ZIP oficial de Ghidra 12.2 con SHA-256 esperado; el destino existente se rechaza.
3. Configura el runtime autorizado con `CONFIGURAR.cmd`. Las rutas JDK/Ghidra se escriben como entorno local de los proveedores MCP generados, nunca con `setx` ni en variables globales del sistema.
4. Ejecuta `DOCTOR.cmd`. Si hay JVMs REA activas, compara el ejecutable con el JDK configurado. Un daemon ya arrancado mantiene el entorno heredado al inicio; reinícialo únicamente desde el gestor que ya utiliza esa instalación cuando corresponda. El túnel separado no se reinicia.
5. Usa `setup/update.py` para validar y aplicar un ZIP portable. La carpeta anterior se mantiene para rollback. La configuración AppData y los almacenes externos quedan intactos; la configuración y los almacenes dentro de la instalación se copian a staging si no contienen enlaces simbólicos.

## Catálogo MCP y análisis de carpetas

El catálogo pertenece al proveedor MCP. El proxy registra la respuesta de `tools/list` a medida que el cliente solicita sus páginas, sigue `nextCursor` y muestra cuántas herramientas fueron observadas, junto con un digest. No supone un número concreto de herramientas y no registra nombres, descripciones, esquemas ni respuestas del catálogo. Si el cliente todavía no envió `tools/list`, el panel indica “Catálogo MCP aún no observado”.

Una vista de carpeta o un listado acotado no equivale a leer o analizar todos sus archivos. Para una carpeta de código, solicita primero inventario recursivo por extensión y después análisis de la aplicación/módulos y lectura de archivos seleccionados. En el runtime REA 7, `analyze_javascript_application` genera el grafo estático de una carpeta local JavaScript; una inspección de candidatos de aplicación de escritorio es una clasificación inicial, no lectura completa de TSX.

## Workers, timeout y limpieza

El dashboard normaliza y muestra `worker_job_assignment_timeout`, `worker_job_assignment_failed`, `worker_job_cleanup_unconfirmed` y fases `cleanup_unconfirmed`. Un resultado de timeout o cleanup pendiente no demuestra por sí mismo que el worker siga activo, que el túnel haya caído o que el Resource Gate esté libre. Contrasta el estado de la operación y el gate con el daemon REA y consulta `DOCTOR.cmd` para la conexión local autenticada. Este monitor no cancela trabajos ni mata procesos: el daemon privado conserva la autoridad de limpieza de procesos que posee.

Si ChatGPT o Claude reportan “túnel no disponible”, verifica por separado el proxy MCP, el daemon local autenticado y el túnel autorizado. El estado del daemon no prueba disponibilidad remota. Conserva la entrada y las credenciales existentes; no registres tokens en argumentos, logs o incidencias.

## JDK y Ghidra

Ghidra 12.2 requiere JDK 25 de 64 bits. Usa `CONFIGURAR.cmd --java-home <ruta> --ghidra-home <ruta>` para validar la selección y escribirla en los entornos MCP generados. Esto solo afecta procesos nuevos. El doctor muestra la versión detectada, no pretende inspeccionar variables privadas de procesos ya activos.

Ghidra 12.2 puede abrir y analizar targets con JDK 25. Su ASM 9.7.1 puede afectar plugins de terceros que necesitan parsear bytecode de Java 25; consulta la [issue oficial #9997](https://github.com/NationalSecurityAgency/ghidra/issues/9997) y prueba cada extensión. No reemplaces jars de Ghidra automáticamente.

## Persistencia y rollback

Haz respaldo cuando la operación REA esté inactiva para evitar capturar archivos que cambian. `setup/store_backup.py` copia a una carpeta nueva, genera SHA-256 por archivo y permite verificar/restaurar a un destino ausente. Mantén estas copias privadas, cifradas según la política del equipo y fuera del checkout. El actualizador no elimina almacenes de análisis.

Una instalación actualizada conserva una carpeta `*.rollback-*` completa. Para usarla, aparta la instalación actual en otra carpeta vacía y pasa la carpeta de rollback a `--rollback ... --restore-to ...`; el comando no sobrescribe un destino presente.
