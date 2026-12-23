# Trial: Aragón y España

Datos de calendario y clasificaciones de trial en moto, moderno y de clásicas, tomados de la FARAM y la RFME.
La pestaña Mundial usa las webs oficiales de la FIM: trialgp.com (calendario) y results.trialgp.com (resultados).
La web se publica en https://lsd1091.github.io/Web-Trial/ y se actualiza sola.

> Web no oficial. Pendiente de autorización de la RFME y la FARAM.

## Puesta en marcha (una sola vez)

En GitHub: **Settings → Pages → Build and deployment → Source → GitHub Actions**.
Después, **Actions → Actualizar y publicar → Run workflow**.

## Qué ocurre solo

| Cuándo | Qué hace |
|---|---|
| Cada día, 04:17 UTC | Lee la FARAM y la RFME, guarda los cambios y publica la web |
| Cada día, 13:43 UTC | Lo mismo otra vez, por si la primera se retrasa o se salta |
| Lunes, 18:37 UTC | Lo mismo, releyendo también las pruebas antiguas |
| Al cambiar un archivo en GitHub | Aplica lo manual y publica, sin consultar las fuentes |
| Cuando quieras | **Actions → Actualizar y publicar → Run workflow** |

En cada lectura programada también se buscan reglamentos nuevos en las páginas de la RFME. Si aparece uno que no está en
`config/fuentes.json`, se abre una incidencia «Reglamento nuevo», una sola vez por documento.

GitHub puede retrasar las horas. No hay claves ni contraseñas que guardar.

## Si algo falla

Se reintenta a los 10 minutos. Si vuelve a fallar, se abre una incidencia en la pestaña **Issues** y GitHub te avisa
según tus preferencias de notificación. La web sigue con los últimos datos válidos, y la incidencia se cierra sola al recuperarse.

| Mensaje | Qué hacer |
|---|---|
| `HTTP Error 500`, `timed out`, `llega vacía` | La web oficial está caída o saturada. Espera al día siguiente |
| `formato inesperado`, `¿ha cambiado el formato?` | Han cambiado su web: hay que adaptar el importador. Mientras, usa `manual/` |
| `HTTP Error 403` | Han bloqueado la lectura automática. No se intenta saltar: carga los datos a mano |
| Han desaparecido categorías o muchos pilotos | Comprueba la fuente. Si el cambio es real, hay que aceptarlo borrando esa edición en `datos/` y releyendo |
| La publicación (`publicar`) falla | Revisa que Pages esté en «GitHub Actions» |

Si durante 60 días no hay cambios en el repositorio, GitHub apaga la actualización programada: se reactiva en **Actions**.

## Cada temporada

Añade el año a `temporadas` en `config/fuentes.json`. Los nombres de sedes nuevas van en `config/lugares.csv` con sus coordenadas;
sin ellas, la prueba sale sin distancia ni punto en el mapa.

## Carpetas

| Carpeta | Contenido | ¿Se edita a mano? |
|---|---|---|
| `config/` | Campeonatos, fuentes y lugares | Sí, al añadir campeonatos o sedes |
| `manual/` | Correcciones, alias, retiradas y cargas a mano | **Sí** |
| `datos/` | Lo importado, tal como se publica | No: se sobrescribe |
| `publicado/` | JSON que leerá la web, con lo manual ya aplicado | No |
| `index.html`, `sw.js`, `manifest.webmanifest` | La web, el uso sin conexión y la instalación | Solo para cambiar la web |
| `revision/` | Nombres de piloto que se parecen | Solo consultar |

## Uso

    pip install -r requirements.txt
    python -m importadores                      # actualización normal
    python -m importadores --completo           # relee también las pruebas antiguas
    python -m importadores --solo ar-trial      # un campeonato
    python -m importadores --sin-red            # aplica solo los cambios de manual/
    python -m unittest discover -s tests        # pruebas automáticas
    python herramientas/contrastar.py           # compara con los PDF oficiales (resultado en docs/contraste.md)

La RFME deja de responder si se le pregunta deprisa. Por eso hay pausas y la primera carga tarda varios minutos.
Si una fuente falla, el comando termina con error y se quedan los últimos datos válidos.

## Ver la web en tu ordenador

    python -m http.server        # y abre http://localhost:8000

La web lee `publicado/`. Leaflet (`leaflet/`) y las letras Barlow (`fuentes/`) van incluidas; solo el fondo del mapa se pide a OpenStreetMap.
Los favoritos se guardan en el navegador de cada persona. Si las actas de un campeonato llevan fotos, `actas_con_fotos` en `config/fuentes.json` evita enlazarlas.
Para instalarla en el móvil: botón «Instalar» al pie (Android) o Compartir → Añadir a pantalla de inicio (iPhone).

La previsión del tiempo la pide el navegador de cada visitante a Open-Meteo, con las coordenadas del municipio y solo desde 14 días antes.
Su uso gratuito exige que la web no tenga publicidad ni suscripciones y que se mantenga la atribución.

## Revisar las normas

- Los documentos enlazados están en `reglamentos`, dentro de `config/fuentes.json`. `campeonatos` indica en qué fichas de prueba se enlaza cada uno.
- El resumen está escrito a mano en la función `normas` de `index.html` y corresponde a los reglamentos RFME de 2026.
- Cuando la RFME publique los de 2027: añade los enlaces nuevos, revisa el resumen artículo por artículo y cambia `NORMAS_DE`. No se actualiza solo.
- «Opciones de ser campeón» usa 20 puntos para el primero, 17 para el segundo y el doble en el último día de clásicas (`PRIMERO`, `SEGUNDO` y `mangas`
  en `index.html`). Compruébalo también con cada reglamento nuevo.

## Mundial

- Va aparte: `importadores/mundial.py` y `trialgp.py`, `datos/mundial-<año>.json` y `publicado/mundial-<año>.json`. No se mezcla con los filtros, el mapa ni los pilotos de Aragón y España.
- El calendario se intenta leer cada día, pero trialgp.com a veces no contesta a los servidores de GitHub. Se conserva el último y, si pasan 30 días sin comprobarse,
  se abre una incidencia. Para comprobarlo, ejecuta en un ordenador `python -m importadores --solo mundial` y sube los cambios. Los resultados, desde que empieza una prueba hasta 30 días después; los lunes se relee todo.
- El calendario oficial solo da el país. Las sedes y su enlace se escriben en `config/mundial_sedes.csv`; si el país deja de coincidir, la sede se quita y se avisa.
- La web de resultados solo guarda la temporada en curso: cuando pase a 2027, los datos de 2026 se conservan aquí y sus enlaces a las actas dejan de mostrarse.
- Para corregir un dato, usa `mundial-2026` como `edicion` en `manual/correcciones.csv` (tablas `pruebas`, `clasificaciones` y `resultados`).
- Lectura a mano: `python -m importadores --solo mundial --completo`.
- El aviso legal de trialgp.com solo autoriza el uso personal y no comercial de sus contenidos.

## Corregir un dato

Añade una fila a `manual/correcciones.csv` (vale el formato de Excel con punto y coma):

| edicion | tabla | clave | campo | valor_importado | valor | motivo | activa |
|---|---|---|---|---|---|---|---|
| es-trial-2026 | clasificaciones | `categoria_id=tr2\|piloto_id=nombre-apellido` | puntos | 32 | 35 | Acta corregida | 1 |

`valor_importado` es lo que dice hoy la fuente. Si más adelante cambia, tu corrección se mantiene y sale un aviso.

## Cargar datos a mano

`manual/pruebas.csv`, `clasificaciones.csv`, `puntos.csv` y `resultados.csv` tienen ya las cabeceras. Indica la edición
(por ejemplo `ar-trial-2027`) y la dirección de la fuente. Si el dato llega después de forma automática, se usa el oficial y se avisa.

## Pilotos

- Solo se unen nombres idénticos, sin contar tildes ni mayúsculas. `revision/pilotos_dudosos.csv` lista los parecidos.
- Si confirmas que dos nombres son la misma persona, añádelos a `manual/alias_pilotos.csv`. Se unen al publicar: `datos/` conserva el nombre de la fuente.
- Para retirar a alguien, añade su huella a `manual/ocultos.csv` y ejecuta el importador con `--completo`:

      python -c "from importadores.texto import *; print(huella_piloto(slug('NOMBRE APELLIDOS')))"

  El nombre desaparece de los archivos actuales, pero sigue en el historial de git hasta que se reescriba.
- No se guardan licencias, teléfonos, correos ni listas de inscritos.

## Añadir una comunidad

Añade el ámbito, la fuente y el campeonato en `config/fuentes.json`. Si su web usa Podium, sirve el lector de calendario existente;
si no, hace falta un importador nuevo con las mismas funciones que `importadores/faram.py`.

## Créditos

Coordenadas aproximadas de los municipios: GeoNames (CC BY 4.0). Mapa: Leaflet (BSD-2) y OpenStreetMap (ODbL). Letra: Barlow (OFL).
