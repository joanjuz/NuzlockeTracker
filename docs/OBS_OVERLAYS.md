# Overlay para OBS — Pokémon Tracker

Pokémon Tracker hospeda las fuentes de navegador en un servidor local 127.0.0.1, activo mientras el programa está abierto. No se suben partidas a Cloudflare ni se requiere otro programa.

## Instalar en OBS

En Pokémon Tracker abre **OBS**, utiliza los botones **Copiar** y pega cada URL como **Fuente de navegador**. La dirección es **fija**: `http://127.77.87.1:28765` en la primera ventana y `http://127.77.87.2:28765` en la segunda. No depende del puerto que use la aplicación ni de la partida elegida, así que cada fuente se pega una sola vez.

**Si vienes de una versión anterior**, sustituye una vez los enlaces `127.0.0.1:8765` por los nuevos; los antiguos siguen funcionando mientras ese puerto esté libre. Si otro programa ocupara la dirección fija, el editor lo avisa y el tracker la recupera en cuanto quede libre, sin cambiar los enlaces.

| Elementos | Enlace ejemplo |
| --- | --- |
| Tres capas | http://127.77.87.1:28765/overlay?layer=all |
| Seis sprites | http://127.77.87.1:28765/overlay?layer=sprites |
| Seis motes | http://127.77.87.1:28765/overlay?layer=names |
| Seis barras | http://127.77.87.1:28765/overlay?layer=hp |
| Solo mote del Pokémon 1 | http://127.77.87.1:28765/overlay?layer=names&slot=1 |
| Solo barra del Pokémon 1 | http://127.77.87.1:28765/overlay?layer=hp&slot=1 |
| Objetos equipados | http://127.77.87.1:28765/overlay?layer=items |
| Solo objeto del Pokémon 1 | http://127.77.87.1:28765/overlay?layer=items&slot=1 |
| Cementerio | http://127.77.87.1:28765/overlay?layer=graveyard |
| Datos (nivel, tipos, shiny, sexo) | http://127.77.87.1:28765/overlay?layer=info |
| Estadísticas de la partida | http://127.77.87.1:28765/overlay?layer=stats |
| Avisos | http://127.77.87.1:28765/overlay?layer=alerts |
| Combate | http://127.77.87.1:28765/overlay?layer=battle |
| Cualquier fuente con un perfil fijo | añade `&preset=Nombre` al enlace |

Cambia el valor slot=1 por cualquier posición entre 1 y 6 para crear **18 elementos independientes** y moverlos donde quieras en OBS. También puedes utilizar solo las tres filas, o la composición completa. El fondo de las fuentes es transparente. Recomendación inicial: 960 × 180 px por fila.

## Personalización

El editor está repartido en pestañas, con la vista previa siempre encima:

| Pestaña | Contenido |
| --- | --- |
| Enlaces | Direcciones para OBS y acceso por Radmin VPN |
| Equipo | Composición, sprites propios y recuadros |
| Textos | Motes, objetos y datos |
| Vida | Barras de PS |
| Contadores | Estadísticas, muertes o vidas y cementerio |
| Avisos | Captura, muerte y cambio de etapa |
| Perfiles | Estilos guardados, copia de seguridad y restablecer |

Al tocar un ajuste, la vista previa pasa a la fuente correspondiente. El editor recuerda la última pestaña.

### Recuadros y distribución estable

Cada fuente conserva un tamaño calculado a partir del perfil, sin depender del tamaño del archivo de imagen ni de los datos que vayan llegando. El editor muestra las **dimensiones fijas para OBS** de cada enlace y una vista previa de la fuente real. Copia esos tamaños al crear la fuente de navegador; si reduces la ventana de la fuente, OBS recorta el área exterior en lugar de reorganizarla.

En **Recuadros de los recursos** puedes activar los bordes, elegir color, grosor y redondeo. Se dibujan por dentro y activarlos u ocultarlos no cambia el tamaño ni el anclaje. **Ver recuadros**, junto al selector de capa de la vista previa, muestra límites azules solo en el editor, sin incluirlos en los enlaces copiados. El marco PNG decorativo sigue siendo independiente.

El ancho se controla con **Ancho de posición**; los sprites mantienen su proporción dentro del espacio reservado. Los altos de motes, objetos y datos admiten un valor explícito o `0`, que calcula una altura fija según las opciones tipográficas del perfil. Los motes largos se truncan y los objetos reservan su espacio aunque no haya objeto equipado. Los huecos vacíos también conservan su posición; **Mostrar ranuras vacías** permite ver sus bordes.

El cementerio permite **Horizontal**, **Vertical**, **Cuadrícula** (hasta seis columnas) y **Cuadrícula personalizada**. Solo esta última habilita el número de columnas. Tiene separación propia, mantiene el orden elegido y reserva la superficie correspondiente al máximo configurado: recibir una muerte nueva o cambiar un sprite no desplaza las tarjetas anteriores. Los nombres y rutas largos se truncan dentro de su celda. Los perfiles antiguos conservan sus columnas y su separación anterior, sin bordes visibles añadidos.

Todos estos ajustes se guardan con cada perfil OBS y se incluyen en su exportación. Los enlaces existentes (`layer`, `slot=1` a `slot=6`, `preset`) siguen funcionando; cambiar deliberadamente dimensiones, distribución o tipografía sí cambia el tamaño configurado de la fuente. Los GIF, PNG, WebP y recursos HD comparten la misma caja, con fondo transparente.

La pestaña **OBS** tiene guardado automático y una vista previa de la fuente real. Permite ordenar las capas, elegir distribución en fila, columna o cuadrícula, tamaño y espacio entre Pokémon.

**Sprites:** reutiliza los GIF y PNG de la carpeta layout, junto con los sprites personalizados existentes. Cuando un Pokémon está registrado en Muertos, su sprite se muestra en escala de grises. El overlay aplica el gris directamente aunque el archivo exportado tarde en regenerarse (por ejemplo, con sprites HD animados), y lo quita al revivirlo.

**Conjuntos de sprites:** cada subcarpeta de `sprites_personalizados` es un conjunto (por ejemplo `HD/` o `Pixel/`). En «Conjunto de sprites» eliges cuál usa OBS; si a un conjunto le falta un Pokémon, se usa el de la carpeta principal y, si tampoco está, el sprite normal. Las importaciones van al conjunto elegido; escribe un nombre en «Crear conjunto al importar» para crear uno nuevo al importar.

**Iconos de objetos propios:** coloca imágenes en `sprites_personalizados/objetos/` (o en `objetos/` dentro de un conjunto) nombradas con el número del objeto, su nombre en inglés de PokeAPI o su nombre en español: `234.png`, `leftovers.png` o `restos.png`. Tienen prioridad sobre los iconos descargados y también se ven en la ventana principal. Admiten PNG, GIF y WebP animados.

**Cementerio:** fuente aparte (`layer=graveyard`) con los Pokémon caídos de la partida activa en una cuadrícula y con el sprite en gris. Puedes elegir cuántos mostrar (hasta 60), las columnas, el tamaño del sprite, el orden (recientes o antiguos primero), el título con el total y si se ven el mote, la especie, el nivel y la ruta de captura. Usa el conjunto de sprites elegido.

**Variantes shiny y hembra:** dentro de un conjunto, las subcarpetas `shiny/` y `female/` (o `Hembra/`) se usan solas cuando el Pokémon es variocolor o hembra; si falta el archivo, se usa el sprite normal del conjunto.

**Perfiles de estilo:** guarda la configuración actual con un nombre («Combate», «Exploración»…) y aplícala con un clic. Con «Fijar enlaces a este perfil», los enlaces copiados llevan `&preset=Nombre` y esa fuente de OBS usa siempre ese perfil, aunque cambies la configuración actual. Los perfiles se guardan por partida. Un perfil fija la apariencia (tamaños, colores, capas, orden del cementerio…); el conjunto de sprites y las imágenes importadas (barra, contador, marco y lápida) son comunes a todos los perfiles, porque los comparten todas las fuentes de OBS.

**Vista previa:** el editor muestra arriba la fuente elegida sobre un fondo a cuadros (para ver la transparencia) y se actualiza mientras cambias los ajustes.

**Estilo de muerte:** al morir, el sprite puede pasar a gris, ocultarse o cambiar por una lápida. Para usar tu propia lápida, coloca `lapida.png` (o GIF/WebP) en `sprites_personalizados` o en el conjunto elegido. Opcionalmente, una animación de fundido o sacudida se reproduce una sola vez, en el momento de la muerte.

**Marco por hueco:** importa un PNG transparente que se dibuja detrás de cada sprite del equipo.

**Datos del Pokémon:** capa `layer=info` con nivel, tipos (con su color), estrella si es variocolor y símbolo de sexo; cada dato se puede ocultar. También puede ir dentro de la composición.

**Estadísticas de la partida:** capa `layer=stats` con capturas, muertes, Pokémon vivos en el equipo y rutas perdidas, en fila o en columna.

**Copia de seguridad:** «Exportar ajustes» guarda en un archivo la configuración, los perfiles, los PNG importados y las fuentes; «Importar ajustes» la restaura en otra partida u otro equipo. Si el conjunto de sprites o la fuente no existen en el destino, se usa la carpeta principal y la fuente del sistema. Si las fuentes o imágenes son muy grandes, la exportación omite las que no caben (hasta unos 40 MB) y lo avisa.

**Motes:** Oxanium, Arial, Segoe UI, Verdana, Georgia, monospace, o cualquier fuente que importe el usuario en formato TTF, OTF, WOFF o WOFF2 (hasta 3 MB). Se personalizan tamaño, color, contorno, grosor y ancho de posición.

**Objetos:** muestra el objeto que lleva cada Pokémon en ese momento (Restos, Cinta Elección…); se vacía cuando lo consume o se lo quitas. Se usa como fuente aparte con `layer=items` o dentro de la composición, debajo de los motes, activando «Incluir objetos en composición». Tamaño y color configurables. «Mostrar objeto como» permite elegir **nombre, icono o icono y nombre**; el icono va encima del nombre y su tamaño es ajustable. Los iconos son los sprites de objetos de PokeAPI: se descargan una vez y quedan en la caché local de sprites; si un icono no existe o no hay conexión, se muestra el nombre. Las configuraciones guardadas antes de estas opciones siguen igual (solo nombre).

**PS:** barra configurable con tres colores por umbral, estilos sólido/degradado/franjas, alto, borde y redondeo, relleno invertido, brillo, etiquetas (valor, porcentaje, ambos o ninguno), color y tamaño del texto. Se actualiza desde la lectura del juego, incluidos PS de combate. Puedes **importar dos PNG transparentes** (marco y relleno, hasta 2 MB cada uno) y activar cada uno por separado. El relleno PNG se recorta sin deformar la imagen a medida que cambia el porcentaje. Los PNG importados se guardan en `runtime/obs-hp-images/`. Usa imágenes con centro transparente para el marco.

## Combate

La capa `layer=battle` muestra al Pokémon del rival con su nivel, sus tipos, su barra de PS y los movimientos que ya ha usado. Fuera de combate queda vacía y transparente.

En la pestaña **Combate** del editor puedes quitar cada dato, cambiar el tamaño y mostrar también tu Pokémon. De los dos se enseñan solo los movimientos ya usados, para no dar pistas en directo. En los combates dobles, los dos Pokémon de cada lado comparten el mismo espacio a la mitad de tamaño.

Funciona en los mismos juegos que la [pestaña Combate](COMBATE.md#juegos).

## Avisos

La capa `layer=alerts` muestra un aviso al capturar un Pokémon, perderlo o cambiar de etapa, de uno en uno y durante los segundos que elijas (6 por defecto). Entre avisos queda vacía y transparente.

En el editor, elige qué aviso quieres personalizar (captura, muerte o cambio de etapa). Cada uno tiene sus ajustes:

- **Formato:** tarjeta o Pokémon en grande, con el texto debajo, encima o sobre la imagen.
- **Imagen:** el Pokémon, una imagen tuya (PNG, GIF o WebP), el Pokémon con tu imagen de fondo, o ninguna.
- **Textos:** título y dos líneas. Puedes usar `{mote}`, `{especie}`, `{nivel}`, `{ruta}`, `{nombre}` y `{detalle}`; en las etapas, `{etapa}` y `{limite}`.
- **Animaciones:** entrada, salida y efecto de la imagen, con su velocidad. En Muerte, «Usar el ejemplo «Muerto»» pone el Pokémon en grande y lo pasa de color a blanco y negro.
- **Aspecto:** color del título, fondo y su opacidad (0 lo quita), posición y duración.
- **Sonido:** un MP3, OGG o WAV de hasta 4 MB, con su volumen.

La fuente, el color del texto y el contorno son comunes a los tres. «Probar aviso» lo muestra una vez en la vista previa y en las fuentes abiertas en OBS, sin tocar la partida. En la prueba de Muerte sale el último Pokémon caído; si no hay ninguno, uno del equipo, y sin partida, un Gengar de ejemplo.

- Al cambiar el formato o el tamaño, las medidas de la fuente cambian: ajusta el ancho y el alto en OBS a los que indica el editor.
- El sonido sale por el audio del escritorio. Para tenerlo en el mezclador, activa «Controlar audio mediante OBS» en la fuente de navegador. Si tienes la fuente repetida, sonará en cada una.
- Los perfiles de estilo guardan los ajustes; la imagen y el sonido de cada aviso son comunes a todos los perfiles.
- Con las animaciones de Windows desactivadas solo se ven los fundidos y el paso a blanco y negro.

- Es una fuente independiente: no aparece en la composición ni en las demás.
- Solo avisa de lo que ocurre con la fuente abierta. Al abrir OBS o conectar una partida empezada no repite lo anterior.
- Una captura guardada en una caja aparece cuando el Tracker vuelve a leer esa caja.

## Privacidad, persistencia y compatibilidad

El editor y toda la API privada del tracker **solo escuchan en localhost**. El acceso remoto opcional abre un segundo servidor de **solo lectura** en la IPv4 exacta que indiques. Publica exclusivamente especie, mote, objeto equipado, nivel, tipos, si es variocolor, sexo, estadísticas de la partida (capturas, muertes, vivos y rutas perdidas), los datos visibles del cementerio (mote, especie, nivel y ruta de los caídos), vida actual/máxima, porcentaje, estado de muerte y si la lectura está desactualizada. No expone cajas, ROM, PID ni tokens Soul Link.

Las opciones del editor se guardan por perfil bajo AppData/PokemonTracker/runtime/obs-overlay.json, y las tipografías bajo runtime/obs-fonts. Estos archivos no se distribuyen en el ejecutable.

Por defecto OBS debe estar en la **misma computadora**; una URL con 127.0.0.1 no funcionará desde otro equipo.

### Compartir el overlay por Radmin VPN

1. En la computadora que ejecuta Pokémon Tracker, abre Radmin VPN y localiza **su propia IP IPv4** (ejemplo: `26.10.20.30`). **No escribas la IP del compañero**.
2. En la pestaña OBS, introdúcela en **Mi dirección IPv4 de Radmin VPN** y pulsa **Activar / actualizar IP**.
3. En **Usar enlaces de**, escoge **Compartir por Radmin VPN**. Los botones **Copiar** mostrarán las URL reales, por ejemplo: `http://26.10.20.30:8767/overlay?layer=hp`. El puerto elegido se conserva para las siguientes sesiones; el segundo perfil prefiere 8768.
4. El compañero, conectado a **la misma red Radmin VPN**, agrega esa dirección como **Fuente de navegador** en OBS. Si no conecta, comprueba que Windows Firewall permita conexiones entrantes privadas de `PokemonTracker.exe` en ese puerto y que la VPN siga activa.
5. Para cambiar la IP, escribe la nueva dirección y pulsa **Activar / actualizar IP**. Después copia los enlaces nuevos. Para cortar el acceso pulsa **Desactivar**. Mientras no lo desactives, al reiniciar se vuelve a abrir en **la misma IP y puerto**, y espera si la VPN aún no está conectada.

**Seguridad:** solo se comparte la vista OBS: sprites, motes, porcentajes/PS y ajustes de presentación. No se exponen `/api/session`, cajas, contraseñas, tokens Soul Link, comandos, ni la interfaz de edición. Otros participantes con acceso a esa VPN y a la dirección podrían visualizar el overlay. No expongas este puerto al Internet público ni configures `0.0.0.0`. El tracker debe permanecer abierto. Los PS pueden aparecer antes de las animaciones del emulador. Los sprites GIF pueden requerir refresco según la versión de OBS. ORAS y X/Y siguen fuera del alcance de esta fase.
