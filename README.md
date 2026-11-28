<p align="center"><img src="docs/images/rea-windows-suite.svg" alt="REA WINDOWS SUITE — Local-first MCP observability for Windows" width="100%"></p>

<h1 align="center">REA Windows Suite</h1>
<p align="center"><strong>Observabilidad local de MCP para Windows · Local-first MCP observability</strong></p>
<p align="center">
  <a href="https://github.com/Jcmr5720/rea-windows-suite/actions/workflows/ci.yml"><img src="https://github.com/Jcmr5720/rea-windows-suite/actions/workflows/ci.yml/badge.svg" alt="Windows CI"></a>
  <a href="VERSION"><img src="https://img.shields.io/badge/version-0.1.1-35BFC5" alt="Version 0.1.1"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078D4" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/MCP-ChatGPT%20%2B%20Claude-6A5ACD" alt="MCP ChatGPT + Claude">
  <img src="https://img.shields.io/badge/design-local%20%26%20read--only-2F855A" alt="Local read-only design">
</p>
<p align="center"><a href="#comenzar-en-windows">Instalación</a> · <a href="#capturas-del-dashboard">Capturas</a> · <a href="https://github.com/Jcmr5720/rea-windows-suite/releases">Descargar portable</a> · <a href="CONTRIBUTING.md">Colaborar</a> · <a href="#english-overview">English</a></p>

**REA Windows Suite** es un centro de observabilidad local para instalaciones autorizadas de REA Windows V2. Reúne procesos, túneles, conexiones MCP, actividad de ChatGPT y Claude, investigaciones asíncronas y el Resource Gate en un único panel. No requiere publicar el motor ni exponer el dashboard a Internet.

> **Alcance:** este repositorio contiene el monitor y sus adaptadores. Reutiliza el runtime autorizado de REA y su catálogo de herramientas; no contiene el motor privado ni credenciales o túneles personales. El modo demo funciona sin dicho runtime.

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

## Hoja de ruta / Roadmap

- [x] Dashboard local con atribución separada de ChatGPT y Claude.
- [x] Collectors Windows C# y Rust; CI y distribución portable.
- [x] Diagnóstico, setup y demo reproducible.
- [ ] Certificar migraciones de túneles en instalaciones reales autorizadas.
- [ ] Instalador y actualización verificable, según disponibilidad del runtime.
- [ ] Métricas de transporte más precisas, sin recopilar payloads privados.

## Comunidad

¿Tienes una propuesta o encontraste un fallo? Abre un [issue](https://github.com/Jcmr5720/rea-windows-suite/issues) con datos anonimizados. Las contribuciones en español e inglés son bienvenidas. Consulta [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) y [SECURITY.md](SECURITY.md). Si el proyecto te resulta útil, puedes marcarlo con una estrella en GitHub.

## English overview

REA Windows Suite is a local-first MCP observability toolkit for Windows. It monitors an existing authorized REA Windows V2 runtime, with separate ChatGPT and Claude views, process and TCP/UDP metrics, resource-gate status, and asynchronous work history. The private analysis engine is not included. The dashboard is loopback-only and read-only; no MCP arguments, full replies or tokens are recorded by the telemetry proxy.

**Try it:** download the source and run `DEMO.cmd` on Windows or `python3 apps/dashboard/monitor.py --demo` on Linux/macOS. For live integration, install Python 3.9+, Node.js 20+, and an authorized REA runtime, then run `CONFIGURAR.cmd`, `INICIAR.cmd`, and `DOCTOR.cmd`. Download the portable Windows build from the [latest successful CI run](https://github.com/Jcmr5720/rea-windows-suite/actions/workflows/ci.yml).

Built with C#, Python, Rust and Node.js. See [architecture](docs/ARCHITECTURE.md) and [security](docs/SECURITY.md) for implementation details. Not affiliated with OpenAI or Anthropic.
