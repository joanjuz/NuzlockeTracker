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
  En el resto se muestran los del equipo guardado en memoria: el juego
  puede actualizarlos al terminar, y una muerte se registraría entonces.
- **Versión del juego:** Espada/Escudo 1.3.2 y Diamante Brillante/Perla Reluciente 1.3.0;
  otra versión cambia las direcciones.
- **ROM hacks:** nombres, tipos, estadísticas base y rutas son los del juego original.
  Los tipos o estadísticas que cambie el hack no aparecen. El equipo, los motes, los
  niveles y las estadísticas del ejemplar sí son los reales.
- **Movimientos:** potencia, precisión y tipo son los de Ultra Sol/Ultra Luna, y los
  posteriores, los de la octava generación. El análisis usa la tabla de tipos actual.
- **Rutas:** lugares con Pokémon salvajes, en el orden interno del juego. En Galar se
  incluyen las zonas exteriores, las cuevas y el pueblo inicial. En Diamante Brillante y
  Perla Reluciente se añaden las cuevas del Subsuelo.
- **Soul Link:** la conexión directa admite estos juegos si todos usan la misma versión
  de la aplicación. La conexión por Cloudflare requiere actualizar el Worker.
