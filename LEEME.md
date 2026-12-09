# Panel solar compartido

Una sola web para varias personas. Cada una entra con su **email y contraseña de Deye** y ve
solo su instalación. Los datos de cada persona se cifran por separado (AES-256-GCM); aunque la
web es publica, nadie puede leer los datos de otro sin su contraseña.

## Alta (una vez)

1. Crea en GitHub un repositorio **PÚBLICO** vacío (por ejemplo `panel-solar-equipo`).
2. Sube el contenido de esta carpeta (`app/`, `.github/`, `.gitignore`, este LEEME).
3. **Settings → Secrets and variables → Actions → New repository secret**, nombre **`USERS`**,
   valor = una persona por línea, con este formato (la contraseña va al final):

   ```
   # email | appId | appSecret | contraseña
   ana@ejemplo.com   | 1234567890 | abcdefAPPSECRET | SuClaveDeye
   luis@ejemplo.com  | 0987654321 | zzzzzzAPPSECRET | OtraClave
   ```

   Cada persona usa **su propio** appId/appSecret (los saca en https://developer.deyecloud.com/
   → *My Applications*). Así el consumo de API de cada uno va por su cuenta.
4. **Settings → Pages → Source → GitHub Actions**.
5. **Actions → «Actualizar panel compartido» → Run workflow**.

La web queda en `https://TU-USUARIO.github.io/NOMBRE-DEL-REPO/`. Se actualiza sola cada hora
aunque tu PC esté apagado. En el móvil, «Añadir a pantalla de inicio» la deja como una app.

## Añadir o quitar a alguien

Edita el secreto **USERS** (añade o borra una línea) y vuelve a **Run workflow**. Nada más.

## Precios / instalación

Por defecto, todas las personas usan los valores de `app/config.base.json` (precios de luz,
batería...). Si alguien necesita los suyos propios, se puede usar el formato avanzado (JSON) en
el secreto USERS. Pídelo y te lo preparo.

## Botón «Actualizar ahora» (opcional)

Sin esto, el panel se actualiza solo cada hora y hay un botón **↻ Recargar** (recarga la página).
El botón **⚡ Actualizar ahora** lanza una actualización inmediata; para eso hace falta un token.

Cada botón actualiza **solo el panel de quien lo pulsa** (no reconstruye a los demás): cada persona
gasta únicamente **su** cuota de Deye. Por eso se puede dar a todos sin problema. La actualización
horaria automática sí reconstruye a todas a la vez.

Para activarlo:

1. En GitHub, tu foto (arriba a la derecha) → **Settings** → **Developer settings** →
   **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
   - *Resource owner*: tu usuario. *Repository access*: **Only select repositories** → este repo.
   - *Permissions* → **Repository permissions** → **Actions**: **Read and write**. Nada más.
   - Ese token solo puede lanzar/parar las ejecuciones de Actions de **este** repo; no da acceso al
     código, a los secretos ni a otros repositorios. Ponle caducidad (p. ej. 90 días) y renuévalo.
2. Copia el token. **Settings → Secrets and variables → Actions → New repository secret**:
   nombre **`PANEL_DISPATCH_TOKEN`**, valor = el token.
3. Otro secreto, nombre **`BOTON_PARA`**, valor = a quién se le da el botón:
   - tu email (una línea) → solo tú;
   - varias líneas → esas personas;
   - `*` → todos (cada uno refresca solo lo suyo, así que es seguro);
   - sin este secreto → nadie.
4. **Run workflow** otra vez.

El token viaja **dentro** del panel cifrado de quien lo recibe: solo se puede sacar entrando con
esa contraseña. Los demás ni ven esos bytes. La rama del repo debe llamarse **`main`**.

## Ajustes desde la web

En la pestaña **Ajustes** cada persona cambia sus precios de luz, su contrato de potencia (P1, P2 y
€/kW·día), su batería e inversor; en **Paneles 3D**, sus placas. Al pulsar **Guardar** los datos se
envían **cifrados con su contraseña** y su panel se regenera en 1–3 min. Nadie más puede leerlos ni
cambiarlos. Para poder guardar hace falta tener el botón «Actualizar ahora» (ver arriba: `BOTON_PARA`
con `*` se lo da a todos). Lo guardado desde la web manda sobre lo que ponga el secreto `USERS`.

En **Análisis → Picos y potencia** se ven los picos máximos (compra, consumo, producción y vertido)
de 7 días a 1 año y la potencia recomendada. El historial de picos se va llenando solo, unos 25 días
por actualización, hasta completar un año.

## Notas

- `USERS` contiene contraseñas: solo lo ve el robot de GitHub (cifrado), nunca aparece en la web
  ni en los registros (cada dato se enmascara).
