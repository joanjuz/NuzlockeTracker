# Pestaña «Combate»

Muestra tu Pokémon y el del rival mientras luchan, y va apuntando los movimientos que usa cada uno.

## Cómo se registra un movimiento

El juego guarda los PP de cada Pokémon en combate. Cuando bajan, ese movimiento se ha usado. El tracker solo lee la memoria; no la modifica.

- Del rival aparecen **solo los movimientos que ya ha usado**. Los demás, su habilidad y sus PS exactos no se muestran, ni se envían a la interfaz.
- Si abres el tracker a mitad de un combate de quinta generación o de 3DS, los movimientos con PP gastados aparecen como «Usado antes de abrir el tracker».
- Al cambiar de Pokémon, el anterior pasa a «Otros Pokémon del rival» y conserva lo visto.
- La eficacia de cada movimiento usa la tabla de tipos actual y los tipos que tiene el Pokémon en ese momento. No cuenta habilidades, objetos ni clima.
- «Movimientos que el rival puede haber aprendido por nivel» es una referencia de su especie, no una lectura de lo que lleva. Un entrenador puede tener MT u otros movimientos.
- El último combate se conserva hasta que empieza otro o cierras el tracker. No se comparte en Soul Link.

## Combates anteriores

Cada partida y juego recuerda los Pokémon que sacó cada rival y los movimientos que usó. Si vuelves a encontrarte con la misma especie y el mismo nivel, la pestaña muestra «Visto en un combate anterior». Es una coincidencia de especie y nivel, así que podría ser otro rival.

Se guardan los últimos 200 combates en `state<juego>-rivals.json`, junto al progreso de esa partida, y entran en las copias de seguridad. Nunca se guarda lo que el rival no enseñó.

## En OBS

La fuente «Combate» muestra al rival, sus PS y los movimientos que ya ha usado; si quieres, también tu Pokémon. [Cómo usarla](OBS_OVERLAYS.md#combate).

## Juegos

| Juegos | Estado |
| --- | --- |
| Platino | Probado en combates reales contra Pokémon salvajes: movimientos de ambos, PS del equipo en vivo hasta una derrota, cambios de estadísticas y final al huir |
| Blanco 2 (Volt White 2) | Probado en combate real contra un Pokémon salvaje, con cambio de Pokémon y victoria |
| Diamante | Probado en combate real contra un Pokémon salvaje: movimientos de ambos |
| Perla, HeartGold, SoulSilver, Negro, Blanco, Negro 2 y sus hacks | Mismo método, sin probar todavía |
| Ultra Sol, Ultra Luna, X, Y, Rubí Omega, Zafiro Alfa | En pruebas. Tu lado está comprobado con una captura de Ultra Luna; la posición del rival procede de Citra-Tracker y falta confirmarla con el juego abierto |
| Espada, Escudo, Diamante Brillante | En pruebas: nunca se ha visto en un combate real. El lector busca los movimientos de tu equipo en los datos del combate y usa esa misma posición para el rival. Si no la encuentra, no muestra nada |
| Perla Reluciente | No disponible: falta localizar el combate |

En los juegos de 3DS se comprueba primero que los movimientos leídos de tu equipo sean los tuyos. Si no coinciden, la pestaña no muestra nada.

## Límites

- Combates dobles: en la quinta generación y en 3DS, el segundo Pokémon del rival aparece cuando usa su primer movimiento.
- En 3DS y Switch, tu Pokémon aparece cuando usa su primer movimiento, salvo que solo lleves uno. En Switch ocurre lo mismo con el rival.
- En Switch no se muestran los cambios de estadísticas ni los movimientos usados antes de abrir el tracker, y para reconocer los datos hace falta que algún Pokémon del equipo tenga al menos dos movimientos. En Espada y Escudo, una forma regional del rival puede aparecer con los tipos de la forma normal.
- Un movimiento que no gasta PP (Forcejeo, los turnos siguientes de Enfado o uno llamado por Metrónomo) no se registra.
- Rencor y otros efectos que quitan PP se cuentan como un uso más del movimiento afectado.
