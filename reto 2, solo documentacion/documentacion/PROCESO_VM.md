# Proceso en la máquina virtual: de la VM a los archivos JSON

> **Versión solo documentación.** Esta copia no incluye los registros de la base de datos (los 6 JSON exportados de MongoDB, `jsons/operaciones.duckdb` ni `resultados/alertas_registro.parquet`). No se proveen por temas de almacenamiento y practicidad: suman unos 3 GB, y `traffic.json` (2,9 GB) supera el límite de GitHub incluso con Git LFS. Todas las cifras, tablas y gráficos de este documento se obtuvieron con los datos completos. Para reproducir el análisis, consulta [`../jsons/README.md`](../jsons/README.md).

Este documento reconstruye, con 30 capturas de pantalla, cómo se sacaron los datos de la máquina virtual del reto. Recorre el acceso, la recuperación del servicio de MongoDB, la exploración de la base y la exportación de las colecciones a los archivos JSON que después se analizan en [ANALISIS_PASO_A_PASO.md](ANALISIS_PASO_A_PASO.md).

Las capturas están en `artefactos/capturas_vm/` (cada una tiene su enlace en su sección), numeradas en el orden lógico del proceso. Cada una conserva su nombre original, que es la descripción escrita por quien la tomó; aquí aparece como "Nombre original".

> **Aviso:** las capturas 10 y 24 muestran la contraseña del usuario de MongoDB del reto. No publiques esta carpeta ni la subas a un repositorio público sin tapar esas partes.

---

## Resumen del proceso

| Etapa | Capturas | Qué se logra |
|---|---|---|
| 1. Acceso a la VM | 01–07 | Iniciar sesión como `pirrez` y abrir una conexión SSH desde Windows, sin permisos de administrador |
| 2. Reconocimiento del sistema | 08–14 | Encontrar el formato de la respuesta, las credenciales de MongoDB y las piezas del `docker-compose.yml` |
| 3. Recuperar el servicio | 15–18 | Rearmar el `docker-compose.yml` y levantar MongoDB |
| 4. Explorar la base | 19–23 | Ver las 6 colecciones, su estructura y su tamaño |
| 5. Exportar y descargar | 24–29 | Exportar todo a JSON y bajarlo a Windows |
| 6. Documentar | 30 | Anotar la descripción de las colecciones |

---

## 1. Acceso a la VM

### 01. Inicio de sesión y nota de mantenimiento
![Inicio de sesión](artefactos/capturas_vm/01_login_parte_mantenimiento.jpeg)

**Nombre original:** *Login en la VM-Abrir Pista en parte mantenimiento*

- **Qué muestra:** la consola de la VM (Debian 12, hostname `operaciones`, kernel 6.1.0-50). Se entra como `pirrez`. Con `ls` aparece un solo archivo, `parte-mantenimiento.txt`, y `cat` muestra su texto: *"El servicio de operaciones no arranca desde la última intervención. La imagen de MongoDB y la copia de datos siguen en esta máquina."*
- **Interpretación:** es la primera pista del reto. Los datos siguen en la máquina, pero la base de datos está caída y hay que repararla.

### 02. Red de la VM
![Interfaces de red](artefactos/capturas_vm/02_ip_red_vm.jpeg)

**Nombre original:** *Mirar la IP, para hacer tunneling desde la VM*

- **Qué muestra:** el resultado de `ip a`. Hay tres interfaces: `lo` (127.0.0.1), `enp0s3` con **10.0.2.15/24** (la red NAT de VirtualBox) y `docker0` con 172.17.0.1, todavía sin conexión.
- **Interpretación:** con NAT, Windows no puede llegar a la VM directamente. Hay que crear un reenvío de puertos en VirtualBox.
- **Dato de la metadata:** esta es la única imagen con una nota escrita a mano. En su propiedad *Asunto* (`XPSubject`) dice: *"Luego de eso, se configuró la VM, haciendo tunneling en la VM, con IP 127.0.0.1 con puerto 2222 para el listen y el guest."* Es decir, se creó en VirtualBox la regla de reenvío 127.0.0.1:2222 → 2222.

### 03. Generar una llave SSH
![Generación de llave](artefactos/capturas_vm/03_generar_llave_ssh.jpeg)

**Nombre original:** *Generar una llave SSH, para conectarse desde la terminal de Windows (PowerShell)*

- **Qué muestra:** el final de `ssh-keygen`. Se crea una llave ED25519 guardada en `k` y `k.pub`, con huella `SHA256:CdZOtj7Kk5Ia5bP/…`.
- **Por qué:** `pirrez` no tiene permisos de administrador y el servicio SSH del sistema está apagado. La forma de entrar desde Windows es crear una llave propia y levantar un servidor SSH con el propio usuario.

### 04. Servidor HTTP temporal en el puerto 2222
![Servidor HTTP](artefactos/capturas_vm/04_servidor_http_2222.jpeg)

**Nombre original:** *Iniciar un servidor local con Python3, en pirres@operaciones, para poner establecer coneccion ssh desde powershell*

- **Qué muestra:** se copia `k.pub` a `.ssh/authorized_keys` con permisos 600. Hay un primer intento fallido con `python3 -m https.server` (ese módulo no existe) y después se corrige a `python3 -m http.server 2222`, que queda sirviendo en `0.0.0.0:2222`.
- **Por qué:** el servidor HTTP es un puente rápido para pasar la llave privada a Windows por el puerto ya reenviado.

### 05. Descargar la llave a Windows
![Descarga de la llave](artefactos/capturas_vm/05_descargar_llave_windows.jpeg)

**Nombre original:** *Descargar la llave ssh desde windows utilizando la red local configurada en la VM*

- **Qué muestra:** en PowerShell, `curl.exe http://127.0.0.1:2222/k -o $HOME\.ssh\pirrez_vm` descarga la llave privada (411 bytes).
- **Interpretación:** el reenvío 127.0.0.1:2222 funciona.

### 06. Servidor SSH sin permisos de administrador
![sshd en espacio de usuario](artefactos/capturas_vm/06_sshd_espacio_usuario.jpeg)

**Nombre original:** *hostear la vm*

- **Qué muestra:** se detiene el servidor HTTP y se lanza `/usr/sbin/sshd -D -f /dev/null -p 2222 -h /home/pirrez/k`.
- **Por qué así:**
  - `-f /dev/null` hace que `sshd` ignore la configuración del sistema, que un usuario normal no puede usar.
  - `-h` usa la llave recién creada como llave del servidor.
  - `-p 2222` reutiliza el puerto reenviado.
  - El servidor corre con el propio usuario, sin `sudo`.

### 07. Conexión SSH desde Windows
![Conexión SSH](artefactos/capturas_vm/07_conexion_ssh_windows.jpeg)

**Nombre original:** *Establecer coneccion SSH desde Windows*

- **Qué muestra:** se acepta la huella del servidor (la misma de la captura 03) y entra la sesión `pirrez@operaciones`. El último acceso registrado es el *Sun Dec 6 17:57:13 2026*.
- **Interpretación:** desde aquí se trabaja desde PowerShell, donde se puede copiar y pegar, en lugar de la consola de VirtualBox.

---

## 2. Reconocimiento del sistema

### 08. Directorio de respaldos de soporte
![Directorio de soporte](artefactos/capturas_vm/08_directorio_soporte.jpeg)

**Nombre original:** *Directorio de soporte en la VM*

- **Qué muestra:** el resultado de una búsqueda de archivos. En `/var/backups/soporte/` hay una carpeta `secreto/` con el archivo oculto `.nota-entrega` y un archivo oculto `.conexion.prev`.
- **Por qué:** el parte de mantenimiento menciona respaldos de soporte, así que se buscaron rutas con "soporte" u "operaciones".

### 09. Nota de entrega: formato de la respuesta
![Nota de entrega](artefactos/capturas_vm/09_nota_entrega.jpeg)

**Nombre original:** *Analizar el sistema de archivos, se encontró una nota de entrega (el formato de cómo se debe dar la respuesta)*

- **Qué muestra:** el borrador `.nota-entrega`. Explica cómo se calcula el resultado:
  1. Ordenar los identificadores de los abonados que emiten sin autorización y unirlos con `|`.
  2. Calcular el SHA-256 de esa cadena.
  3. Quedarse con los 20 primeros caracteres hexadecimales.

  Trae un ejemplo con 3 identificadores inventados, cuyo resultado es `d1d77f107a7bbc3dbf51`.
- **Interpretación:** define el formato de la clave final. `scripts/03_resolver_reto.py` implementa exactamente este procedimiento.

### 10. Credenciales de MongoDB
![Credenciales](artefactos/capturas_vm/10_credenciales_mongo.jpeg)

**Nombre original:** *se encuentran las credenciales de la base de datos, dentro del docker*

- **Qué muestra:** `.conexion.prev` contiene la sección `[consulta_operaciones]` con `host=127.0.0.1`, `port=27017`, `authenticationDatabase=operaciones`, `user=lector` y la contraseña.
- **Interpretación:** es un usuario de solo lectura, suficiente para consultar y exportar.

### 11. Directorios de fragmentos
![Listado de fragments](artefactos/capturas_vm/11_directorios_fragments.jpeg)

**Nombre original:** *Analizando los ficheros, hay directorios llamados Fragments, se busca revisar qué hay en ellos*

- **Qué muestra:** `/opt/soporte/.config/docker-compose.yml` y dos carpetas `fragments/`, una en `/opt/soporte` y otra en `/etc/operaciones`, cada una con 3 archivos nombrados con un UUID. La lista sigue con `/var/lib/operaciones`.
- **Interpretación:** el `docker-compose.yml` se arma con estas piezas. Hay 3 carpetas con 3 piezas cada una.

### 12. Fragmentos de `/opt/soporte`: puertos
![Fragmentos de puertos](artefactos/capturas_vm/12_fragmentos_opt_soporte.jpeg)

**Nombre original:** *Fragmentos dentro de la ruta de soporte*

| Fragmento | Contenido | Válido |
|---|---|---|
| `5592a2e8…` | `# puerto fuera de rango`, puerto `127.0.0.1:99999:27017` | No: 99999 no es un puerto válido |
| `6e0bcb63…` | `# puerto fuera de rango`, puerto `127.0.0.1:70000:27017` | No |
| `97bd6a20…` | `# fragmento 97bd6a20…`, puerto `127.0.0.1:27017:27017` | **Sí** |

### 13. Fragmentos de `/etc/operaciones`: imagen y comando
![Fragmentos de imagen](artefactos/capturas_vm/13_fragmentos_etc_operaciones.jpeg)

**Nombre original:** *Información encontrada de fragmentos en el fichero de operaciones*

| Fragmento | Contenido | Válido |
|---|---|---|
| `0452d874…` | `# imagen de otro servicio`, `mongo:0.0-invalid`, comando `sleep` | No |
| `2a6487ab…` | `# fragmento 2a6487ab…`: `image: mongo:8.0`, `pull_policy: never`, `restart: "no"`, `command: ["mongod","--auth","--bind_ip_all","--wiredTigerCacheSizeGB","0.25"]`, `mem_limit: 1100m` | **Sí** |
| `ea40165d…` | `# servicio auxiliar`, `mongo:0.0-invalid` | No |

### 14. Fragmentos de `/var/lib/operaciones`: volumen
![Fragmentos de volumen](artefactos/capturas_vm/14_fragmentos_var_lib.jpeg)

**Nombre original:** *Información encontrada de fragmentos en el fichero de var-lib-operaciones*

| Fragmento | Contenido | Válido |
|---|---|---|
| `0f147c90…` | `# volumen no declarado`, `mongo_data:/data/db` | No: ese volumen no existe |
| `78aba1c3…` | `# montaje a un fichero`, `/etc/hostname:/data/db` | No |
| `c8f1e9d4…` | `# fragmento c8f1e9d4…`, `/var/lib/operaciones/mongo:/data/db` | **Sí**: es donde están los datos |

**Cómo se reconoce el fragmento bueno:** en cada carpeta, el único válido tiene como comentario `# fragmento <su propio UUID>`. Los otros dos son trampas con fallas visibles.

---

## 3. Recuperar el servicio de MongoDB

### 15. El `docker-compose.yml` roto
![Compose roto](artefactos/capturas_vm/15_compose_roto.jpeg)

**Nombre original:** *El archivo de configuración del docker está roto, se muestran cuáles son los fragmentos a recuperar*

- **Qué muestra:** el archivo tiene `name: operaciones` y un servicio `mongo` cuyo contenido son tres marcadores, `{{2a6487ab…}}`, `{{c8f1e9d4…}}` y `{{97bd6a20…}}`. Entre ellos hay líneas basura: `prueba temporal 1/2/3 pendiente de borrar` y `fin de prueba 7F1`.
- **Interpretación:** cada marcador corresponde a uno de los tres fragmentos válidos, uno de cada carpeta. Las líneas de prueba hay que borrarlas.

### 16. Rearmar el archivo
![Compose reconstruido](artefactos/capturas_vm/16_compose_reconstruido.jpeg)

**Nombre original:** *Configurar el docker reemplazando los fragmentos, utilizando CAT*

- **Qué muestra:** se reescribe el archivo con `cat << 'EOF' > /opt/soporte/.config/docker-compose.yml`. Contiene la imagen `mongo:8.0`, el comando con `--auth`, el límite de memoria, el volumen `/var/lib/operaciones/mongo:/data/db` y el puerto `127.0.0.1:27017:27017`.
- **Detalle:** el comando `cat << 'EOF' > …` aparece dos veces. Al pegar, la segunda copia quedó escrita como primera línea del archivo.

### 17. Corregir la primera línea
![Quitar la primera línea](artefactos/capturas_vm/17_compose_quitar_primera_linea.jpeg)

**Nombre original:** *arreglar la primera línea del archivo docker-compose*

- **Qué muestra:** `sed -i '1d' …` borra la línea sobrante y `cat` confirma que el archivo quedó correcto.

### 18. Levantar MongoDB
![docker compose up](artefactos/capturas_vm/18_docker_compose_up.jpeg)

**Nombre original:** *Levantar el docker de la base de datos*

- **Qué muestra:** `docker compose up -d` crea la red `operaciones_default` y el contenedor `operaciones-mongo-1`. `docker compose ps` lo muestra con estado **Up**, imagen `mongo:8.0` y puerto `127.0.0.1:27017->27017/tcp`.
- **Interpretación:** el servicio quedó recuperado. `pirrez` puede usar Docker porque pertenece al grupo `docker`, aunque no tenga `sudo`.

---

## 4. Explorar la base

### 19. Bases y colecciones
![Colecciones](artefactos/capturas_vm/19_mongo_colecciones.jpeg)

**Nombre original:** *ver las tablas (colecciones) de la Db (operaciones)*

- **Qué muestra:** en `mongosh`, `show dbs` lista `operaciones` (1,88 GiB). `use operaciones` y `show collections` muestran **6 colecciones**: `accreditations`, `events`, `seats`, `sectors`, `traffic` y `users`.

### 20. Estructura de las colecciones (1 de 2)
![Estructura 1](artefactos/capturas_vm/20_estructura_colecciones_1.jpeg)

**Nombre original:** *Estructuras de las Colecciones 1*

- **Qué muestra:** un documento de ejemplo (`findOne()`) de tres colecciones:
  - **`accreditations`:** `user_ref`, `event_ref` y `status: 'REVOKED'`.
  - **`events`:** `FIRST_TEAM_HOME`, `FINISHED`, `RECINTO_01`, de 20:00 a 22:00 del 24-10-2026, con las fechas como `ISODate`.
  - **`seats`:** `seat_ref`, `sector_ref`, `row`, `number` y `status: 'OCCUPIED'`.
- **Dato de interés:** la acreditación de ejemplo es del usuario `924646c9…` (Sabela Lastra), con estado `REVOKED` para el partido del 24-10. Ese usuario está entre los 24 culpables del resultado final.

### 21. Estructura de las colecciones (2 de 2)
![Estructura 2](artefactos/capturas_vm/21_estructura_colecciones_2.jpeg)

**Nombre original:** *Estructuras de las Colecciones_2*

- **Qué muestra:**
  - **`sectors`:** sector `101`, nivel 100, zona `GENERAL`, `enabled: true`, `ap_ref` y `RECINTO_01`.
  - **`traffic`:** `record_ref`, `seat_ref`, `user_ref`, `ap_ref`, `event_ref`, `minute` (`ISODate`), `duration_seconds: 60`, y `upload_bytes` y `download_bytes` como `Long`.
  - **`users`:** `SUBSCRIBER`, `ACTIVE` y nombre, con un `seat_history` embebido que tiene asiento, `effective_at`, `recorded_at`, `seq` y `status`.
- **Interpretación:** aquí aparecen los formatos de MongoDB (`ObjectId`, `ISODate`, `Long`). Por eso el cargador en DuckDB tuvo que normalizarlos, como se explica en la sección 2 de [ANALISIS_PASO_A_PASO.md](ANALISIS_PASO_A_PASO.md).

### 22. Cantidad de registros
![Conteos](artefactos/capturas_vm/22_conteo_registros.jpeg)

**Nombre original:** *Ver la cantidad de registros de cada una de las colecciones, desde aquí se empieza a ver cómo analizar y filtrar los datos*

- **Qué muestra:** conteos de `users` 25 000, `traffic` 7 200 000, `sectors` 516, `seats` 26 000, `events` 13 y `accreditations` 150.
- **Detalle útil:** un error de tipeo, `db.accredutations.count()`, devuelve **0** sin dar error. MongoDB no avisa cuando una colección no existe, así que un nombre mal escrito puede parecer una colección vacía.

### 23. `traffic` no cabe en la consola
![traffic en consola](artefactos/capturas_vm/23_traffic_en_consola.jpeg)

**Nombre original:** *La razón por la que se exportan es porque los registros son demasiados y se cortan en la consola*

- **Qué muestra:** una tabla de `traffic` en `mongosh`. Las columnas se cortan y se mezclan, y no se puede leer.
- **Interpretación:** con 7,2 millones de registros no se puede analizar desde la consola. Esta es la razón para exportar todo y analizarlo fuera de la VM con DuckDB.

---

## 5. Exportar y descargar

### 24. Exportar los catálogos
![Exportación](artefactos/capturas_vm/24_exportar_colecciones.jpeg)

**Nombre original:** *Se busca exportar los registros de cada una de las colecciones*

- **Qué muestra:** se crea `~/export_mongo` y un ciclo `for` ejecuta `docker compose exec -T mongo mongoexport -u lector … -c "$col"` para `events`, `accreditations`, `sectors`, `users` y `seats`. Las horas del registro van de 19:37:10 a 19:37:20 UTC del 06-12-2026, con 13, 150, 516, 25 000 y 26 000 documentos exportados.
- **Por qué así:** `mongoexport` saca un documento JSON por línea en el formato de MongoDB, que conserva los tipos (`$oid`, `$date`). `-T` evita que Docker pida una terminal interactiva.

### 25. Exportar `traffic` comprimido
![Exportación de traffic](artefactos/capturas_vm/25_exportar_traffic_gz.jpeg)

**Nombre original:** *Los registros de traffic son demasiados, se comprime el archivo, y luego se exportan*

- **Qué muestra:** la exportación de `traffic` termina a las 19:57:00 UTC con 7 200 000 registros, unos 20 minutos. El `ls -la` de `export_mongo` muestra:

| Archivo | Tamaño en la VM | Tamaño local | ¿Coincide? |
|---|---:|---:|:---:|
| `accreditations.json` | 24 334 | 24 334 | Sí |
| `events.json` | 3 246 | 3 246 | Sí |
| `sectors.json` | 118 384 | 118 384 | Sí |
| `seats.json` | 4 878 890 | 4 878 890 | Sí |
| `users.json` | 11 078 688 | 11 078 688 | Sí |
| `traffic.json.gz` | 797 105 375 (760 MB comprimido) | 2 929 110 993 (`traffic.json` descomprimido) | Sí: 7 200 000 líneas |

- **Interpretación:** los archivos analizados en `jsons/` de la versión completa son, **byte a byte**, los exportados de la VM. En esta versión no se incluyen. Comprimir `traffic` reduce casi a la cuarta parte lo que hay que transferir.

### 26. Intento de descarga por SFTP: contraseña rechazada
![Intento SFTP](artefactos/capturas_vm/26_intento_sftp_2222.jpeg)

**Nombre original:** *Esto es un intento de agregar el puerto 2222 al ssh para conectar por SFTP y descargar los archivos*

- **Qué muestra:**
  - `grep PasswordAuthentication` encuentra la opción comentada en `/etc/ssh/sshd_config`.
  - `ssh pirrez@localhost` falla en el puerto 22 (*Connection refused*), porque el SSH del sistema está apagado.
  - `ssh -p 2222 pirrez@localhost` llega al servidor de la captura 06, pero rechaza la contraseña tres veces.

### 27. Configuración del SSH del sistema
![Configuración de sshd](artefactos/capturas_vm/27_config_sshd.jpeg)

**Nombre original:** *Configuración activa, tiene servidor ssh*

- **Qué muestra:** las líneas activas de `sshd_config`: `Include sshd_config.d/*.conf`, `KbdInteractiveAuthentication no`, `UsePAM yes`, `X11Forwarding yes`, `PrintMotd no`, `AcceptEnv LANG LC_*` y `Subsystem sftp /usr/lib/openssh/sftp-server`.

### 28. Por qué se cierra la conexión
![Conexión cerrada](artefactos/capturas_vm/28_sftp_conexion_cerrada.jpeg)

**Nombre original:** *se ve que el puerto es válido, pero se cierra el acceso por alguna razón, no se sabe el porqué, probablemente por el Ev, pero se carece de accesos de superusuario para ello*

- **Qué muestra:** el mismo intento por el puerto 2222 (contraseña rechazada y *Connection closed by ::1 port 2222*) junto a la configuración de la captura 27.
- **Explicación técnica** (la captura la deja como duda):
  - **Contraseña.** El `sshd` de la captura 06 corre como `pirrez`. Un proceso sin permisos de administrador no puede leer `/etc/shadow` ni usar PAM, así que no puede verificar contraseñas. Solo acepta la llave pública, que es como entra desde Windows.
  - **SFTP.** Ese servidor se lanzó con `-f /dev/null`, así que **no lee** la línea `Subsystem sftp` de la captura 27. No tiene SFTP configurado y cualquier cliente SFTP (WinSCP, FileZilla, `sftp`) se desconecta.
  - **No es un problema del puerto ni del reenvío,** que funcionan como muestra la captura 07.
- **Alternativas que habrían funcionado:**
  - Relanzar el servidor con `-o "Subsystem sftp /usr/lib/openssh/sftp-server"`.
  - Usar `scp -O -P 2222 -i $HOME\.ssh\pirrez_vm` desde Windows. El modo `-O` usa el protocolo SCP clásico, que no necesita el subsistema SFTP.

### 29. Descarga por HTTP en el puerto 8000
![Descarga por HTTP](artefactos/capturas_vm/29_descarga_http_8000.jpeg)

**Nombre original:** *se inicia un segundo servidor local, haciendo tunneling al puerto 8000, y se descarga por el navegador los archivos*

- **Qué muestra:** en `~/export_mongo` se lanza `python3 -m http.server 8000`. El registro muestra peticiones desde **10.0.2.2**, que es Windows visto desde la red NAT de VirtualBox, entre las 20:43:06 y las 20:44:25 del 06-12-2026. Se descargan `accreditations.json`, `events.json`, `seats.json`, `sectors.json`, `traffic.json.gz` y `users.json` (respuesta 200). Los 404 son solo el navegador pidiendo `favicon.ico`.
- **Interpretación:** es la solución que funcionó. Para que llegara al navegador hizo falta una segunda regla de reenvío en VirtualBox para el puerto 8000.

---

## 6. Documentar

### 30. Descripción de las colecciones
![Tabla de colecciones](artefactos/capturas_vm/30_descripcion_colecciones_md.jpeg)

**Nombre original:** *Se anotan en un archivo md las descripciones de las tablas*

- **Qué muestra:** una tabla Markdown con las 6 colecciones, sus registros y sus campos principales: `sectors` 516, `events` 13, `users` 25 000, `seats` 26 000, `accreditations` 150 y `traffic` 7 200 000.
- **Interpretación:** es el punto de partida del análisis. La misma tabla, ampliada, está en la sección 1 de [ANALISIS_PASO_A_PASO.md](ANALISIS_PASO_A_PASO.md).

---

## Cronología

Hay dos relojes distintos:

| Momento | Fuente | Hora |
|---|---|---|
| Último acceso antes de la sesión SSH | Captura 07 | 06-12-2026 17:57:13 (hora de la VM) |
| Exportación de los 5 catálogos | Captura 24 | 06-12-2026 19:37:10–19:37:20 UTC |
| Fin de la exportación de `traffic` | Captura 25 | 06-12-2026 19:57:00 UTC |
| Descarga por HTTP | Captura 29 | 06-12-2026 20:43:06–20:44:25 |
| Archivos de las capturas | Fecha de modificación de cada JPEG | 07-12-2026 13:47:35–14:22:08 |

**Interpretación:** el trabajo en la VM se hizo el **6 de diciembre**. Las fechas de los archivos son del día siguiente y corresponden a cuando se recortaron y guardaron las capturas, no a cuando ocurrió cada paso. Por eso el orden de este documento sigue la lógica del proceso y lo que se ve dentro de las imágenes, no la fecha de los archivos.

---


