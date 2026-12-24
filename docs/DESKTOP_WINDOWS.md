PROGRESSIVE TRACKER v1.9.0 - APLICACION PORTABLE PARA WINDOWS

INICIAR
1. Descarga PokemonTracker-Windows-x64.zip desde el release oficial:
   https://github.com/joanjuz/NuzlockeTracker/releases/latest
2. Extrae el ZIP en una carpeta nueva. Esta edición usa un EXE independiente:
   solo necesitas PokemonTracker.exe para ejecutarla; LEEME.txt y LICENSE.txt
   son documentación. La primera apertura puede tardar más por extracción temporal.
3. Ejecuta PokemonTracker.exe con doble clic. No exige instalar Python, abrir .bat
   ni ejecutar un servidor en la consola: la ventana usa Microsoft Edge WebView2.
4. La ventana abre directamente con tu sesión guardada, sin selector de jugadores.
   Al abrir una segunda ventana del EXE, se utiliza automáticamente el otro
   perfil local existente para Soul Link. Si el mismo juego está abierto dos veces, elige cada ventana.
5. Requisitos: Windows 10/11 x64, Microsoft Edge WebView2 Runtime instalado.

SOUL LINK (DESDE v1.5.0)
- Crear sala comienza en 1/4 y admite tres invitados con el mismo enlace.
- Partida privada por defecto: cada persona controla Compartir mi partida.
- Enlazar capturas no exige compartir el equipo ni las cajas.
- Las muertes enlazadas requieren confirmación manual, nunca automática.
- Direct requiere LAN/VPN apropiada y mantener el anfitrión abierto.
- [Guía completa de Soul Link](SOUL_LINK.md).

PERFILES, PARTIDAS Y SOUL LINK
- El ZIP no incluye ROM, partidas de emulador, tokens, claves ni datos privados.
- Tus datos se guardan en %LOCALAPPDATA%\PokemonTracker\runtime (fuera del ZIP).
- Si el EXE está ubicado en dist/PokemonTracker/ dentro del repositorio antiguo,
  se copia automáticamente el directorio runtime al iniciar por primera vez.
- El primer inicio intenta detectar y copiar el runtime del proyecto antiguo,
  cuando la carpeta del repositorio es accesible desde la ubicación del EXE
  o se encuentra como NuzlockeTracker junto a la carpeta de descarga.
  Si no está junto al ejecutable, cierra la app y copia manualmente el runtime
  antiguo a %LOCALAPPDATA%\PokemonTracker\runtime antes de usarla.
  Ejemplo del origen: D:\Progra\NuzlockeTracker\runtime
- El traspaso COPIA las credenciales Soul Link, perfiles de ambos jugadores,
  configuraciones y plantillas pk3DS y el último Equipo/Cajas; no elimina
  los originales ni sobrescribe datos ya existentes.
- Si el perfil anterior ya fue creado en %LOCALAPPDATA%, el importador no lo
  reemplaza para prevenir la pérdida de progreso. Haz una copia de seguridad.
- Cada ventana tiene su propio puerto localhost (127.0.0.1). OBS usa otra
  direccion que no cambia: http://127.77.87.1:28765 en la primera ventana y
  http://127.77.87.2:28765 en la segunda.
- El emulador se busca solo; elige la ventana si el mismo juego esta abierto
  dos veces.
- Opcional: en accesos directos avanzados se admite --profile principal
  o --profile segundo-jugador, pero estos nombres no se muestran en pantalla.

NOVEDADES DE v1.9.0
- Pestana Combate con los movimientos de cada Pokemon y recuerdo de rivales.
  En pruebas en los juegos de 3DS y Switch.
- PS en vivo durante el combate en la cuarta generacion.
- Avisos de OBS personalizables, fuente Combate y editor en pestanas.
- Movimientos por nivel en la ficha y cambio automatico de etapa.

NOVEDADES DE v1.8.0
- Copias automaticas de cada partida, con restauracion.
- Actualizacion desde la aplicacion a partir de la proxima version y carpeta
  fija para los sprites personalizados.
- Fuente Avisos para OBS, resumen de la aventura en imagen y comparacion
  entre dos partidas.
- Tipos, movimientos y Pokemon salvajes leidos de tu propio .nds.

NOVEDADES DE v1.7.0
- Juegos de DS (DeSmuME), Espada/Escudo y Diamante Brillante/Perla Reluciente
  (Ryujinx). Estado de cada uno en COMPATIBILIDAD_DS_SWITCH.md.
- Enlaces de OBS fijos y emulador automatico. Al actualizar, copia los enlaces
  del editor en OBS una ultima vez.

NOVEDADES DE v1.6.0
- Vista de cajas por tarjetas, BST y estadisticas base con referencia local.
- Equipo virtual de hasta seis Pokemon con analisis defensivo/ofensivo,
  comparacion, seleccion guiada y guardado por partida.
- Recuadros OBS de geometria estable con borde opcional por perfil.
- Cementerio con disposicion horizontal, vertical, cuadricula y personalizada.
- Al actualizar desde v1.5.0, cierra todas las ventanas y respalda
  %LOCALAPPDATA%\PokemonTracker\runtime. Instala en una carpeta nueva.
- TRACKER_PREVIEW.json pertenecia solo a la carpeta de pruebas aislada;
  no se distribuye en el paquete estable.

DISTRIBUCION LIMPIA
- La distribución ahora incluye un único PokemonTracker.exe, sin carpeta _internal.
- El ejecutable autoextrae sus dependencias temporalmente; así las DLL no
  conservan individualmente el bloqueo de archivos descargados de Internet.
- El paquete excluye .bat, tests, scripts de diagnóstico, Git y la fuente del Worker.
- El repositorio conserva los .bat temporalmente como alternativa para depuración;
  no los borres todavía hasta verificar que la versión de escritorio funciona.
- Para actualizar, usa el botón Actualizar del aviso de versión nueva o extrae
  la versión nueva en otra carpeta. Los datos guardados
  en %LOCALAPPDATA% no se reemplazan.

SOLUCIONAR PROBLEMAS
- Instala o repara Microsoft Edge WebView2 Runtime si aparece un error de ventana.
- Si no abre, revisa %LOCALAPPDATA%\PokemonTracker\desktop-error.log.
- El test de compilación ahora carga Python.NET/WinForms y comprueba el servidor,
  por lo que detecta el error Python.Runtime.Loader.Initialize antes de publicar.
- Windows SmartScreen puede avisar si la compilación no tiene firma digital válida. Comprueba la procedencia del artefacto y no desactives
  protecciones del sistema sin verificarlo. La firma opcional del EXE está
  preparada en `tools/build_windows.ps1`; ver `docs/FIRMA_CODIGO.md`.
- No borres el runtime antiguo hasta confirmar que el nuevo inicia y sincroniza.

La compatibilidad mantiene los límites por juego y emulador documentados en README.
Las pruebas automáticas del paquete no acreditan validaciones jugables adicionales.

LAYOUT PARA OBS
- Al abrir, se crea la carpeta layout junto al ejecutable, cuando es posible
  escribir allí; de lo contrario se usa %LOCALAPPDATA%\PokemonTracker\layout.
- Dentro aparecen seis archivos con nombres fijos: pokemon_1.png ... pokemon_6.png.
- Los sprites se actualizan al cambiar el equipo. Las posiciones vacías usan
  un PNG transparente 96x96. Los sprites se descargan de PokéAPI y se cachean
  después de la primera lectura. La conexión perdida conserva el último equipo.
- Para dos ventanas, los sprites del segundo perfil van a layout\perfil_2\.
- OBS puede cargar cada PNG por su ruta como Fuente de imagen. Según la versión
  de OBS, puede ser necesario refrescar la fuente para que relea el archivo.

SPRITES PERSONALIZADOS (LAYOUT PARA OBS)
- Coloca los PNG en esta carpeta, que no cambia al actualizar:
  %LOCALAPPDATA%\PokemonTracker\sprites_personalizados
- Los que tengas en 'sprites_personalizados' junto al ejecutable se copian
  alli una vez al abrir el programa. Los originales no se borran.
- El nombre debe ser el número de la especie en la Pokédex nacional, con
  extensión .png: 25.png (Pikachu), 94.png (Gengar), 448.png (Lucario).
- Formas de Alola: usa 37-alola.png (Vulpix), 38-alola.png (Ninetales),
  50-alola.png (Diglett). También acepta el ID específico del sprite
  como 10103.png si no existe 37-alola.png.
- Recomendado PNG con transparencia, hasta 512x512 y 500 KB por sprite.
- Prioridad: personalizado -> sprite habitual en caché/paquete -> PokeAPI.
  No es necesario personalizar todos los Pokémon.
- Cuando un Pokémon se registra como muerto (automática o manualmente),
  el PNG de layout pasa a escala de grises, manteniendo su transparencia.
  «Revivir» restaura el color del sprite. Los originales no se alteran.
- Las imágenes personalizadas se recargan automáticamente sin reiniciar.
  Esta mejora afecta al layout de seis PNG; no reemplaza las imágenes de
  la interfaz principal del tracker.

AZAHAR: ACCESO DENEGADO
- Si aparece WinError 5, Windows rechazó OpenProcess para leer RAM.
  Inicia Azahar y Pokémon Tracker con los mismos permisos habituales,
  sin elevar solo Azahar. Verifica el PID si hay varios emuladores.
- No intentamos saltarnos los controles de permisos ni forzar acceso.
  Aunque se resuelva el permiso, el mapa RAM de Azahar sigue pendiente
  de validación real para Ultra Sol/Luna.

DIAGNOSTICOS
- En Azahar/Citra el lector intenta búsqueda dinámica para Ultra Sol y Ultra Luna.
- El botón «Guardar diagnóstico» guarda directamente un .json en
  %LOCALAPPDATA%\\PokemonTracker\\runtime\\diagnosticos, sin depender de
  descargas del navegador. En el segundo perfil se usa su carpeta de runtime.
- El estado de PS en batalla puede reflejar el cambio antes de que termine
  la animación del juego; no se añade retraso artificial.

ANIMACIONES EN EL LAYOUT (GIF)
- Se admiten sprites personalizados animados .gif además de .png:
  sprites_personalizados\\25.gif, 94.gif, 448.gif, 37-alola.gif, etc.
- Se usa el ID de la Pokédex Nacional. Para Alola se acepta 37-alola.gif
  o el ID propio del sprite (10103.gif). El formato de nombres .png anterior
  no cambia. Si están los dos, el GIF animado tiene prioridad.
- El layout genera simultáneamente seis PNG (pokemon_1.png ...
  pokemon_6.png) y seis GIF (pokemon_1.gif ... pokemon_6.gif).
- Con OBS, añade cada pokemon_N.gif como **Fuente de imagen** si quieres
  movimiento; los pokemon_N.png siguen siendo compatibles con overlays
  estáticos y muestran el primer fotograma del GIF.
- Si un Pokémon no tiene GIF personalizado se genera un GIF estático con su
  imagen predeterminada para mantener siempre las mismas rutas en OBS.
- La muerte convierte todos los fotogramas de la animación a escala de grises;
  Revivir devuelve todos los colores. Los archivos personalizados nunca se
  modifican. Los GIF de salida siempre se repiten en bucle.
- Límites de seguridad: máximo 5 MB por GIF, 512x512, 120 fotogramas
  y 12 millones de píxeles acumulados; los GIF dañados se ignoran y
  se usa la imagen PNG u oficial correspondiente.
- GIF solo tiene transparencia binaria; los PNG conservan niveles de alpha
  completos. En OBS, la recarga de GIF al cambiar de equipo puede variar
  según la versión; si no se refresca, recarga la fuente una vez.
- No se necesita conexión a Internet para usar los sprites personalizados.

GUARDAR SESIÓN Y DIAGNÓSTICO (VENTANA NATIVA)
- Menú ··· → Guardar sesión… abre el selector de archivos de Windows.
  Puedes elegir la carpeta y el nombre del archivo JSON exportado.
  Incluye equipo, cajas, progreso, contador de muertes y juego.
  No incluye tokens de Soul Link, claves ni datos privados del Worker.
- Pestaña Conexión → Guardar diagnóstico… abre el mismo selector de Windows.
  Exporta juego, estado de conexión, detalles de detección de RAM y las
  últimas 200 líneas del registro de diagnóstico de esta sesión.
  No exporta los datos del equipo ni las cajas.
- Registro de diagnóstico: `%LOCALAPPDATA%\PokemonTracker\logs\principal.log`
  (o `segundo-jugador.log` en la segunda ventana). Anota conexiones,
  desconexiones, muertes registradas o retiradas, avisos de guardado, errores
  de sprites OBS y fallos de Soul Link (solo el tipo de error). Rota a 512 KB
  y guarda como máximo 4 archivos. Los tokens, invitaciones y claves se
  sustituyen por «[oculto]» antes de escribirse; nunca se envía a Internet.
- Cancelar el diálogo no genera archivos ni cambia la sesión.
- La sincronización, la configuración y los datos del tracker continúan
  guardándose automáticamente en AppData. Exportar es una copia opcional,
  no reemplaza los guardados internos.
- Los diálogos de Guardar como necesitan ejecutarse desde PokemonTracker.exe
  mediante la interfaz nativa WebView2; el servidor web de respaldo no
  muestra diálogos nativos del sistema.
- El icono que se ve en la aplicación se sirve como /app-icon.png desde
  el propio servidor local empaquetado; no necesita Internet.
