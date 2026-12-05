# Seguridad y privacidad

Este proyecto no publica la instalación privada ni secretos de los usuarios. El repositorio contiene únicamente código reutilizable y rutas de ejemplo.

- Autenticación del daemon: se lee el archivo local configurado, solo después de identificar el listener esperado. No se registra el token ni se devuelve al dashboard; se transmite exclusivamente por loopback al daemon de REA.
- No se expone el dashboard a Internet: el servidor escucha únicamente 127.0.0.1 en un puerto efímero, usa una ruta de sesión aleatoria, sin CORS y sin almacenamiento de caché.
- El proxy conserva los bytes de MCP y no guarda argumentos, respuestas completas, esquemas, credenciales ni payloads. Para llamadas MCP registra nombres de herramientas, estado y duración; para `tools/list` registra el total paginado, versión de protocolo y SHA-256 del catálogo, no los nombres de catálogo.
- Los diarios se leen sin modificarlos; las rutas completas no se envían al panel. La configuración y eventos se guardan localmente.
- No se fuerzan reinicios, cancelaciones, liberaciones de gate ni cambios de servicios. Claude se puede migrar explícitamente con respaldo; Codex recibe un fragmento TOML separado para incorporación manual. El instalador portable mantiene una carpeta de rollback y el respaldo de almacenes solo corre por selección explícita del usuario.
- Los procesos y sockets son observaciones del sistema, no prueba de autenticidad remota. Los datos sin atribución quedan visibles como desconocidos.
- Los transportes remotos deben usar los mecanismos de autenticación y TLS autorizados del usuario. No se crea ningún endpoint MCP público por defecto.
- No se incluye actualización automática que ejecute código descargado. Instala versiones de fuentes verificadas; el paquete portable se construye desde una lista permitida.
