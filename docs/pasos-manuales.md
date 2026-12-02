# Pasos manuales (guía paso a paso para desplegar)

Todo el pipeline está automatizado, pero **hay cosas que tiene que hacer una persona a mano**: unas por el
problema del «huevo y la gallina» (hay que dar permiso a GitHub antes de que GitHub pueda hacer nada), otras
porque son decisiones, revisiones o la entrega. Un asistente de IA puede guiaros, pero **no** debe introducir
credenciales, aceptar condiciones ni cambiar la configuración de la cuenta por vosotros.

Tiempo estimado de la parte AWS + GitHub: **~1 hora** (la mayor parte es esperar a que se cree la base de datos).

Marcad cada paso y apuntad en la bitácora de [ESTADO.md](../ESTADO.md) quién lo hizo.

---

## A. AWS: preparar la cuenta (una persona, ~15 min)

- [ ] **A1. Elegir la cuenta** de AWS que usaremos (una para todo el grupo). Entrar en la consola en la región
      **eu-west-1 (Irlanda)** — selector arriba a la derecha.
- [ ] **A2. Alerta de presupuesto** (lo primero): *Billing and Cost Management → Budgets → Create budget →
      Use a template → Monthly cost budget*, por ejemplo **20 $**, con vuestro email. Así AWS avisa si algo se dispara.
- [ ] **A3. Comprobar el modelo de Bedrock**: *Amazon Bedrock → Playground → Kimi K3.1* y escribir «Hola».
      Usamos Kimi porque los modelos de Anthropic (Claude) exigen una tarjeta en la cuenta (AWS Marketplace) y el
      formulario de caso de uso de Anthropic (D-014). El ID que usa el código es `global.moonshotai.kimi-k3.1`.
- [ ] **A4. Arranque (bootstrap)**: abrir **CloudShell** (icono `>_` arriba a la derecha; ya tiene vuestros permisos,
      no hace falta ninguna clave), subir el fichero [`infra/bootstrap/bootstrap.sh`](../infra/bootstrap/bootstrap.sh)
      (*Actions → Upload file*) y ejecutar:
      ```bash
      bash bootstrap.sh alonsodt/B7-AWS
      ```
      Al final imprime **3 valores**. Copiadlos (no son contraseñas, pero no los pongáis en el repo).

## B. GitHub: conectar con AWS (~5 min)

- [ ] **B1.** En el repo: *Settings → Secrets and variables → Actions → pestaña **Variables** → New repository variable*.
      Crear las 3 que imprimió el bootstrap: `AWS_ROLE_ARN`, `AWS_REGION`, `TF_STATE_BUCKET`.
      Son **variables**, no *secrets*. **Nunca** crear `AWS_ACCESS_KEY_ID` ni `AWS_SECRET_ACCESS_KEY`.
- [ ] **B2.** Invitar a Pietro y Raúl: *Settings → Collaborators → Add people*.
- [ ] **B3.** (Recomendado) Proteger `main`: *Settings → Rules → New branch ruleset* → exigir pull request y que
      pasen los checks `ci` y `secretos`.

## C. Desplegar (~25 min, casi todo esperar)

- [ ] **C1.** *Actions → **desplegar** → Run workflow* (rama `main`). Crea S3, Aurora, Lambda, ECR y la app.
      Aurora tarda ~10-15 min en crearse la primera vez.
- [ ] **C2.** Al terminar, el *Summary* de la ejecución muestra la **URL de la app** y la **URL de la API**.
      Abrid `<URL de la API>/docs` para ver la documentación interactiva. La app dirá «todavía no hay KID cargados».
- [ ] Si falla: abrid el paso en rojo, leed el error (suele ser claro) y buscadlo en
      [infra/README.md](../infra/README.md#si-algo-falla). No relancéis a ciegas.

## D. Ejecutar el pipeline de datos (~10 min)

- [ ] **D1. Prueba pequeña primero:** *Actions → **pipeline** → Run workflow* con `max_extraer = 2`.
      Revisad en el log de la fase 3 que los 2 KID salen con datos razonables.
- [ ] **D2. Todo:** volved a lanzarlo con `max_extraer` vacío. Procesa los 25 restantes (los 2 primeros ya
      estaban: no se repiten ni se pagan dos veces).
- [ ] **D3. Prueba de «sin duplicados»:** lanzadlo una tercera vez. La carga debe decir
      «insertadas: 0 | actualizadas: 49» y el mismo nº de filas antes y después. ¡Captura de pantalla para la exposición!
- [ ] **D4.** Abrid la app: ya debería mostrar los 49 KID con sus gráficos.

## E. Revisión manual y precisión (~30 min, repartido entre los tres)

- [ ] **E1.** La tabla borrador está en `datos/evaluacion/verdad_manual.csv` del ordenador de Alonso (no está en
      Git porque son datos de los KID). Pasadla al grupo por un canal privado.
- [ ] **E2.** **Cada uno verifica 2-3 KID** abriendo el PDF (enlace en la app → pestaña «Ficha de un fondo») y
      comparando campo a campo. Corregid lo que haga falta y cambiad `revisado_por` por vuestro nombre.
- [ ] **E3.** Subid la tabla a S3: consola → S3 → bucket `kid-b7-datos-...` → crear carpeta `evaluacion` →
      *Upload* `verdad_manual.csv`.
- [ ] **E4.** Relanzad el workflow `pipeline` (no repite nada, solo evalúa). La tabla de precisión sale en el *Summary*.
- [ ] **E5.** Copiad los resultados a [docs/resultados.md](resultados.md) **con vuestra interpretación**.

## F. Entrega y exposición

- [ ] **F1.** Completar el README: apellidos, URLs de la app y la API.
- [ ] **F2.** **Entregar en el aula virtual** antes del **2/12/2026**: enlace al repo, URL de la app, URL de la API, nombres.
- [ ] **F3.** Ensayar la exposición con [docs/presentacion.md](presentacion.md). Plan B por si falla la red:
      capturas de la app y del workflow.
- [ ] **F4.** 2 minutos antes de presentar: abrir la app (la base de datos se despierta en ~30 s).
- [ ] **F5.** **Después de la exposición**, limpiar para no pagar: ver [infra/README.md](../infra/README.md#limpieza-al-acabar).
