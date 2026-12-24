# Juegos de DS y Switch

El tracker solo **lee** la memoria del emulador en Windows. Cada Pokémon se acepta
únicamente si supera la suma de comprobación del propio juego.

| Juego | Emulador | Estado |
| --- | --- | --- |
| Blanco 2, Volt White 2 | DeSmuME 0.9.13 x64 | Probado con el juego abierto: equipo, combate y 24 cajas |
| Espada | Ryujinx 1.4.0, juego 1.3.2 | Probado con el juego abierto: equipo, combate y 32 cajas |
| Negro, Blanco, Negro 2 | DeSmuME | Sin probar en vivo; misma estructura que Blanco 2 |
| Diamante, Perla, Platino, Renegade Platinum | DeSmuME | Sin probar en vivo |
| HeartGold, SoulSilver, Sacred Gold | DeSmuME | Sin probar en vivo |
| Diamante Brillante | Ryujinx 1.4.0, juego 1.3.0 | Probado con el juego abierto: equipo, combate y 40 cajas (vacías) |
| Escudo | Ryujinx, juego 1.3.2 | Sin probar en vivo |
| Perla Reluciente | Ryujinx, juego 1.3.0 | Sin probar en vivo |

En los juegos sin probar la aplicación muestra «juego sin validar todavía». Si una
distancia no coincide, dará un error de conexión.

No están incluidos Let's Go, Leyendas: Arceus,
Escarlata/Púrpura ni Leyendas: Z-A.

## Qué debes saber

- **PS en combate:** en la quinta generación (Negro, Blanco y sus secuelas), Espada,
  Escudo y Diamante Brillante se leen del propio combate; comprobado en Volt White 2,
  Espada y Diamante Brillante, en combates individuales.
- **Pestaña «Combate»:** juegos de DS. [Estado de cada juego](COMBATE.md#juegos).
  En el resto se muestran los del equipo guardado en memoria: el juego
  puede actualizarlos al terminar, y una muerte se registraría entonces.
- **Versión del juego:** Espada/Escudo 1.3.2 y Diamante Brillante/Perla Reluciente 1.3.0;
  otra versión cambia las direcciones.
- **ROM hacks:** nombres, tipos, estadísticas base y rutas son los del juego original.
  En los de DS puedes usar los del hack con [los datos de tu ROM](#datos-de-tu-rom-nds). El equipo, los motes, los
  niveles y las estadísticas del ejemplar sí son los reales.
- **Movimientos:** potencia, precisión y tipo son los de Ultra Sol/Ultra Luna, y los
  posteriores, los de la octava generación. El análisis usa la tabla de tipos actual.
- **Rutas:** lugares con Pokémon salvajes, en el orden interno del juego. En Galar se
  incluyen las zonas exteriores, las cuevas y el pueblo inicial. En Diamante Brillante y
  Perla Reluciente se añaden las cuevas del Subsuelo.
- **Soul Link:** la conexión directa admite estos juegos si todos usan la misma versión
  de la aplicación. La conexión por Cloudflare no los admite.

## Datos de tu ROM (.nds)

1. En **Conexión**, elige tu juego de DS y abre **Datos de tu ROM (.nds)**.
2. Elige el archivo y pulsa **Leer datos de la ROM**.

La partida usa entonces los tipos, las estadísticas base, las habilidades de especie y los
movimientos de esa ROM. En **Rutas**, el botón **Salvajes** muestra qué Pokémon aparecen en
cada lugar, con sus niveles. La ficha de cada Pokémon muestra los movimientos por nivel de
esa ROM; si la importaste antes de que existieran, vuelve a leer el archivo.

- La ROM no se modifica, no se copia y no sale de tu equipo. Solo se guardan los datos
  leídos, en `rom-data.json`, dentro de la partida y de sus copias de seguridad.
- Se comprueba que la ROM sea del juego elegido. Un hack y su juego original no se
  distinguen: elige el archivo con el que juegas.
- Probado con Diamante, Platino, HeartGold, Negro, Blanco, Blanco 2, Renegade Platinum,
  Sacred Gold y Volt White 2. Perla, SoulSilver y Negro 2 están sin probar.
- No se leen los nombres, los textos, las evoluciones ni la tabla de tipos del hack, ni los
  Pokémon de regalo, fijos o de entrenadores.
