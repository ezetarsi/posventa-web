# Posventa Sebigus

El **sell-out**: cuánto vendieron *nuestros clientes* de lo que les vendimos. Si compramos 30 bultos de
un producto y vendimos los 30, parece un éxito; pero si los clientes vendieron 5, el producto no gustó
y la temporada que viene no nos compran. Esta web lo mide.

| | Preventa | Compras | Posventa |
|---|---|---|---|
| mide | cuánto vendimos de lo que compramos | cuánto comprar | cuánto vendieron los clientes de lo que les vendimos |
| columnas de la derecha | un pedido | una compra | un **cliente** |
| celdas | bultos vendidos (Odoo) | bultos a comprar | **bultos que vendió el cliente** (se relevan) |
| color | violeta | turquesa | **verde pastel**, el del formato condicional de Excel (`#C6EFCE` con letra `#006100`) |

La pantalla es la de la Preventa a propósito: misma grilla, mismas columnas en el mismo orden, las
mismas fotos.

## De dónde salen los datos

**Todo lo de partida sale de la Preventa, en sólo lectura** (el mismo truco que Compras):

- su base (`preventa.db`), abierta con `mode=ro` y `query_only`;
- su código de cuentas (`app/servicio.py`), cargado como `preventa_app`: stock, vendido y % de venta
  son los mismos números que ve Santi;
- qué se le vendió a cada cliente: las líneas de pedido **no anuladas** (`posventa/preventa.py:ventas`);
- sus fotos (`/fotos-pv/...`).

Lo que se releva vive en la base propia (`data/posventa.db`): usuarios, feedback, su historial y las
encuestas.

## La regla dura

**No se le puede cargar feedback a un producto de un cliente al que no se le vendió.** Se valida en el
servidor (`feedback.guardar`), no sólo en la pantalla: la carga individual, la masiva, el pegado desde
Excel y los links de encuesta pasan por el mismo control. Un pedido anulado no cuenta.

## Las cuentas (columnas de la planilla)

| columna | cuenta |
|---|---|
| CLIENTES | a cuántos clientes se les vendió |
| VENDIDO A CLIENTES | Σ bultos que les vendimos |
| RELEVADO | clientes con dato / clientes que lo compraron (y % de los bultos: la cobertura) |
| SELL-OUT | Σ bultos que declararon vender los clientes relevados |
| % SELL-OUT | SELL-OUT / lo que les vendimos **a esos mismos clientes relevados** |
| PUNTAJE | promedio 0–100, ponderado por lo que se le vendió a cada uno |
| SEÑAL | verde ≥ 70%, amarillo ≥ 40%, rojo; apagada si la cobertura es menor al 30% |

El % no inventa nada para los que no respondieron: por eso va al lado la cobertura. Un 100% hecho con
un solo cliente se ve apagado.

Un dato de sell-out llega en bultos o en % de lo comprado; se guarda el que vino y se calcula el otro.
El puntaje se guarda de 0 a 100 venga de la escala que venga:

| escala | valores | a 0–100 |
|---|---|---|
| ⭐ estrellas | 1 a 5 | (n − 1) × 25 |
| puntaje | 1 a 10 | (n − 1) × 100/9 |
| porcentaje | 0 a 100% | directo, y además es el % vendido (sell-out) |

## Las pantallas

- **Planilla** (Santi): tarjetas arriba, la grilla con las columnas de la Preventa y las de Posventa, y
  una columna por cliente (los relevados, todos o ninguno). Gris = no se le vendió. Clic en una celda
  para ver o cargar el dato y su historial.
- **Cargar feedback** (administrativos): se elige el cliente y aparecen sólo sus productos. Bultos o %,
  puntaje en la escala elegida y comentario. Carga masiva: un % o puntaje para toda la lista o una
  sección, y **Pegar desde Excel** (código · vendió · puntaje · comentario).
- **Encuestas**: se arma con título, escala (las tres variantes), alcance (secciones, marcas, códigos) y
  clientes. Cada cliente recibe un **link propio** (`/e/<token>`, sin usuario) con los productos del
  alcance que le vendimos, pensado para el celular. Se comparte con Copiar o WhatsApp: la app no manda
  nada sola. Vence a los N días; se puede cerrar y reabrir.
- **Usuarios** (admin).

## Quién entra

Los usuarios son de Posventa (no dependen de la Preventa). Clave con PBKDF2-SHA256, sesión en una cookie
firmada con HMAC. Si cambia la clave, las sesiones abiertas se cierran.

| rol | ve | carga y arma encuestas | usuarios |
|---|---|---|---|
| `admin` | sí | sí | sí |
| `direccion` | sí (Santi) | no | no |
| `administrativo` | sí | sí | no |

Si la base no tiene usuarios, el arranque crea el admin (`POSVENTA_ADMIN_EMAIL`) y escribe su clave
**una vez** en `posventa.log` (o usa `POSVENTA_CLAVE_ADMIN`).

## Correr y probar

```
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python dev.py                 # lee .env.local; localhost:8102
python tests/probar_posventa.py C:/preventa/app    # punta a punta contra una Preventa de prueba
```

`tools/preventa_prueba.py` arma una Preventa de prueba con el esquema de la propia Preventa.

| variable | |
|---|---|
| `POSVENTA_PREVENTA_APP` | el `app/` de la Preventa (testing `/home/sebigus-sv/preventa/app`) |
| `POSVENTA_PREVENTA_DB` | su base |
| `POSVENTA_PREVENTA_FOTOS` | sus fotos |
| `POSVENTA_DATOS` | dónde va `posventa.db` |
| `POSVENTA_SECRETO_SESION` | firma de las cookies, 32+ caracteres; generarlo EN el server |
| `POSVENTA_AMBIENTE` | `prod` sólo en producción; sin ella se ve la franja de PRUEBAS |
| `POSVENTA_PUERTO` / `POSVENTA_HOST` | 8102 |

## Testing lee la Preventa de producción

Hasta que Posventa esté en producción, la de testing lee la Preventa **de prod** (Ezequiel, 16/12/2026:
«Que esté conectada en línea hasta que tengamos posventa en producción»). La Preventa de testing no tiene
los pedidos de DICIEMBRE 26.

- `tools/espejo_prod.sh` (crontab de testing, cada 15 min) baja por ssh una copia consistente de
  `preventa.db` y el código `app/` de prod a `data/espejo/`, la verifica y la cambia de un solo `mv`. Si
  cambió el código de la Preventa, reinicia Posventa.
- La llave `~/.ssh/id_ed25519_posventa` de testing en prod sólo puede correr `deploy/espejo_servidor.py`
  (comando forzado en `authorized_keys`, `from=` la IP de testing): no da shell. Se revoca borrando esa línea.
- **Las fotos no se copian**: `POSVENTA_FOTOS_URL=https://preventa.sebigus.com.ar/fotos` y la pantalla las
  pide directo a la Preventa de prod, que ya las publica.
- En el `.env` de testing: `POSVENTA_PREVENTA_APP=…/data/espejo/app`, `POSVENTA_PREVENTA_DB=…/data/espejo/preventa.db`.

## Desplegar

```
./desplegar.sh testing    # 192.168.30.85:8102, sin preguntar
./desplegar.sh prod       # todavía no: falta el dominio posventa.sebigus.com.ar
```

Viaja el commit (`git archive`), nunca `data/`. La primera vez en testing crea el `.env` (con el secreto
generado en el server), el vigilante del crontab y el admin.

Como la Preventa y Compras, arranca con `servir.py --posventa-web`: nunca `pkill -f 'uvicorn app.main'`
en testing, que mata el catálogo.
