<p align="center"><img src="docs/images/rea-brand-banner.png" alt="REA Windows Suite — MCP observability &amp; recovery" width="100%"></p>

<h1 align="center">REA Windows Suite</h1>
<p align="center"><strong>Local-first MCP observability &amp; recovery for Windows</strong><br>Observa, diagnostica y mantén tu instalación REA en Windows.</p>
<p align="center">
  <a href="https://github.com/Jcmr5720/rea-windows-suite/actions/workflows/ci.yml"><img src="https://github.com/Jcmr5720/rea-windows-suite/actions/workflows/ci.yml/badge.svg" alt="Windows CI"></a>
  <a href="VERSION"><img src="https://img.shields.io/badge/version-0.3.1-35BFC5" alt="Version 0.3.1"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078D4" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/MCP-ChatGPT%20%2B%20Claude%20%2B%20Codex-6A5ACD" alt="MCP ChatGPT + Claude + Codex">
  <img src="https://img.shields.io/badge/design-local%20%26%20read--only-2F855A" alt="Local read-only design">
</p>
<p align="center"><a href="#comenzar-en-windows">Instalación</a> · <a href="#capturas-del-dashboard">Capturas</a> · <a href="https://github.com/Jcmr5720/rea-windows-suite/releases">Descargar portable</a> · <a href="CONTRIBUTING.md">Colaborar</a> · <a href="#english-overview">English</a> · <a href="docs/BRAND.md">Brand assets</a></p>

**REA Windows Suite** es un centro local de observabilidad y mantenimiento de instalaciones autorizadas de REA Windows V2. Reúne procesos, túneles, conexiones MCP de ChatGPT, Claude y Codex, el catálogo observado dinámicamente, investigaciones asíncronas y el Resource Gate. Incluye diagnóstico de Java/Ghidra, actualización portable con rollback y respaldo verificable del almacenamiento. No publica el motor ni expone el dashboard a Internet.

### Novedades de 0.3.1

En Operaciones puedes distinguir el progreso del análisis, el heartbeat de la operación y el del worker. El monitor muestra la ventana de inactividad cuando el runtime la publica y avisa si queda una limpieza sin confirmar.

Tras configurar la suite puedes iniciar el monitor sin consola con `pyw -3 setup/supervise.py` y detenerlo con `py -3 setup/supervise.py --stop`. El supervisor limita los reintentos y conserva un registro rotativo. La vista de actividad reutiliza eventos saneados sin volver a leer archivos idénticos.

Para buscar herramientas en una exportación local usa `py -3 setup/discover.py catalog.json ghidra --limit 5`. Consulta [operación, diagnóstico y limitaciones](docs/OPERATIONS.md).

El adaptador de desarrollo de REA V4 también puede usar un [catálogo persistente de fuentes](docs/source-catalog.md) para investigación incremental; las rutas y los índices permanecen locales.

> **Alcance:** este repositorio contiene el monitor, adaptadores MCP y utilidades locales de instalación. Observa el catálogo que anuncia el runtime REA autorizado; no incluye ni modifica el motor privado, workers internos, credenciales o túneles personales. El modo demo funciona sin dicho runtime.

## Capturas del dashboard

Capturas obtenidas al ejecutar **REA Windows Suite 0.1.1** en modo demo, con datos de ejemplo. No son mockups ni mediciones de una instalación privada.

<img src="docs/images/dashboard-overview.jpg" alt="Dashboard real: ChatGPT, Claude, métricas de CPU y RAM, conexiones, Resource Gate, series temporales y procesos" width="100%">

<details open>
<summary><strong>Operaciones e investigaciones</strong></summary>

![Historial de operaciones, fases y errores](docs/images/dashboard-operations.jpg)

</details>
<details open>
<summary><strong>Actividad MCP</strong></summary>

![Metadatos de llamadas MCP por cliente y duración](docs/images/dashboard-mcp.jpg)

</details>

## Prueba rápida sin instalar REA

En Windows, ejecuta `DEMO.cmd`. En Linux/macOS, con Python instalado, ejecuta:

```bash
python3 apps/dashboard/monitor.py --demo
```

Se abre un dashboard local con datos simulados. No requiere Node.js, compiladores, túneles, tokens ni conexión a IA. Para usar las capturas como guía, consulta [el script reproducible](scripts/capture_demo.py).

## Comenzar en Windows

[**Descargar una versión portable**](https://github.com/Jcmr5720/rea-windows-suite/releases). También puedes obtener la compilación más reciente en [GitHub Actions](https://github.com/Jcmr5720/rea-windows-suite/actions/workflows/ci.yml): abre una ejecución exitosa y descarga `REA-Windows-Suite-Portable` en Artifacts (puede requerir iniciar sesión en GitHub). El ZIP incluye el paquete de la suite.

Requisitos: Windows 10/11, Python 3.9+, Node.js 20+ para los proxies y una instalación REA autorizada. Ghidra 12.2 requiere JDK 25 de 64 bits. El artefacto portable incluye dos colectores Windows y un manifiesto SHA-256; no requiere compiladores.

1. Descarga el código de este repositorio o el artefacto portable de CI y extrae una carpeta estable.
2. Si necesitas instalar el toolchain, ejecuta expresamente `pwsh -File .\setup\install_toolchain.ps1 -InstallJdk -InstallGhidra`. Descarga Temurin y Ghidra desde sus fuentes oficiales y verifica el SHA-256 de Ghidra. El script no escribe variables globales ni reinicia procesos; winget ejecuta el instalador de Temurin con sus propias opciones.
3. Ejecuta **CONFIGURAR.cmd**. Indica la carpeta autorizada de REA y Node.js. Para que proveedores MCP y workers hijos nuevos hereden JDK 25/Ghidra, pasa `--java-home "<JDK 25>" --ghidra-home "<Ghidra 12.2>"`. El proxy de ChatGPT solo afecta al adaptador stdio; configura el daemon persistente con su gestor REA para corregir el entorno de una JVM ya ejecutándose. El asistente guarda la ruta local del archivo de autenticación, no su contenido.
4. Ejecuta **DOCTOR.cmd** y luego **INICIAR.cmd**. El doctor verifica Node 20+, configuración, JDK 25/Ghidra 12.2+ y detecta procesos Java REA que sigan usando otra ruta; nunca los termina.
5. Ejecuta **DEMO.cmd** para explorar el panel con datos simulados.

No se crean túneles públicos automáticamente ni se reinician servicios. Se conservan conexiones y credenciales. Los procesos existentes mantienen su entorno anterior; la configuración Java aplica al volver a iniciar el proveedor MCP desde su gestor.

### ChatGPT

El monitor usa el protocolo local de estado del daemon persistente REA y la consulta **rea_analysis_list** sin iniciar análisis. El puerto predeterminado 49377 es configurable. Antes de autenticarse comprueba que el listener de loopback corresponde al proceso REA y a la ruta configurada. La consulta permite mostrar el Resource Gate global y propietario cuando están disponibles, así como el historial de investigaciones de ChatGPT. El estado autenticado del daemon **no demuestra** que el túnel externo o ChatGPT estén conectados en ese instante.

El proxy observa `tools/list` y sigue todas sus páginas `nextCursor`. El panel muestra el total observado y un SHA-256 del catálogo, sin asumir un número fijo ni guardar nombres, esquemas o payloads de herramientas.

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

### Codex

El configurador crea `codex-mcp.generated.toml`, que puedes revisar e integrar manualmente en `~/.codex/config.toml` sin reemplazar otras entradas. El proxy asigna a Codex su propia clave de investigación y almacenamiento local. No edita el archivo de Codex automáticamente.

## Panel

- Tarjetas independientes de ChatGPT, Claude y Codex: procesos, túneles, TCP, operaciones, fallos, CPU, RAM y catálogo MCP observado.
- Historial por clave de investigación; los registros ambiguos permanecen **Sin atribuir**.
- Estado global del Resource Gate consultado al daemon o inferido/registrado con fuente explícita; no reemplaza al gate del runtime.
- Actividad MCP por proxy: herramienta, respuesta, duración e ID de operación cuando se puede extraer.
- Procesos, conexiones, gráficos y alertas de operaciones sin progreso registrado.
- PIDs sugeridos o fijados manualmente, lista de diarios configurable. Los PID son temporales y deben revisarse tras reinicios.
- No mide bytes/s por túnel ni captura paquetes o contenido de solicitudes.

La configuración queda en `%LOCALAPPDATA%\REA-Windows-Suite\config.json`, fuera del repositorio. El historial local se lee de los almacenes existentes; eventos y datos de Claude/Codex se guardan localmente con límites. La actualización portable no toca AppData ni los almacenes configurados.

## Actualizar, volver atrás y respaldar análisis

El actualizador valida el ZIP y los hashes del manifiesto nativo, prepara staging y conserva la versión anterior en una carpeta `*.rollback-*`. Lleva a la nueva carpeta la configuración local, los fragmentos MCP generados y `analysis_store`/`events` si están dentro de la instalación. La configuración AppData y los datos externos quedan intactos.

```powershell
python setup/update.py .\REA-Windows-Suite-0.3.1-Portable.zip --destination "D:\Apps\REA-Windows-Suite"
python setup/update.py --rollback "D:\Apps\REA-Windows-Suite.rollback-<id>" --restore-to "D:\Apps\REA-Windows-Suite"
```

Rollback requiere que el destino esté ausente; así no sobrescribe una instalación ni datos existentes. Respalda un almacén persistente a una ubicación privada independiente y verifica su manifiesto SHA-256:

```powershell
python setup/store_backup.py "$env:LOCALAPPDATA\REA_V2\analysis_store\ops" "E:\REA-backups\ops"
python setup/store_backup.py --verify "E:\REA-backups\ops"
python setup/store_backup.py --restore "E:\REA-backups\ops" --restore-to "E:\REA-restored\ops"
```

El respaldo contiene análisis privados: mantenlo fuera del repositorio y no lo compartas.

## Arquitectura y desarrollo

| Área | Tecnología |
|---|---|
| Dashboard local y recopilación | Python + HTML/CSS/JavaScript |
| Procesos Windows | C# / WMI / System.Diagnostics |
| Conexiones | Rust / netstat |
| Proxy MCP | Node.js (sin dependencias npm; ChatGPT, Claude y Codex) |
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

## Hoja de ruta / Roadmap

- [x] Dashboard con atribución separada de ChatGPT, Claude y Codex; catálogo MCP dinámico por paginación.
- [x] Collectors Windows C# y Rust; CI y distribución portable.
- [x] Diagnóstico, setup y demo reproducible.
- [ ] Certificar migraciones de túneles en instalaciones reales autorizadas.
- [x] Diagnóstico JDK/Ghidra, instalador explícito, actualización portable con rollback y respaldo verificable de almacenes.
- [ ] Métricas de transporte más precisas, sin recopilar payloads privados.

## Comunidad

¿Tienes una propuesta o encontraste un fallo? Abre un [issue](https://github.com/Jcmr5720/rea-windows-suite/issues) con datos anonimizados. Las contribuciones en español e inglés son bienvenidas. Consulta [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) y [SECURITY.md](SECURITY.md). Si el proyecto te resulta útil, puedes marcarlo con una estrella en GitHub.

## English overview

REA Windows Suite is a local-first observability and maintenance toolkit for authorized REA Windows V2 runtimes. It monitors ChatGPT, Claude and Codex MCP clients, paginated catalogs without a fixed expected tool count, runtime readiness, analysis history, and the Resource Gate. Portable updates retain rollback; analysis-store backups are SHA-256 verified. The private engine is not included. The dashboard is loopback-only and read-only; the proxy does not record MCP arguments, full replies, schemas or tokens.

**Try it:** download the source and run `DEMO.cmd` on Windows or `python3 apps/dashboard/monitor.py --demo` on Linux/macOS. For live integration, install Python 3.9+, Node.js 20+, and an authorized REA runtime, then run `CONFIGURAR.cmd`, `DOCTOR.cmd`, and `INICIAR.cmd`. JDK 25/Ghidra 12.2 are optional until selected. Download the portable Windows build from [Releases](https://github.com/Jcmr5720/rea-windows-suite/releases).

Built with C#, Python, Rust and Node.js. See [architecture](docs/ARCHITECTURE.md) and [security](docs/SECURITY.md) for implementation details. Not affiliated with OpenAI or Anthropic.
