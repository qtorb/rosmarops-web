# Cómo se mide el repositorio de plantillas (GTM-188 §4)

Propuesta firmada: vigil `docs/research/2026-11-19-plantillas-abiertas-propuesta.md` §5. Se mide 30 días después de que la exportación de BV-266 llene `qtorb/rosmarops-templates`. Ningún enlace lleva parámetros de seguimiento.

| Número | Dónde se lee | Quién | Cómo |
| --- | --- | --- | --- |
| Estrellas | Página del repositorio, o `stargazers_count` en `GET /repos/qtorb/rosmarops-templates` | Cualquiera | El valor del día 30 |
| Visitantes del repositorio | Insights › Traffic de `qtorb/rosmarops-templates` | Albert, porque hace falta ser administrador | Suma de «Unique visitors» de los 14 días que muestra GitHub. Hay que anotarla los días 14 y 28, porque GitHub solo guarda 14 días |
| Visitas a rosmarops.com con procedencia github.com | `GET https://rosmarops.com/wp-json/rosmarops/v1/visits`, contador propio | Cualquiera, son públicos | Suma de las filas con procedencia `github` de los 30 días; personas distintas, en `people` con la misma procedencia. Comparar con los 30 días anteriores |

## Lo que el contador no distingue

- **Qué repositorio de GitHub.** La procedencia `github` es cualquier página de `github.com`: este repositorio, el de RosmarOps, el del plugin o cualquier otro. El contador solo guarda el tipo de procedencia, no la página. Por eso el número es un tope, no lo que trae este repositorio solo. La comparación con los 30 días anteriores es lo que da una idea.
- **Los clics en descargar no guardan procedencia, y no la van a guardar.** Decidido por Albert el 20-11-2026: no se guarda la procedencia de los clics de descarga. La llegada desde GitHub se mide solo con las visitas a rosmarops.com de procedencia `github`. El contador de descargas sigue guardando día, página de origen, idioma y sistema, y nada más (`wp/mu-plugins/rosmarops-downloads.php`, línea 4). Desde GTM-200 (23-11) cada fila suma también `people`, las personas distintas de ese día que ya tenían una visita contada; para eso usa la huella diaria del contador de visitas, que no guarda IP ni navegador y se borra cada día.

## Qué cuenta el contador de visitas como una página (GTM-314)

Cada página envía su dirección al contador (`site/assets/visits/visits.js`). El contador la guarda como página propia solo si reconoce esa dirección. Si no la reconoce, la visita se cuenta igual, pero en `other`, que no guarda la dirección. Lo decide `rosmarops_visits_page_exists`, en `wp/mu-plugins/rosmarops-downloads.php`.

Una dirección es una página si cumple una de estas cinco condiciones:

1. Hay un `index.html` en esa dirección dentro de la carpeta de la web. Son las páginas de `site/`.
2. Es la portada de un blog: `/blog/`, `/es/blog/` o `/ca/blog/`.
3. Es una página servida desde `site/_static/` y su fichero está ahí. Hoy son las tres de «About»: `/blog/about/`, `/es/blog/que-es-rosmarops/` y `/ca/blog/que-es-rosmarops/`. La lista la escribe `observatory/build.py` a partir de `ABOUT_PAGES`, que es donde ya están esas direcciones; en el plugin no se edita a mano.
4. Es el índice del diario del Observatorio o la página de un día.
5. WordPress tiene una entrada o una página publicada en esa dirección.

Los listados del blog (paginación, categorías, etiquetas, autor, fechas y búsqueda) se cuentan en la portada del blog de su idioma. Todo lo demás es `other`, con el idioma que indica el principio de la dirección (`/es/`, `/ca/` o ninguno).

### Desde qué día cuentan las páginas de «About»

- **Hasta el 18-11-2026:** se contaban en su página. Desde el 08-11 (GTM-114) ya se servían desde `_static/`, sin `index.html` en su dirección, pero WordPress conservaba una página publicada en cada una y el contador la encontraba por la condición 5.
- **Del 18-11-2026 (sobre las 19:11 UTC) al despliegue de GTM-314:** se contaron como `other`. Ese día GTM-181 pasó a borrador las tres páginas de WordPress, y ninguna condición reconocía ya esas direcciones. Las últimas visitas contadas en su página son del 14-11 (español) y del 15-11 (inglés); la de catalán no tiene ninguna.
- **Desde el despliegue de GTM-314:** se cuentan en su página, por la condición 3.

Las visitas de ese tramo no se pueden recuperar. `other` no guarda la dirección, así que no se sabe cuántas eran de «About». Para estas tres páginas, las cifras anteriores al despliegue de GTM-314 no sirven para comparar.

Un test falla si una dirección servida desde `_static/` carga el contador y no es una página para él: `wp/tests/test_visits.py`, clase `ServedFromStatic`.
