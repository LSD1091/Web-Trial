# Trial: Aragón y España

Datos de calendario y clasificaciones de trial en moto, moderno y de clásicas, tomados de la FARAM y la RFME.
Fases 2 y 3: datos, importadores y web (`index.html`). La actualización diaria, el modo sin conexión y la publicación llegarán en la fase 4.

> Web no oficial. Pendiente de autorización de la RFME y la FARAM.

## Carpetas

| Carpeta | Contenido | ¿Se edita a mano? |
|---|---|---|
| `config/` | Campeonatos, fuentes y lugares | Sí, al añadir campeonatos o sedes |
| `manual/` | Correcciones, alias, retiradas y cargas a mano | **Sí** |
| `datos/` | Lo importado, tal como se publica | No: se sobrescribe |
| `publicado/` | JSON que leerá la web, con lo manual ya aplicado | No |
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
- Si confirmas que dos nombres son la misma persona, añádelos a `manual/alias_pilotos.csv`.
- Para retirar a alguien, añade su huella a `manual/ocultos.csv` y ejecuta el importador con `--completo`:

      python -c "from importadores.texto import *; print(huella_piloto(slug('NOMBRE APELLIDOS')))"

  El nombre desaparece de los archivos actuales, pero sigue en el historial de git hasta que se reescriba.
- No se guardan licencias, teléfonos, correos ni listas de inscritos.

## Añadir una comunidad

Añade el ámbito, la fuente y el campeonato en `config/fuentes.json`. Si su web usa Podium, sirve el lector de calendario existente;
si no, hace falta un importador nuevo con las mismas funciones que `importadores/faram.py`.

## Créditos

Coordenadas aproximadas de los municipios: GeoNames (CC BY 4.0). Mapa: Leaflet (BSD-2) y OpenStreetMap (ODbL). Letra: Barlow (OFL).
