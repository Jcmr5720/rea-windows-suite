# REA Windows Suite

> Panel local, configuración y observabilidad de REA Windows V2, con conexiones MCP separadas para ChatGPT y Claude.

## Versión 0.1.0 — integración con el runtime existente

Este repositorio contiene la aplicación de supervisión y los adaptadores de integración. Está diseñado para reutilizar una instalación **autorizada** de REA Windows V2, conservando su catálogo, Ghidra y demás proveedores, sin sustituir el motor de análisis ni duplicar el Resource Gate.

**No contiene** el runtime privado de REA, binarios de terceros, credenciales, túneles preconfigurados de una persona ni ejecutables de juegos. En una máquina nueva primero debe instalarse el runtime REA autorizado; la suite no descarga ni inventa ese motor.

## Comenzar en Windows

Requisitos: Windows 10/11, Python 3.9+, Node.js 20+ para los proxies, la instalación REA existente. El artefacto portable de CI incluye los dos colectores Windows precompilados y un manifiesto SHA-256; no requiere instalar compiladores. Si usas el código fuente, Rust y el compilador C# de .NET Framework son opcionales: existen respaldos nativos de Windows.

1. Descarga el código de este repositorio o el artefacto portable de CI y extrae una carpeta estable.
2. Ejecuta **CONFIGURAR.cmd**. Indica la carpeta que contiene `rea_mcp_mux.cjs` y la ruta de Node.js. Si la carpeta contiene el archivo de autenticación del daemon, el asistente guarda únicamente su **ruta local**, no su contenido.
3. Ejecuta **INICIAR.cmd**. Se abre el panel en tu navegador, en loopback. El modo real es solo lectura.
4. Ejecuta **DOCTOR.cmd** para verificar dependencias, configuración y conexión al daemon. **DEMO.cmd** permite explorar el panel con datos simulados.

No se crean túneles públicos automáticamente ni se reinician servicios. El daemon y el túnel autenticado que ya funcionan se conservan.

### ChatGPT

El monitor usa el protocolo local de estado del daemon persistente REA y la consulta **rea_analysis_list** sin iniciar análisis. El puerto predeterminado 49377 es configurable. Antes de autenticarse comprueba que el listener de loopback corresponde al proceso REA y a la ruta configurada. La consulta permite mostrar el Resource Gate global y propietario cuando están disponibles, así como el historial de investigaciones de ChatGPT. El estado autenticado del daemon **no demuestra** que el túnel externo o ChatGPT estén conectados en ese instante.

Si quieres registrar todas las llamadas MCP de ChatGPT, puedes configurar el adaptador stdio ya autorizado que utiliza tu túnel actual:

```powershell
.\CONFIGURAR.cmd --chatgpt-adapter "C:\ruta\adaptador-existente.cjs"
```

El asistente genera el comando local de proxy en `chatgpt-transport.generated.json`. Úsalo **solo** como reemplazo del comando stdio del adaptador existente de tu proveedor, conservando su autenticación y opciones. El proxy jamás lanza un segundo mux de ChatGPT. Los argumentos adicionales del adaptador pueden pasarse con `--chatgpt-adapter-arg` (repetible); no pases secretos por argumentos de proceso.

### Claude

El asistente genera `claude-mcp.generated.json` con el comando para arrancar el proxy stdio y el mux de REA en una sesión etiquetada `claude`. Cierra sesiones de REA/Claude activas antes de migrar la entrada y conserva el nombre del servidor existente para evitar duplicar motores. Puedes aplicar la entrada explícitamente:

```powershell
.\CONFIGURAR.cmd --apply-claude --claude-server-name rea-existente --replace-claude
```

Se conserva el resto de la configuración de Claude y se crea respaldo local. El proxy reenvía JSON-RPC sin modificar bytes y registra solo metadatos permitidos. Un proxy stdio activo es evidencia local, no garantía del estado de una conversación remota.

## Panel

- Tarjetas independientes de ChatGPT y Claude: procesos, túneles, TCP, operaciones, fallos, CPU y RAM.
- Historial por clave de investigación; los registros ambiguos permanecen **Sin atribuir**.
- Estado global del Resource Gate consultado al daemon o inferido/registrado con fuente explícita; no reemplaza al gate del runtime.
- Actividad MCP por proxy: herramienta, respuesta, duración e ID de operación cuando se puede extraer.
- Procesos, conexiones, gráficos y alertas de operaciones sin progreso registrado.
- PIDs sugeridos o fijados manualmente, lista de diarios configurable. Los PID son temporales y deben revisarse tras reinicios.
- No mide bytes/s por túnel ni captura paquetes o contenido de solicitudes.

La configuración queda en `%LOCALAPPDATA%\REA-Windows-Suite\config.json`, fuera del repositorio. El historial local se lee desde los directorios originales de REA y el nuevo directorio Claude. Si la configuración antigua usa una clave de investigación distinta, añade su clave conocida mediante `--claude-journal-key`; no adivines las claves de sesiones. Los eventos del proxy se guardan bajo AppData, con límite por archivo.

## Arquitectura y desarrollo

| Área | Tecnología |
|---|---|
| Dashboard local y recopilación | Python + HTML/CSS/JavaScript |
| Procesos Windows | C# / WMI / System.Diagnostics |
| Conexiones | Rust / netstat |
| Proxy MCP | Node.js (sin dependencias npm) |
| Setup y diagnóstico | Python + CMD / PowerShell |
| Distribución | GitHub Actions + ZIP portable |

Se preserva el dashboard original y se evita incorporar React u otro framework hasta que exista una necesidad real.

```powershell
$env:PYTHONPATH = "apps/dashboard"
python -m unittest discover -s tests -v
node --test --test-concurrency=1 tests/proxy.test.cjs tests/dashboard.test.cjs
python scripts/build_portable.py
```

Consulta [arquitectura](docs/ARCHITECTURE.md) y [seguridad](docs/SECURITY.md). El flujo de CI compila y prueba los colectores en Windows, los incluye en el ZIP portable y comprueba sus sumas de integridad. Las herramientas de ingeniería inversa, sus versiones y su compatibilidad dependen del runtime instalado.
