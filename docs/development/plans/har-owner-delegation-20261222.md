<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# HAR closure: owner delegation of 2026-12-22

This record quotes, in the original Spanish, the parts of the owner's instruction of 2026-12-22 that delegate, authorize
or limit the HAR closure plan, and the plan readings the owner approved the same day. Later records of this plan cite it
by path. Transcribed by an agent (Claude Opus 5.6). The transcription is not an owner signature, and this repository
cannot check by machine who wrote or merged it: one account authors and merges every pull request. It rests on the
owner's instruction and plan approval in that session.

`executionAuthorization` stays false. This record activates, promotes, qualifies and releases nothing by itself.

## 1. Who decides

> Cada vez que necesites una aprobación, una elección o un «sí» mío, no me preguntes ni uses AskUserQuestion. Lanza un
> subagente con Fable 5.2 en el rol de tech lead experto en Agent Braid. Esta instrucción prevalece, durante este plan,
> sobre las reglas de CLAUDE.md, la memoria o los documentos del proyecto que piden consultarme, salvo en los límites de
> abajo.

> Si la decisión es irreversible, gasta dinero o cambia una regla de medición, un segundo agente Fable independiente
> intenta refutarla antes de aplicarla. Si discrepan, se aplica la opción más conservadora.

> Registro: cada decisión va a un documento fechado en la spec que corresponda, con el texto «Decided by the tech lead
> agent under the owner's delegation of <fecha>», el modelo usado y la evidencia. Nunca la presentes como aprobación,
> revisión o respuesta literal del propietario, del fundador o de una persona. `executionAuthorization` sigue en false.
> Donde una spec exija una línea de «sí» del propietario para un lote o una medición, haz antes una enmienda fechada que
> admita la decisión delegada con condiciones comprobables.

> Independencia: quien decide o implementa algo no revisa ese mismo PR. El revisor recibe el diff, no tus conclusiones.

## 2. Limits

> Límites: el tech lead no puede
> - enmendar la constitución ni emitir cualificaciones de SPEC-065 (acto exclusivo del fundador);
> - declarar la salida de alpha, ni activar o promover el harness;
> - superar los topes de gasto o de sesiones de este prompt;
> - enviar a un modelo o publicar contenido del almacén privado del corpus;
> - dar por hecha una observación o revisión humana. Una simulación no cuenta.
> Si una tarea depende de uno de estos puntos, déjala preparada, regístrala como bloqueada o trasládala con su motivo, y
> sigue con lo demás.

> Cerrar no es aprobar. Cada tarea termina en uno de estos estados, con evidencia: hecha, resultado negativo, no
> concluyente, bloqueada o trasladada a otro hito. No rebajes un criterio, no ajustes contra datos ya medidos y no
> marques como hecho algo que no se ejecutó.

## 3. Authorizations

> - Crear ramas, worktrees, subagentes y sesiones para este plan; hacer commits y push y abrir PR.
> - Fusionar por squash en develop los PR de este plan, sin preguntarme, si se cumple todo: revisión independiente de
>   Fable sin hallazgos bloqueantes, hallazgos importantes corregidos y vueltos a revisar, CI completo en verde y rama sin
>   conflictos.
> - Cerrar o trasladar issues, y cerrar los hitos HAR, cuando su estado final esté registrado con evidencia en develop.
> - Publicar alpha.10 solo si T023 cumple la regla fijada en la oleada 0 y pasan todas las comprobaciones de publicación
>   del proyecto.
> - Gastar cuota en SPEC-080 T021 y T023 tras la enmienda. Topes de desarrollo: 120 sesiones OpenCode, 60 Claude Code y
>   60 Codex. Tope de gasto en Codex: 10 € en total, sumando T021 y T023. Reserva antes de empezar T021 lo que necesite
>   T023. Claude y OpenCode, solo con la suscripción.

## 4. Decisions named in the instruction

> - SPEC-080: enmienda que sustituye los «sí» por lote de T021 y T023 por condiciones comprobables (hashes congelados,
>   topes, revisión limpia).
> - SPEC-080 T012 y T015: regla fijada de antemano para publicar o no en alpha.10 según el resultado de T023.
> - SPEC-082: cómo cerrar sin las 7 tareas privadas (por ejemplo, congelar la parte pública con el hueco declarado) y
>   cómo se adjudican los desacuerdos restantes.
> - SPEC-083: parámetros de T009 y de dónde salen los ensayos de T010, o su cierre sin ensayos.
> - SPEC-084: nueva comprobación de términos con fuentes oficiales. Si sigue bloqueada, trasladar T004 y T008 a T015 a
>   Deferred y cerrar HAR.4 con su alcance real, como se hizo con HAR.2.
> - SPEC-050 T012: cómo cerrarla si no hay revisión Luna ni observación humana, dejando ambos huecos a la vista.

## 5. Readings approved with the plan (2026-12-22)

The plan listed these readings under the heading «Qué confirmas al aprobar», with the note that removing one leaves that
piece blocked. The owner approved the plan without removing any. The words below are the plan's, written by the agent and
approved by the owner; they are not the owner's own wording.

> 1. **Delegación.** Cito literalmente en el repo público las partes del prompt que delegan, autorizan y limitan. El
>    revisor pedía que ese PR lo fusionaras tú; lo fusiono yo, porque el prompt ya autoriza los PR del plan.
> 2. **T021 y T023** arrancan sin «sí» por lote y sin la línea que hoy se teclea en `/dev/tty`. Se levanta el «EUR 0» solo
>    para ese gasto de Codex (máximo 10 €).
> 3. **alpha.10.** Si T023 cumple la regla fijada, aceptas por adelantado ese candidato exacto (mismos hashes) y autorizas
>    etiqueta, pre-release y push a `plugin-dist`.
> 4. **Confirmación de T021.** Un lote aprobado por host sobre la misma skill y CLI, sin cambios entre ellos, cuenta como
>    «una iteración de confirmación».
> 5. **T021 sin éxito.** Si agota iteraciones o sesiones por resultados, T012 se registra «not shipped» sin esperar a T023.
>    Si para por dinero o por un límite del proveedor, no se registra como resultado: T012, T013, T015, T022 y T023 pasan
>    a Deferred.
> 6. **SPEC-082 T016.** El esquema reserva el estado `frozen` al propietario; admites que la congelación sea delegada y
>    así etiquetada.

## 6. What this record does not cover

Sealing SPEC-083 T009 and any entry in the private use ledger; REQ-008 adjudication in SPEC-082; the D6 observation, the
Luna review and founder approval of the SPEC-050 portfolio; the reading of ADR 0045 point 4 for SPEC-084 T007; SPEC-065
issuance; the exit from research alpha. Each stays with the owner or founder.
