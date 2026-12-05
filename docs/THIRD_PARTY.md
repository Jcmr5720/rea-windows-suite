# Componentes de terceros

Las herramientas siguientes son dependencias externas opcionales. El instalador las obtiene desde sus proyectos oficiales y no las incluye ni vuelve a publicar en el ZIP de REA Windows Suite.

| Componente | Uso | Procedencia y licencia |
|---|---|---|
| Ghidra 12.2 | Motor externo de ingeniería inversa, solo si el usuario lo instala | [National Security Agency / Ghidra](https://github.com/NationalSecurityAgency/ghidra), Apache License 2.0. |
| Eclipse Temurin JDK 25 | Runtime Java externo requerido por Ghidra 12.2 | [Eclipse Adoptium](https://adoptium.net/), GPLv2 con GNU Classpath Exception para los binarios. |

El instalador solicita acuerdos del gestor de paquetes cuando se selecciona Temurin. Para Ghidra, comprueba el hash SHA-256 publicado por el proyecto antes de extraer. Consulta los avisos y licencias incluidos por cada distribución instalada.

Este cambio no añade ni sustituye una licencia para el código de REA Windows Suite. Revisa los avisos del repositorio original antes de redistribuir código o artefactos.
