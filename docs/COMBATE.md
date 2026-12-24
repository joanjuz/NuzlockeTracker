# Pestaña «Combate»

Muestra tu Pokémon y el del rival mientras luchan, y va apuntando los movimientos que usa cada uno.

## Cómo se registra un movimiento

El juego guarda los PP de cada Pokémon en combate. Cuando bajan, ese movimiento se ha usado. El tracker solo lee la memoria; no la modifica.

- Del rival aparecen **solo los movimientos que ya ha usado**. Los demás, su habilidad y sus PS exactos no se muestran, ni se envían a la interfaz.
- Si abres el tracker a mitad de un combate de quinta generación o de 3DS, los movimientos con PP gastados aparecen como «Usado antes de abrir el tracker».
- Al cambiar de Pokémon, el anterior pasa a «Otros Pokémon del rival» y conserva lo visto.
- La eficacia de cada movimiento usa la tabla de tipos actual y los tipos que tiene el Pokémon en ese momento. No cuenta habilidades, objetos ni clima.
- «Movimientos que el rival puede haber aprendido por nivel» es una referencia de su especie, no una lectura de lo que lleva. Un entrenador puede tener MT u otros movimientos.
- El último combate se conserva hasta que empieza otro o cierras el tracker. No se guarda en disco ni se comparte en Soul Link u OBS.

## Juegos

| Juegos | Estado |
| --- | --- |
| Platino | Probado en combates reales contra Pokémon salvajes: movimientos de ambos, PS, cambios de estadísticas y final al huir |
| Blanco 2 (Volt White 2) | Probado en combate real contra un Pokémon salvaje, con cambio de Pokémon y victoria |
| Diamante | Probado en combate real contra un Pokémon salvaje: movimientos de ambos |
| Perla, HeartGold, SoulSilver, Negro, Blanco, Negro 2 y sus hacks | Mismo método, sin probar todavía |
| Ultra Sol, Ultra Luna, X, Y, Rubí Omega, Zafiro Alfa | En pruebas. Tu lado está comprobado con una captura de Ultra Luna; la posición del rival procede de Citra-Tracker y falta confirmarla con el juego abierto |
| Espada, Escudo, Diamante Brillante, Perla Reluciente | No disponible todavía |

En los juegos de 3DS se comprueba primero que los movimientos leídos de tu equipo sean los tuyos. Si no coinciden, la pestaña no muestra nada.

## Límites

- Combates dobles: en la quinta generación y en 3DS, el segundo Pokémon del rival aparece cuando usa su primer movimiento.
- En 3DS, tu Pokémon aparece cuando usa su primer movimiento.
- Un movimiento que no gasta PP (Forcejeo, los turnos siguientes de Enfado o uno llamado por Metrónomo) no se registra.
- Rencor y otros efectos que quitan PP se cuentan como un uso más del movimiento afectado.
