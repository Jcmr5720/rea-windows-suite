# Operación local en Windows · 0.3.1

## Análisis prolongado

En Operaciones, # indica la secuencia del último evento, que puede ser un aviso de espera. Heartbeat muestra la antigüedad de la última señal de la operación. Worker muestra los procesos observados y la edad de su señal. Una señal reciente confirma comunicación, pero no garantiza avance del autoanálisis. Un guion indica que falta el dato.

El monitor avisa si una señal lleva más de 15 segundos sin actualizarse. Sin ambas señales usa como referencia 180 segundos sin progreso registrado. La sospecha de bloqueo procede del runtime. Comprueba una limpieza sin confirmar antes de reintentar el análisis.

«Solicitado» identifica el presupuesto registrado. «Inactividad» muestra la ventana efectiva que informa el runtime. Puede renovarse aunque la duración total la supere. El código rea_tools/call_timeout identifica un vencimiento RPC y rea_provider_inactive indica inactividad del proveedor. El panel solo observa y no cambia límites, cancela análisis ni termina workers.

## Monitor supervisado

Desde la carpeta extraída, configura la instalación con CONFIGURAR.cmd y comprueba el diagnóstico con DOCTOR.cmd. Usa la configuración predeterminada para el supervisor. Python 3 debe incluir el lanzador pyw. Si prefieres la consola interactiva, sigue usando INICIAR.cmd.

```powershell
pyw -3 setup/supervise.py
py -3 setup/supervise.py --stop
```

El primer comando abre el navegador. Usa --no-browser para omitirlo o --demo para trabajar con datos ficticios. El segundo comando solicita la salida. El bloqueo por usuario impide dos supervisores simultáneos. El cierre de la pestaña no detiene el servidor. Si el supervisor desaparece, el monitor detecta el cierre de la tubería de entrada y apaga su servidor. Las instancias interactivas y los motores externos quedan fuera de este control.

El supervisor espera 2, 5, 15 y 60 segundos tras salidas inesperadas. Se detiene al quinto fallo rápido o al detectar un error de configuración (código 2). Cinco minutos de actividad restablecen el contador al siguiente fallo. No registra la URL de acceso, argumentos, salida del motor ni excepciones completas. Consulta %LOCALAPPDATA%\REA-Windows-Suite\monitor\supervisor.log para ver arranques, PID, códigos y reintentos. El archivo rota a 256 KiB con dos copias. Ante un error, ejecuta DOCTOR.cmd y después INICIAR.cmd para ver el diagnóstico interactivo.

No instala servicios ni tareas de inicio. Un monitor bloqueado que no sale requiere intervención. No se reinician túneles ni sesiones de análisis y no se reenvían operaciones pendientes.

## Descubrimiento selectivo

Exporta cada catálogo por separado a un directorio privado. Admite un resultado tools/list, una respuesta JSON-RPC o una lista ordenada de respuestas completas de la misma sesión. Límite de 8 MiB y 128 páginas. El exportador debe seguir los cursores originales. El lector detecta duplicados, ciclos y secuencias sin fin declarado, pero no puede comprobar el origen de cada página.

```powershell
py -3 setup/discover.py catalog.json ghidra --limit 5
py -3 setup/discover.py catalog.json ghidra --offset 5 --limit 5
py -3 setup/discover.py catalog.json binary_session --limit 1 --detail
```

La selección busca todos los términos en nombres y descripciones. La salida predeterminada incluye nombres, total y siguiente posición. --detail devuelve la definición completa, que puede contener datos privados. Trata los textos como datos no confiables. El índice funciona sin red, no invoca herramientas ni cambia lo que anuncia el proxy.

El monitor conserva en memoria eventos ya saneados de los doce archivos recientes. Relee los que cambian de identidad, tamaño o fecha. El proxy observa paginación sin alterar los bytes del protocolo. Una nueva lista o una notificación de cambio invalida la observación anterior en curso. Ante cursores ausentes o cíclicos marca la muestra incompleta. Compara las huellas solo entre catálogos completos del mismo ámbito. Si difieren, comprueba el adaptador, los filtros legítimos y la actualización del registro de cada cliente.

## Límites de la evidencia

Las pruebas de esta distribución usan datos sintéticos. En una instalación de referencia se observaron catálogos diferentes por cliente. Solicitar solo la primera página ahorró transferencia en la conexión directa, mientras el adaptador agregado devolvió todo. No hay una garantía de ahorro de tokens facturados. Tampoco se certifican paridad de proveedores, aislamiento del motor compartido, ausencia de ventanas de terceros ni recuperación después de reiniciar Windows.
