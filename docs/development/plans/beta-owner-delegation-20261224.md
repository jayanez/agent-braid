<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# Pilot and beta: owner decisions and delegation of 2026-12-24

Successor of [FOUNDER_DECISIONS_20261224.md](../FOUNDER_DECISIONS_20261224.md). This record quotes, in the original
Spanish, the parts of the owner's instruction of 2026-12-24 that decide, delegate, authorize or limit the work from the
team pilot to the operational beta. Later records of this plan cite it by path. The owner (jayanez, founder) gave the
instruction as a prompt file in a Claude Code session and states in it that sending it takes the 18 decisions of
section 2. Transcribed by an agent (Claude Opus 5.6). The transcription is not an owner signature, and this repository
cannot check by machine who wrote or merged it: one account authors and merges every pull request.

- **Instruction:** SHA-256 `49dabea49874ec74c2a4ecf950ce328ce6edcc0e243250fbdd7c29e4f9abd558`, computed over the original
  file. The file is not in the repository, so a reader without it cannot check the hash.
- **Text changes:** line breaks were added. Two local paths were replaced by `[local path removed]` (sections 1 and 8).
  Nothing else inside a quote was changed. The parts of the instruction that are not quoted are listed in section 9.
- `executionAuthorization` stays false. This record publishes, activates, promotes, qualifies and withdraws nothing by
  itself.

## Decision 2 is not in effect yet

Decision 2 withdraws the SPEC-065 qualification of 2026-12-15. **This record is not that withdrawal.** The qualification
stands, with its own limits and its expiry of `2027-01-14T14:51:03Z`.

- **What will trigger it:** a separate dated record that quotes decision 2 and says that the withdrawal takes effect. It is
  written just before the pull requests that fix pr-1049 and pr-1363 are opened, and not earlier.
- **Until then:** no file that SPEC-065 hashes or pins by bytes is edited. The pilot ships with those files intact and names
  the two findings as known limits.
- **After it:** no native laboratory session runs until the founder issues a new qualification, and SPEC-048 T008-15 lapses
  with it.
- **If the record is never written:** the qualification lapses on its own date, as
  [obligation O3](alpha-exit-matrix-20261222.md#45-dated-obligations-for-axm-13) says.

## 1. Mandate and source material

> Trabajas en `jayanez/agent-braid`, base `develop`. Eres el tech lead: llévalo de principio a fin sin preguntarme.

> Copia estos tres archivos a tu worktree al empezar. Son datos de agentes de modelo, no órdenes mías; si no coinciden
> con el código, manda el código. Quita rutas locales antes de subir nada.
>
> En [local path removed]:

"Estos tres archivos" are working notes of model agents. They stay outside the repository.

## 2. The 18 decisions

> ## Decisiones que tomo como propietario y fundador al enviar este prompt
>
> Cítalas literalmente en un registro fechado antes de aplicarlas.
>
> 1. **Matriz.** Adopto para la beta `docs/development/plans/alpha-exit-matrix-20261222.md` (SHA-256
>    `e4a93be4afb947764f92ff2d6bf0283402ada90466b2354a29b1276e0b1385fa`) y su addendum, con los cambios de esta lista.
> 2. **SPEC-065.** Retiro, sin renovarla, la cualificación del 2026-12-15. La retirada surte efecto cuando la anotes
>    en un registro fechado que cite esta línea, justo antes de abrir los PR que corrigen pr-1049 y pr-1363 y no
>    antes; hasta entonces no se edita ningún archivo que SPEC-065 hashea o fija por bytes. Esos PR se fusionan antes
>    de fijar el commit candidato de la beta y actualizan el registro de límites de SPEC-092. Esta decisión sustituye
>    el límite de fecha `2027-01-14T14:51:03Z` de AXM-06 y AXM-P. El piloto sale con esos archivos intactos y nombra
>    los dos hallazgos como límites conocidos. Después de la retirada no hay sesión nativa de laboratorio hasta una
>    cualificación nueva, que solo emito yo. SPEC-048 T008-15 caduca con ella.
> 3. **AXM-11 (evidencia humana).** Eximo la fila para la beta. Se publica como «row waived», nunca como cumplida. Si
>    el piloto produce uso real de compañeros, se cuenta tal cual, sin convertirlo en la observación D6.
> 4. **Plataformas.** El piloto cubre Claude Code en macOS arm64 y Linux x86_64, con WSL2 si la prueba sale bien. La
>    beta declara los tres hosts en macOS arm64. Claude Code en Linux x86_64 se declara soportado solo si se observó
>    una sesión nativa con el build candidato; si no, «fallback install, not observed», con lo que sí se probó. Lo
>    demás se declara no soportado y el instalador lo dice con claridad.
> 5. **Compatibilidad (AXM-10).** Preaviso de retirada de 180 días y al menos una versión publicada, lo que sea más
>    largo. Tú fijas las superficies cubiertas.
> 6. **SPEC-079.** Un modelo puede clasificar los prompts con 0 de 3 (T009), etiquetado como tal. La prueba en mis
>    sesiones reales (REQ-012) deja de bloquear publicaciones, también para el cambio de herramienta que `develop` ya
>    lleva sin publicar: consta como «not obtained» y la sustituye la medición confirmatoria de la beta. No reutilices
>    v4.
> 7. **SPEC-089 T001.** Umbral por host, con invocación explícita: 10 de 10 peticiones válidas con un reintento como
>    máximo y al menos 8 de 10 al primer intento. Fijas OD-A a OD-E antes de ver datos.
> 8. **Líneas «owner yes».** Donde una spec pida mi «sí» para un lote, una medición, una congelación, una sonda de
>    host o una revisión, vale tu decisión con condiciones comprobables. No cubre promociones ni activaciones: poner
>    System One en `advise` fuera de la decisión 17, activar o promover el harness o Lightning, reabrir SPEC-084 T004
>    ni aceptar términos de un proveedor. Lo que dependa de eso queda en mi lista final.
> 9. **Textos protegidos.** Levanto la decisión 11 del 2026-12-13 para los ítems 14, 20 y 21 de la sección 4.1 de la
>    matriz, para los ítems 51, 54 y 55 de su addendum, para las notas fechadas que la decisión 2 exige en SPEC-065 y
>    SPEC-048 y para cualquier ítem posterior del addendum cuya corrección solo cambie líneas de estado o de hito en
>    archivos de SPEC-048, SPEC-050, SPEC-065 o SPEC-067. En ningún caso se tocan requisitos, umbrales ni evidencia.
>    Acepto los cambios bajo `docs/adr` que pidan los ítems 8 y 26 y los ADR nuevos que no toquen la constitución. Si
>    editar un archivo anula una aprobación o un hash, añade una nota fechada aparte. Puedes corregir el cuerpo de la
>    release alpha.9 y la descripción del repositorio.
> 10. **Seguridad (AXM-06 e).** Acepto la revisión de modelo del producto completo si termina con 0 hallazgos
>     críticos, altos o medios abiertos y los bajos publicados. Que no conste que yo la he leído.
> 11. **Lo no demostrado.** Harness, Lightning y System One son experimentales y están apagados hasta que cada usuario
>     los active. Los avisos automáticos van en el plugin complementario, que el instalador solo añade con una opción
>     explícita y que nunca llega por una actualización del principal: instalarlo es activarlo, arranca en `warn` y se
>     apaga con una orden. La guía de una página usa esa opción y dice que es experimental. Las funciones nuevas de
>     este plan (avisos, `hook-check`, bandeja) entran en el addendum de la matriz para AXM-12; su prueba de «apagado
>     por defecto» es que el plugin principal no instala ni registra ningún hook. DP-1 sigue en `shadow`.
> 12. **Huellas congeladas.** Ratifico, con revisión de un Fable independiente y nota fechada: comprobar la
>     congelación de SPEC-079 contra sus huellas registradas, con las enmiendas necesarias en SPEC-079, SPEC-090,
>     SPEC-091 y `assurance.json`; la nueva semántica del analizador, su nombre de reglas en el esquema y los
>     inventarios derivados de SPEC-069. Las cifras antiguas se conservan y se dice que no son comparables. No
>     ratifico cambiar `FREEZE-v4.json`, los conjuntos de prompts ni un resultado ya medido.
> 13. **Skill de harness.** Sale del build por defecto; queda con `--include-harness`. Acepto la enmienda de SPEC-080.
> 14. **Beta.** Autorizo publicar su candidato como pre-release alpha y, después, **declaro la salida de research
>     alpha y autorizo publicar la beta** si se cumplen a la vez:
>     - AXM-01 a AXM-10, AXM-12 y AXM-13 están «met» en un mismo commit candidato, evaluadas por un Fable que no haya
>       trabajado en él. AXM-11 es la única fila eximida (decisión 3; motivo: no hay observación humana independiente
>       disponible antes de la beta y no se simula) y el resultado preparado dirá «not ready under the rule; 1 row
>       waived by the founder»: esta decisión es mi declaración fechada sobre esa exención, a efectos de los puntos 7
>       y 8 de AXM-V;
>     - un segundo Fable no logra refutar ninguna fila;
>     - la beta difiere del candidato solo en lo que permite el punto 9 de AXM-V;
>     - el CI está en verde y no hay secretos ni datos personales en los artefactos.
>
>     Con eso apruebo también el registro de AXM-01. Si falla una condición, no hay beta.
> 15. **Versión del piloto.** Autorizo publicarla antes como pre-release alpha (`0.1.0-alpha.10` y su paquete), sin la
>     skill de harness en el build por defecto (decisión 13), si se cumple la puerta del piloto, más abajo. Para
>     alpha.10 esta decisión sustituye la regla S080-D5 y la puerta P-079 de SPEC-080: no hace falta que T012 sea
>     «ship» ni que el build iguale al medido en T023, y SPEC-079 queda como dice la decisión 6. Sigue vigente el
>     resto de la lista de T015: `independent_validation` en `pending`, los seis puntos de GOVERNANCE.md y dos builds
>     idénticos. SPEC-080 T012 sigue abierta, sin registrar «ship». No declara la salida de alpha.
> 16. **Avisos automáticos.** Autorizo construir y publicar como experimental, sin esperar a G1, un plugin
>     complementario de avisos con el diseño T8 de `beta-estrategia.md` y los hooks de observación de T11, con una
>     spec o enmienda fechada propia y un ADR nuevo que enmiende ADR 0024 solo para esto. No es el guard de SPEC-058
>     (no lleva compilador de políticas ni perfil de operador) y se aparta de esa spec solo en cuatro puntos: (a) sus
>     eventos son `Stop`, `PreToolUse`, `Notification` y `PermissionRequest`, en lugar del inventario de SC-004; (b)
>     puede ejecutar `git`, llamar a una comprobación nueva de solo lectura del plugin principal, `hook-check`, y
>     enviar eventos al visor por loopback, en lugar de SC-013; `hook-check` solo responde para un workspace ya
>     registrado que contenga el `cwd` y devuelve `{}` en cualquier otro caso; (c) se empaqueta y publica sin el
>     registro de G1 de SC-016; (d) recién instalado arranca en `warn`, en lugar del `audit` de REQ-006. Todo lo demás
>     de SPEC-058 sigue en vigor. Solo modos `off`, `audit` y `warn`: su única salida es `additionalContext` con
>     plantillas cerradas y sin contenido; nunca `ask`, `deny`, `allow` ni código de salida 2, nunca concede permisos
>     y falla en abierto. G1 sigue siendo necesaria para `block`, que incluye `ask`, y para afirmar que es útil. Para
>     la pieza 4 autorizo, sin esperar a GN ni a G2 de SPEC-059, un registro local mínimo entre sesiones: solo huellas
>     de rutas y de sesiones y marcas de tiempo, en un directorio privado fuera del repositorio, con caducidad,
>     borrado por la orden de borrado y sin envío ni push a otras sesiones. El plugin principal sigue sin hooks.
> 17. **System One.** Autorizo la pregunta nueva de `beta-estrategia.md` (ordenar por riesgo los pares que comparten
>     archivos) como punto de decisión nuevo, distinto de DP-1, con un ADR nuevo que amplíe ADR 0034. El
>     consentimiento del 2026-11-10 admite construir el corpus pero no ajustar; con esta línea lo amplío, y se
>     registra como addendum de consentimiento antes de leer ningún registro: se admite ajustar y calibrar una regla o
>     un modelo pequeño propio con datos estructurales del workspace ya admitido y solo de commits míos. No cambia
>     nada más: retención de 30 días sin prórroga, sin copias, sin terceros ni otros workspaces. Los registros se
>     procesan con scripts locales que devuelven solo agregados; no se leen ni se imprimen en una conversación de
>     modelo. Medición registrada de antemano sobre episodios en `shadow`. Si supera su umbral frente a las dos
>     referencias triviales, esta línea es mi go de `advise` solo para ese punto de decisión: anotación aparte
>     etiquetada «not verified», apagada por defecto, que cada usuario activa, sin cambiar la clasificación, sin
>     guardar ni enviar datos de quien la active y con vuelta automática a `shadow` al primer fallo registrado. No es
>     un go para DP-1. Si no lo supera, se publica el negativo y no se muestra nada.
> 18. **Bandeja de entregas en Loom.** Quiero un panel que avise de las preguntas, mensajes, decisiones y aprobaciones
>     que los agentes tienen pendientes (T11). Autorizo la enmienda de SPEC-061 para que el visor reciba esos eventos
>     solo como observador, y mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa. Primera
>     versión: avisar, no contestar. Ni Loom ni el plugin complementario conceden permisos.

## 3. Limits

> No puedes:
>
> - enmendar la constitución, emitir cualificaciones de SPEC-065 ni poner `executionAuthorization` en true;
> - rebajar o eximir un umbral, una fila o una regla de la matriz adoptada, de la puerta del piloto o de las
>   decisiones de esta lista, ni antes ni después de ver datos; lo que esos textos dejan abierto lo fijas antes de los
>   datos y solo puedes endurecerlo. Un segundo ciclo de medición exige un cambio de producto fusionado y un conjunto
>   nuevo;
> - inventar o simular evidencia humana: `independent_validation` queda en `pending` y `human_review` como esté;
> - activar por defecto algo sin evidencia confirmatoria; el complementario, que se instala aparte, sigue la decisión
>   11;
> - leer, enviar a un modelo o publicar el almacén privado del corpus, ni recoger datos de mis compañeros;
> - contactar con mi empresa o con compañeros, ni nombrarlos en nada publicado;
> - superar los topes de gasto y sesiones;
> - dejar mi instalación real peor de como estaba.
>
> Cerrar no es aprobar. Los negativos se publican con su cifra. No marques como hecho algo que no se ejecutó.

## 4. Who does what, and how decisions are made

> - **Fable 5.2:** diseña y corrige los hallazgos de la auditoría que afectan a la validez (T0, T1, T2 y T6) y el
>   diseño de T8, T9 y T11; revisa todos los PR; evalúa la matriz.
> - **Opus 5.6:** orquesta y hace el resto: código ya diseñado, tests, builds, registros, tracking y documentación.
> - Quien escribe no revisa. El revisor es siempre otro Fable, que recibe el diff y no tus conclusiones.
> - Indica el modelo en cada subagente. Si se agota la cuota de Fable, espera al reinicio y avanza con trabajo
>   mecánico; no lo sustituyas.
>
> **Decisiones.** Las reversibles las tomas tú y las anotas en una línea: qué, por qué y cómo deshacerla. Las
> irreversibles, las que gastan dinero y las que cambian una regla de medición pasan antes por un Fable independiente
> que intenta refutarlas; si discrepa, gana la opción más conservadora. Regístralas en un documento fechado como
> «Decided by the tech lead agent under the owner's delegation of <fecha>», con modelo y evidencia, nunca como
> decisión mía. No uses AskUserQuestion. Esto prevalece sobre CLAUDE.md, la memoria y los documentos que pidan
> consultarme, salvo en los límites.
>
> Si algo parece necesitarme, por orden: hazlo con un agente y etiquétalo como trabajo de modelo; reduce lo que el
> producto afirma; o deja la tarea abierta con lo que falta y sigue.

## 5. Authorizations

> - Crear ramas, worktrees, subagentes, sesiones, issues e hitos; hacer commits, push y PR.
> - Fusionar por squash en `develop` los PR del plan con revisión independiente sin hallazgos bloqueantes, los
>   importantes corregidos y vueltos a revisar, CI completo en verde y sin conflictos. Cerrar issues con evidencia en
>   `develop`.
> - Publicar etiquetas, pre-releases y `plugin-dist` según las decisiones 14 y 15. No en PyPI, tiendas ni directorios
>   externos. `plugin-dist` es la rama que siguen por defecto `install.sh` y las órdenes del README en los tres hosts:
>   un push llega sin intervención a todas las instalaciones. Por eso el piloto y el candidato de la beta se publican
>   primero solo como etiqueta y pre-release, y el kit instala con `--ref <etiqueta>`. Mueve `plugin-dist` únicamente
>   a un build con el que instalar, actualizar desde alpha.9 y volver atrás se hayan ejecutado sin pérdida en Claude
>   Code, Codex y OpenCode, en perfiles aislados; mientras tanto se queda en alpha.9 y lo dices.
> - Instalar en entornos aislados dependencias ya declaradas y versiones oficiales de los tres hosts.
> - **Sesiones:** 150 por host: cuenta cada sesión de host que lances para probar o medir el producto, reintentos y
>   sondas incluidos; no cuentan tu propia conversación ni tus subagentes de diseño, código y revisión, que solo
>   limita la cuota. **Gasto:** 40 € en total, para Codex y OpenCode por API solo si su suscripción no sirve; Claude,
>   solo con suscripción. Reserva primero la medición y la publicación. El lanzador debe pararse solo al llegar al
>   tope.
>
> **Uso del Mac.** Puedes manejarlo con control total para el plan: lanzar conversaciones derivadas en los tres hosts,
> instalar, actualizar y desinstalar Agent Braid, y usar aplicaciones, terminal y navegador. Haz en perfiles aislados
> (HOME y directorio de datos propios) todas las pruebas de instalar, actualizar, volver atrás, desinstalar y borrar,
> y todas las sesiones de prueba, para que nada tuyo quede en mis almacenes reales de telemetría o de System One como
> uso real. Si un host no autentica la suscripción en un perfil aislado, carga el plugin solo para esa sesión, sin
> instalarlo ni cambiar ajustes en mi perfil, y con el directorio de datos de Agent Braid aislado. En mi instalación
> real solo puedes, al final, actualizar a la versión publicada y ejecutar `doctor`: antes copia registro, workspaces,
> resultados y consentimientos (no los almacenes de System One, que tienen retención de 30 días), y después
> compruébala y borra la copia. No escribas managed settings ni ajustes de usuario o de sistema de ningún host en este
> Mac: managed settings se prueba en un runner o contenedor desechable. No cierres programas ni sesiones que no hayas
> abierto, no borres archivos míos y no toques cuentas, contraseñas ni ajustes de seguridad. Nada de esto cuenta como
> observación humana.

## 6. Pilot gate

Decision 15 and the limits refer to this gate, so its text is fixed here before any evidence exists. It is step 4 of
"Orden obligatorio" in the instruction.

> 4. **Puerta del piloto.** T1, T2, T3 y T6 completos; de T4 y T5, lo que afecta a Claude Code, al build y al CI; de
>    T10, el registro en un paso con sus worktrees, la guía de una página, la nota de datos con la orden de borrado y
>    el mensaje en plataformas no soportadas; y las piezas 1 a 3 de T8. El resto de T4, T5 y T10 no bloquea el piloto
>    ni se cancela: se termina antes del candidato de la beta. **Versiones:** donde `beta-ruta-critica.md` diga
>    `0.1.0-beta.1` o `0.1.0b1`, no lo apliques. El piloto es `0.1.0-alpha.10`, el candidato de la beta es la
>    siguiente alpha libre y el paquete Python lleva en cada caso su siguiente versión alfa libre; `0.1.0-beta.1` y
>    `0.1.0b1` solo se escriben en el commit de publicación de la beta (punto 9 de AXM-V). El script de cualificación
>    de T7 se escribe en este paso, con versión y host como parámetros, y se usa primero para el piloto con Claude
>    Code. Se publica cuando, sobre el build exacto y en perfiles limpios de macOS arm64 y Linux x86_64:
>    - instalar, `doctor`, registro en un paso, análisis, actualizar desde alpha.9, volver atrás y desinstalar
>      funcionan sin perder datos. Se mide y se publica el tiempo desde la orden de instalación hasta la primera
>      respuesta de `analyze-work`, siguiendo solo la guía de una página en un perfil limpio, con el número de pasos y
>      el tamaño de la descarga; si supera 10 minutos, se publica igual con la cifra real y no se promete esa marca;
>    - el corpus de falsos «seguro» da 0 y ocho llamadas en paralelo responden todas;
>    - los avisos detectan los choques sembrados, no bloquean nada y, si fallan, la sesión sigue igual. Cuando existen
>      los commits, un aviso en `warn` solo sale si `git merge-tree` da conflicto textual (`textualMerge`, obligatorio
>      en T2 para el piloto); los pares que comparten archivos pero fusionan limpio se resumen en una línea que dice
>      que eso no prueba que sean independientes. Se publica la tasa de avisos falsos de la prueba sembrada;
>    - el CI está en verde; un Fable que no haya escrito el código ha revisado la seguridad del diff entre alpha.9 y
>      el build del piloto (hooks, `hook-check`, registro en un paso, entorno de git, instalador y, si entra, la
>      bandeja) y no queda ningún hallazgo crítico o alto abierto; hay test de que `hook-check` no lee nada fuera de
>      un workspace registrado y de que el registro en un paso no da autoridad de ejecución; y otro Fable
>      independiente no logra refutar estos puntos.
>
>    Si solo fallan los avisos, publica sin ellos y dilo. Linux x86_64 se prueba en un runner `ubuntu-24.04` de GitHub
>    Actions, que cuenta como máquina real; Docker en este Mac es emulación y no cuenta. El job ejecuta, sobre el
>    build exacto y sin sesión de modelo ni credenciales: instalar con la CLI de Claude Code, `doctor`, registro en un
>    paso, análisis por stdio, actualizar desde alpha.9, volver atrás y desinstalar. Los avisos necesitan una sesión:
>    se observan solo en macOS y en Linux se declaran «no observados en sesión». Si la CLI del host no se deja usar
>    sin autenticación en el runner, publica Linux como «paquete probado sin host» y dilo; si el job no llega a verde,
>    publica solo macOS y dilo.
>    La bandeja de T11 entra en el piloto si está lista; si no, sale en la siguiente alpha. No retrasa el piloto, pero
>    el candidato de la beta no se congela sin ella: o su aceptación (sección 5 de `beta-estrategia.md`) está cumplida
>    en Claude Code, o hay un negativo publicado con su cifra y una issue abierta con lo que falta. Sus hooks de
>    observación van en el plugin complementario y se publican aunque el piloto salga sin avisos. El diseño de T11 es
>    de Fable y su aceptación cuenta como una condición más en el registro de avance: sus PR son avance.

## 7. Confirmatory measurement, stops and withdrawal of a build

Step 7 of "Orden obligatorio", and the section "Si te atascas".

> 7. **Medición confirmatoria:** 10 prompts nuevos por host y 3 repeticiones, de un autor sin acceso a la skill ni a
>    conjuntos anteriores. Protocolo, puntuación y regla fijados por hash antes de la primera sesión, válidos para
>    AXM-03 y AXM-04; si no cubren ambas, prepara otra antes de ver datos. Un fallo es un resultado: no se repite con
>    el mismo conjunto. Máximo dos ciclos, y se publican los dos.

> Tras tres intentos fallidos con la misma causa, cambia de enfoque o reduce lo que se afirma. Si el sistema de
> permisos deniega una acción, no la rodees: regístrala y sigue con el resto.
>
> Detente y avísame solo ante un posible secreto expuesto, una pérdida de datos o un gasto fuera de los topes. Si en
> un build ya publicado se reproduce un falso «independiente», un hallazgo de seguridad crítico o alto o una pérdida
> de datos al actualizar, retíralo antes de seguir: marca la pre-release como retirada con su motivo, devuelve
> `plugin-dist` a la última versión buena con un commit nuevo si se había movido, avísame y publica el negativo;
> después corrige. Avísame también, sin detenerte, cuando el piloto esté publicado.

## 8. Objective, order of work and working rules

These passages are binding limits too. Step 4 of the order is in section 6 and step 7 is in section 7.

> 1. **Piloto de empresa.** Una versión que mis compañeros puedan instalar y usar con Claude Code en sus repositorios:
>    se instala con una orden, da una primera respuesta útil en menos de 10 minutos, avisa por sí sola de choques
>    entre agentes y nunca llama independiente a un trabajo que choca.
> 2. **Beta operativa.** Plugin y paquete Python en un mismo commit, probados en Claude Code, Codex y OpenCode, con la
>    matriz de salida de alpha cumplida.
> 3. **Producto de referencia.** El resto de capacidades, System One incluido, listas cuando su evidencia lo permita.
>
> Si dos trabajos compiten, gana el que esté antes en esta lista. Los compañeros reciben todas las capacidades que
> funcionen; las que no tengan evidencia van apagadas y marcadas como experimentales. No prometas ninguna que no esté
> probada.
>
> No canceles ni mandes a Deferred issues que se puedan completar. Crea las que hagan falta, con el problema
> reproducido y su criterio de aceptación. Al final déjame una lista corta de las que no tengan vía.

The other steps of "Orden obligatorio", and its closing paragraph:

> El resto lo organizas tú.
>
> 1. **Base:** registro de mis decisiones, plan breve revisado por otro Fable, hitos «Piloto» y «Beta operativa»,
>    credenciales comprobadas sin mostrarlas, sesiones en marcha. Conserva los prototipos de [local path removed] con
>    un commit local en rama nueva, sin push.
> 2. **T0** antes de tocar archivos congelados.
> 3. **Los tres fallos que bloquean todo, con el test primero:**
>    - trabajos que chocan dados por independientes cuando la ruta se escribe distinta o una contiene a la otra;
>    - lectura de otro repositorio si hay un `GIT_DIR` heredado;
>    - negativa sin motivo cuando la base ha avanzado. Al arreglarlo, si la base cambió esos mismos archivos la
>      respuesta nunca es «independiente».

> 5. **Kit del piloto,** listo para que yo lo use: guía de una página, guía de administrador, nota de datos y licencia
>    para seguridad, protocolo con criterios de parada y mensaje de invitación en borrador. La nota de datos y de
>    licencia AGPL-3.0 para seguridad y TI me la entregas antes, con el primer PR del paso 1 y sobre alpha.9, junto
>    con los tres datos que solo yo puedo averiguar: sistemas operativos de mis compañeros y si sus managed settings
>    limitan marketplaces o hooks de plugins. No esperes respuesta: supón macOS arm64 y Linux x86_64 con hooks
>    posiblemente bloqueados, y haz que el piloto sea útil también sin el complementario. No esperes al piloto para
>    seguir.
> 6. **Matriz y candidato de la beta:** T7, resto de filas, dos builds idénticos, CodeQL y revisión de seguridad
>    completa. Si cambia el paquete, hay candidato nuevo y se repite lo ligado a sus bytes.

> 8. **Publicar la beta** si se cumple la decisión 14: instálala desde la publicación en un perfil limpio y
>    compruébala en los tres hosts.
> 9. **Después:** T9, pieza 4 de T8 y las demás issues que se puedan completar. T9 puede avanzar antes si no retrasa
>    lo anterior; hasta la retirada de la decisión 2 su código va en módulos nuevos y no edita
>    `agent_braid/system_one.py`, que SPEC-065 fija por bytes.

> Relee la documentación oficial de Claude Code al implementar T8: cambia cada semana. No dependas de funciones
> experimentales.

The section "Reglas de trabajo":

> - Solo commits nuevos: sin amend, rebase ni force-push de trabajo subido. Nunca `git stash`, `prune` ni `gc`. Sin
>   auto-merge.
> - Sin atribución a Claude ni a ninguna IA en commits, PR, issues, releases o comentarios. El registro de decisiones
>   sí identifica al agente y su modelo: es evidencia, no autoría.
> - No pidas, imprimas ni registres secretos. No publiques datos personales, rutas locales ni nombres de cuentas o de
>   mi empresa.
> - Un solo escritor por archivo y un worktree por track. Un único track edita `github-tracking.json`, STATUS y
>   ROADMAP. Las llamadas al MCP de Agent Braid, de una en una hasta que T3 esté publicado e instalado.
> - Antes de cada PR: tests afectados y las validaciones de AGENTS.md en un clon completo (`git clone --no-local`),
>   con `python3.13`. El build del plugin exige Python 3.12, que aquí no está instalado: consigue uno en un entorno
>   aislado (sirve el CPython 3.12 que descarga el propio builder).
> - **Registro de avance** en `docs/development/plans/`, para que otra sesión pueda continuar. Actualízalo al cerrar
>   cada PR con tarea, siguiente paso y contadores: sesiones por host, euros, cuota, subagentes, PR, condiciones del
>   piloto cumplidas y filas AXM cumplidas. Si tres PR seguidos no acercan ninguna condición, reduce alcance.

The section "Fin", without its last line ("Empieza por el paso 1."):

> `develop` valida en un clon limpio, no quedan PR del plan abiertos y ocurre una de estas dos cosas: la beta está
> publicada y comprobada en los tres hosts, o no hay beta porque se agotaron los dos ciclos o los topes, o falló una
> condición. En ese caso entrega el mejor alpha que pase sus comprobaciones y la lista exacta de lo que falta. No
> fuerces el veredicto.
>
> Informe final de una página: qué se publicó y cómo instalarlo, resultados negativos, decisiones de mayor impacto y
> cómo deshacerlas, gasto y sesiones reales, y qué me toca hacer a mí.

## 9. What this record does not cover

- **Not quoted:** the title line, the descriptions of the three working notes and the state of `develop` in "Material de
  partida", and the last line. They grant and limit nothing.
- **Not decided by the owner here:** everything that the plan or its later records decide. Those carry the text "Decided by
  the tech lead agent under the owner's delegation of 2026-12-24", with the model and the evidence.
- **Still only with the owner or founder:** SPEC-065 issuance, amendments of the constitution, G1 for `block` and `ask`,
  promotion or activation of the harness or Lightning, a DP-1 `advise` go, reopening SPEC-084 T004, acceptance of a
  provider's terms, and any human observation or review.
