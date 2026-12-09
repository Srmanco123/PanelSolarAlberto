"""
Actualización en la nube de la app COMPARTIDA (varias personas, una sola web).

Lee el secreto USERS (una persona por línea:  email | appId | appSecret | contraseña,
o un array JSON para casos avanzados). Para cada persona:
  - escribe su config.json, baja su histórico de Deye, entrena su modelo,
  - genera su panel y lo cifra con SU email+contraseña en  _site/d/<route_id(email)>.json.
El index.html es la página de acceso (sin datos): enruta cada email a su cifrado.

Los registros de Actions de un repo público son visibles por cualquiera: aquí NO se imprime
ningún dato privado y cada campo del secreto se enmascara con ::add-mask:: antes de usarlo.
Entre cada persona se borra todo rastro en disco para que no se mezclen datos si una falla.
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, "_site")
CACHE = os.path.join(ROOT, ".estado")          # lo guarda/restaura actions/cache entre ejecuciones

CAMPOS = ("email", "appId", "appSecret", "password")
LIMPIAR_DIRS = ("data", "models", "curvas")
LIMPIAR_FILES = ("token_cache.json", "config.json", "clave-web.json", "clave-web.salt", "snapshot-panel.html", "picos.json")


def mask(valor):
    """Oculta un valor en los registros de GitHub Actions."""
    v = str(valor or "")
    if len(v) >= 4:
        print("::add-mask::" + v, flush=True)


def parse_users(raw):
    raw = (raw or "").strip()
    if not raw:
        sys.exit("Falta el secreto USERS (la lista de personas).")
    users = []
    if raw[0] == "[":
        try:
            data = json.loads(raw)
        except Exception:
            sys.exit("El secreto USERS parece JSON pero no es válido.")
        if not isinstance(data, list):
            sys.exit("El secreto USERS (JSON) debe ser una lista [].")
        for i, u in enumerate(data, 1):
            if not isinstance(u, dict):
                sys.exit(f"USERS: el elemento {i} no es un objeto.")
            users.append(u)
    else:
        for n, line in enumerate(raw.splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|", 3)]   # contraseña al final: admite '|' dentro
            if len(parts) != 4 or not all(parts):
                sys.exit(f"USERS: la línea {n} no tiene el formato  email | appId | appSecret | contrasena")
            users.append({"email": parts[0], "appId": parts[1], "appSecret": parts[2], "password": parts[3]})
    return users


def wipe():
    for d in LIMPIAR_DIRS:
        shutil.rmtree(os.path.join(HERE, d), ignore_errors=True)
    for f in LIMPIAR_FILES:
        try:
            os.remove(os.path.join(HERE, f))
        except OSError:
            pass


def _pages_base(repo):
    """URL base del sitio ya publicado (para conservar paneles ajenos en modo SOLO)."""
    override = os.environ.get("PAGES_URL", "").strip()
    if override:
        return override if override.endswith("/") else override + "/"
    repo = (repo or "").strip()
    if "/" not in repo:
        return None
    owner, name = repo.split("/", 1)
    if name.lower() == owner.lower() + ".github.io":      # pagina de usuario -> raiz
        return "https://%s.github.io/" % owner
    return "https://%s.github.io/%s/" % (owner, name)


def _fetch_live(url):
    """Descarga un archivo ya publicado (datos cifrados, publicos). None si no existe o falla."""
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "panel-compartido"})
        with urllib.request.urlopen(req, timeout=20) as r:
            if getattr(r, "status", 200) == 200:
                return r.read()
    except Exception:
        return None
    return None


def build_panel_html(cfg, env, boton_env=None, picos=None):
    """Escribe la config, corre los 3 pasos y devuelve el HTML del panel (sin cifrar).

    Si boton_env trae {PANEL_DISPATCH_TOKEN, GITHUB_REPOSITORY}, el paso del Panel se corre con
    --boton y ese token: el HTML lleva el boton «Actualizar ahora» con el token dentro (en claro
    aqui; lo cifra despues lock_multi). El token NO entra en los pasos de datos/entreno.
    """
    with open(os.path.join(HERE, "config.json"), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False)
    with open(os.path.join(HERE, "clave-web.json"), "w", encoding="utf-8") as fh:
        json.dump({"usar_deye": True}, fh)
    with open(os.path.join(HERE, "picos.json"), "w", encoding="utf-8") as fh:
        json.dump(picos or {"v": 1, "dias": {}}, fh)

    panel_args = ["snapshot.py"] + (["--boton"] if boton_env else [])
    panel_env = {**env, **boton_env} if boton_env else env
    pasos = [
        ("Historico Deye + clima", ["cli.py", "fetch-history", "--days", "400"], os.path.join(HERE, "data", "history.csv"), env),
        ("Reentreno del modelo", ["cli.py", "train"], os.path.join(HERE, "models", "model.joblib"), env),
        ("Panel", panel_args, os.path.join(HERE, "snapshot-panel.html"), panel_env),
    ]
    for nombre, args, salida, step_env in pasos:
        try:
            os.remove(salida)
        except OSError:
            pass
        r = subprocess.run([sys.executable] + args, cwd=HERE, env=step_env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        # cli.py traga errores de Deye y sale con 0, así que exigimos además que el archivo exista
        if r.returncode != 0 or not os.path.exists(salida):
            crudo = (r.stderr.strip() or r.stdout.strip() or "sin detalle")
            ult = crudo.splitlines()[-1][:160] if crudo else "sin detalle"
            ult = re.sub(r"https?://\S+", "<url>", ult)          # las URLs llevan ids/coordenadas
            ult = re.sub(r"-?\d{1,3}\.\d{3,}", "<num>", ult)
            raise RuntimeError(f"{nombre}: {ult}")
        for ln in r.stdout.splitlines():             # solo recuentos y fechas
            if ln.startswith("INFO curvas:"):
                print("   " + re.sub(r"https?://\S+", "<url>", ln[5:])[:200])
    with open(os.path.join(HERE, "snapshot-panel.html"), encoding="utf-8") as fh:
        return fh.read()


def _estado_previo(rid, base_url):
    """Copias del estado cifrado de una persona: la de la caché de Actions y la publicada.
    Devuelve (lista_de_textos, red_ok)."""
    import estado
    copias = []
    try:
        with open(os.path.join(CACHE, "d", rid + ".estado.json"), encoding="utf-8") as fh:
            copias.append(fh.read())
    except OSError:
        pass
    red_ok = True
    if base_url:
        txt, red_ok = estado.descargar(base_url + "d/" + rid + ".estado.json")
        copias.append(txt)
    return copias, red_ok


def _guardar_estado(rid, texto):
    for dest in (os.path.join(SITE, "d", rid + ".estado.json"), os.path.join(CACHE, "d", rid + ".estado.json")):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(texto)


def _leer_mes(rid, base_url):
    """Función que da las copias cifradas de un mes de curvas de esa persona (caché o web publicada)."""
    import estado

    def leer(m):
        try:
            with open(os.path.join(CACHE, "c", rid, m + ".json"), encoding="utf-8") as fh:
                return [fh.read()]
        except OSError:
            return [estado.descargar(base_url + "c/" + rid + "/" + m + ".json")[0]] if base_url else []
    return leer


def _conservar_curvas(u, rid, base_url):
    """Vuelve a publicar tal cual las curvas mensuales de alguien que no se reconstruye ahora."""
    import estado
    import lock_multi
    key = estado.clave(u["email"], u["password"], lock_multi._salt_email(u["email"]))
    copias, _ = _estado_previo(rid, base_url)
    st = estado.mas_reciente(copias, key) or {}
    leer = _leer_mes(rid, base_url)
    for m in (st.get("curvas") or {}):
        txt = estado.mas_reciente(leer(m))
        if txt:
            for dest in (os.path.join(SITE, "c", rid), os.path.join(CACHE, "c", rid)):
                os.makedirs(dest, exist_ok=True)
                with open(os.path.join(dest, m + ".json"), "w", encoding="utf-8") as fh:
                    fh.write(txt)


def main():
    sys.path.insert(0, HERE)
    import lock_multi
    import ajustes
    import estado

    users = parse_users(os.environ.get("USERS", ""))
    total = len(users)

    base = {}
    bp = os.path.join(HERE, "config.base.json")
    if os.path.exists(bp):
        with open(bp, encoding="utf-8") as fh:
            base = {k: v for k, v in json.load(fh).items() if not k.startswith("_")}

    # entorno de los subprocesos: fuera los secretos de GitHub (que no acaben en un log hijo)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for k in ("USERS", "DEYE_EMAIL", "DEYE_PASSWORD", "PANEL_DISPATCH_TOKEN", "GITHUB_TOKEN"):
        env.pop(k, None)

    # Boton «Actualizar ahora»: token (fino, solo este repo) + a quien se le da.
    # BOTON_PARA = lista de emails (uno por linea), «*» = todos, vacio = nadie. Sin token = nadie.
    tok = os.environ.get("PANEL_DISPATCH_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if tok:
        mask(tok)
    lineas = [l.strip() for l in os.environ.get("BOTON_PARA", "").splitlines() if l.strip()]
    boton_todos = "*" in lineas
    boton_recip = {l.lower() for l in lineas if l != "*"}
    puede_boton = bool(tok and repo)
    if lineas and not puede_boton:
        print("BOTON_PARA pedido pero falta PANEL_DISPATCH_TOKEN; nadie tendra boton.")

    # Modo SOLO: el boton de una persona actualiza SOLO su panel. SOLO = su route_id (un hash).
    # Se conservan los paneles de los demas copiandolos del sitio ya publicado; se reconstruye uno.
    # Vacio (horario / «Run workflow» a mano) = reconstruir a TODAS.
    solo = os.environ.get("SOLO", "").strip().lower()
    rid_de = {lock_multi.route_id(u["email"]).lower(): u for u in users if u.get("email")}
    if solo and solo not in rid_de:
        print("SOLO no corresponde a ninguna persona; se actualizan TODAS.")
        solo = ""
    construir = [rid_de[solo]] if solo else users
    nbuild = len(construir)

    shutil.rmtree(SITE, ignore_errors=True)
    os.makedirs(os.path.join(SITE, "d"), exist_ok=True)
    base_url = _pages_base(repo)
    ajustes_blob = os.environ.get("AJUSTES", "").strip()
    ajustes_usados = False

    seeded = 0
    if solo:
        if not base_url:
            sys.exit("Modo SOLO sin saber la URL publicada (falta GITHUB_REPOSITORY/PAGES_URL).")
        for u in users:
            if not u.get("email"):
                continue
            rid = lock_multi.route_id(u["email"])
            data = _fetch_live(base_url + "d/" + rid + ".json")
            if data:
                with open(os.path.join(SITE, "d", rid + ".json"), "wb") as fh:
                    fh.write(data)
                seeded += 1
            if rid != solo:                  # su estado cifrado (ajustes + picos) tal cual, el más nuevo
                copias, _ = _estado_previo(rid, base_url)
                mejor = estado.mas_reciente(copias)
                if mejor:
                    _guardar_estado(rid, mejor)
                try:
                    _conservar_curvas(u, rid, base_url)
                except Exception:
                    pass
        print(f"Modo SOLO: conservados {seeded} panel(es) ya publicados; se reconstruye 1.")

    ok = fail = 0
    for i, u in enumerate(construir, 1):
        faltan = [c for c in CAMPOS if not u.get(c)]
        if faltan:
            print(f"usuario {i}/{nbuild}: faltan campos ({', '.join(faltan)}); se omite.")
            fail += 1
            continue
        for c in CAMPOS:
            mask(u[c])
        cfg = {**base, **{k: v for k, v in u.items() if v is not None}}
        dar_boton = puede_boton and (boton_todos or u["email"].strip().lower() in boton_recip)
        boton_env = {"PANEL_DISPATCH_TOKEN": tok, "GITHUB_REPOSITORY": repo,
                     "PANEL_DISPATCH_SOLO": lock_multi.route_id(u["email"])} if dar_boton else None
        wipe()
        try:
            rid = lock_multi.route_id(u["email"])
            key = estado.clave(u["email"], u["password"], lock_multi._salt_email(u["email"]))
            copias, red_ok = _estado_previo(rid, base_url)
            st = estado.mas_reciente(copias, key)
            if st is None:
                if not red_ok and not any(copias):
                    raise RuntimeError("no se pudo leer su estado anterior (red); se conserva lo publicado")
                st = {}
            if ajustes_blob and not ajustes_usados:
                nuevo = estado.abrir_ajustes(ajustes_blob, key)
                if nuevo is not None:            # solo lo abre la persona que lo cifró con su contraseña
                    ajustes_usados = True
                    try:
                        limpio, avisos = ajustes.limpiar(nuevo["ajustes"])
                        st["ajustes"] = ajustes.mezclar(st.get("ajustes"), limpio)
                        print(f"usuario {i}/{nbuild}: ajustes nuevos guardados")
                    except ajustes.AjusteError as e:
                        print(f"usuario {i}/{nbuild}: ajustes recibidos con un error ({e}); se ignoran")
            cfg = ajustes.aplicar(cfg, st.get("ajustes"))
            carpeta = os.path.join(HERE, "curvas")
            shutil.rmtree(carpeta, ignore_errors=True)
            meses_completos = estado.curvas_preparar(st.get("curvas"), _leer_mes(rid, base_url), key, carpeta)
            html = build_panel_html(cfg, env, boton_env, st.get("picos"))
            st["curvas"] = estado.curvas_publicar(carpeta, meses_completos, key,
                                                  [os.path.join(SITE, "c", rid), os.path.join(CACHE, "c", rid)])
            try:
                with open(os.path.join(HERE, "picos.json"), encoding="utf-8") as fh:
                    st["picos"] = json.load(fh)
            except (OSError, ValueError):
                pass
            if not dar_boton and ('id="snap-now"' in html or (tok and tok in html)):
                raise RuntimeError("este panel no deberia llevar boton ni token")
            payload = lock_multi.payload(html, u["email"], u["password"])
            fugas = [u["email"], u["password"], u["appId"], u["appSecret"]] + ([tok] if tok else [])
            for s in fugas:
                if s and len(str(s)) >= 4 and str(s) in payload:
                    raise RuntimeError("el cifrado contendria un dato en claro")
            sellado = estado.sellar(st, key)
            for s in fugas:
                if s and len(str(s)) >= 4 and str(s) in sellado:
                    raise RuntimeError("el estado cifrado contendria un dato en claro")
            with open(os.path.join(SITE, "d", rid + ".json"), "w", encoding="utf-8") as fh:
                fh.write(payload)
            _guardar_estado(rid, sellado)
            cv, pk = st.get("curvas") or {}, (st.get("picos") or {}).get("dias") or {}
            print(f"usuario {i}/{nbuild}: OK · curvas de {sum(v.get('n', 0) for v in cv.values())} días en {len(cv)} meses"
                  f" · picos de {sum(1 for v in pk.values() if 'i' in v)} días")
            ok += 1
        except Exception as e:
            print(f"usuario {i}/{nbuild}: ERROR ({e})")
            fail += 1
            # que no desaparezca su panel: se conserva la versión ya publicada (y su estado)
            if base_url and u.get("email"):
                rid = lock_multi.route_id(u["email"])
                dest = os.path.join(SITE, "d", rid + ".json")
                if not os.path.exists(dest):
                    data = _fetch_live(base_url + "d/" + rid + ".json")
                    if data:
                        with open(dest, "wb") as fh:
                            fh.write(data)
                        seeded += 1
                copias, _ = _estado_previo(rid, base_url)
                mejor = estado.mas_reciente(copias)
                if mejor:
                    _guardar_estado(rid, mejor)
                try:
                    _conservar_curvas(u, rid, base_url)
                except Exception:
                    pass
    wipe()
    if ajustes_blob and not ajustes_usados:
        print("Llegaron ajustes pero ninguna persona pudo abrirlos (¿contraseña cambiada?); se ignoran.")

    # En modo SOLO, aunque el reconstruido falle, publicamos para conservar los paneles ajenos
    # (el fallido mantiene su version anterior sembrada). En modo completo, 0 paneles = no publicar.
    if ok == 0 and seeded == 0:
        sys.exit("Ningun panel generado ni conservado; no se publica.")

    # pagina de acceso (sin datos) + PWA (manifest, service worker, iconos)
    with open(os.path.join(SITE, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(lock_multi.MULTI_LOGIN_PAGE)
    pwa = os.path.join(HERE, "pwa")
    if os.path.isdir(pwa):
        for f in os.listdir(pwa):
            shutil.copy2(os.path.join(pwa, f), os.path.join(SITE, f))

    # cinturon final: ningun email/clave/appSecret en claro en lo que se publica
    secretos = [tok] if tok else []
    for u in users:
        secretos += [str(u.get(k) or "") for k in CAMPOS]
    secretos = [s for s in secretos if len(s) >= 5]
    for root, _, files in os.walk(SITE):
        for fn in files:
            p = os.path.join(root, fn)
            with open(p, "rb") as fh:
                data = fh.read()
            for s in secretos:
                if s.encode("utf-8") in data:
                    sys.exit(f"ABORTADO: {os.path.relpath(p, SITE)} contiene un dato en claro")

    print(f"Listo: {ok} panel(es) cifrado(s), {fail} con error, preparados para publicar.")


if __name__ == "__main__":
    main()
