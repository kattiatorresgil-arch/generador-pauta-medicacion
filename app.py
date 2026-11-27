import re
import json
import urllib.parse
import urllib.request
import urllib.error
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Generador de pauta", page_icon="💊", layout="centered")
st.title("💊 Generador de pauta de medicación")
st.caption("Pega el texto del listado de medicación, incluso si está todo seguido y sin saltos de línea. Identificación del principio activo mediante CIMA-AEMPS cuando hay conexión.")

BRAND_MAP = [
    (r"\batozet\b", "Atozet", "ezetimibe/atorvastatina"),
    (r"\bentresto\b", "Entresto", "sacubitrilo/valsartán"),
    (r"\batrovent\b", "Atrovent", "Ipratropio"),
    (r"\bfoster(?:\s+nexthaler)?\b", "Foster", "Beclometasona/Formoterol"),
    (r"\bozempic\b", "Ozempic", "Semaglutida"),
    (r"\bsynjardy\b", "Synjardy", "Empagliflozina/Metformina"),
    (r"\bduodart\b", "Duodart", "Dutasterida/Tamsulosina"),
    (r"\bnaproxeno\s+s[oó]dico\b", "Naproxeno sódico", "Naproxeno"),
    (r"\bserc\b", "Serc", "Betahistina"),
    (r"\bdeltius\b", "Deltius", "Colecalciferol"),
    (r"\bstilnox\b", "Stilnox", "Zolpidem"),
    (r"\boxitril\b", "Oxitril", "Duloxetina"),
    (r"\bibuprofeno\s+qualigen\b", "Ibuprofeno Qualigen", "Ibuprofeno"),
    (r"\bsumatript[aá]n?\s+sandoz\b", "Sumatriptán Sandoz", "Sumatriptán"),
    (r"\bdiazepam\s+pensa\b", "Diazepam Pensa", "Diazepam"),
    (r"\batorvastatina\s+tecnigen\b", "Atorvastatina Tecnigen", "Atorvastatina"),
    (r"\bprednisona\s+cinfa\b", "Prednisona Cinfa", "Prednisona"),
    (r"\bparacetamol\s+sun\b", "Paracetamol Sun", "Paracetamol"),
    (r"\bveltassa\b", "Veltassa", "Patiromer"),
    (r"\bhidroferol\b", "Hidroferol", "Calcifediol"),
    (r"\blumigan\b", "Lumigan", "Bimatoprost"),
    (r"\bmastical-d\b", "Mastical-D", "Calcio/colecalciferol"),
    (r"\bomeprazol\s+sandoz(?:\s+farmaceutica)?\b", "Omeprazol Sandoz", "Omeprazol"),
    (r"\badiro\b", "Adiro", "Ácido acetilsalicílico"),
    (r"\bazopt\b", "Azopt", "Brinzolamida"),
    (r"\bbarnix\b", "Barnix", "Barnidipino"),
    (r"\bcarvedilol\s+ratiopharm\b", "Carvedilol ratiopharm", "Carvedilol"),
    (r"\bciclopirox\s+olamina\s+capitec\b", "Ciclopirox olamina Capitec", "Ciclopirox olamina"),
    (r"\bdoxazosina\s+neo\s+vir\b", "Doxazosina Neo Vir", "Doxazosina"),
    (r"\benstilar\b", "Enstilar", "Calcipotriol/Betametasona"),
    (r"\bforxiga\b", "Forxiga", "Dapagliflozina"),
    (r"\bfurosemida\s+uxa\b", "Furosemida Uxa", "Furosemida"),
    (r"\babsorb\s+inc\s+orina\s+dia\b", "Absorb Inc Orina Día", "Absorbente urinario diurno"),
    (r"\babsorb\s+inc\s+orina\s+noc\b", "Absorb Inc Orina Noc", "Absorbente urinario nocturno"),
    (r"\bnitrofix\b", "Nitrofix", "nitroglicerina"),
    (r"\bpradaxa\b", "Pradaxa", "dabigatrán"),
    (r"\bforxiga\b", "Forxiga", "dapagliflozina"),
    (r"\bbudesonida\b", "Budesonida", "budesonida"),
]
MANUFACTURERS = r"Cinfa|Viatris|Teva|Normon|Alter|Mabo|EFG|Kern Pharma|Mylan|Stada|Aldo[\s-]*Union|Sandoz(?: Farmaceutica)?|Tecnigen|Sun|Ratiopharm|Capitec|Uxa|Neo Vir|Qualigen|Pensa"

# Strengths include denominators (mg/ml, mg/g) and fixed combinations (50mcg/g + 0,5mg/g).
STRENGTH_RE = re.compile(
    r"(?<![\w/])(?P<s>\d+(?:[.,]\d+)?\s*(?:mcg|µg|μg|mg|g|ui)"
    r"(?:\s*/\s*\d+(?:[.,]\d+)?\s*(?:mcg|µg|μg|mg|g|ui))?"
    r"(?:\s*/\s*(?:ml|g|inh|dos|dosis|puls(?:aci[oó]n)?))?"
    r"(?:\s*\+\s*\d+(?:[.,]\d+)?\s*(?:mcg|µg|μg|mg|g|ui)(?:\s*/\s*(?:ml|g))?)?)",
    re.IGNORECASE,
)

DOSE_RE = re.compile(
    r"[-–—]?\s*(?P<amount>\d+(?:[.,]\d+)?)\s*"
    r"(?P<form>amp\s*/\s*vial|amp(?:olla)?(?:s)?|vial(?:es)?|sobre(?:s)?(?:\s+monodosis)?|"
    r"comprim(?:it|ido|idos|s)?|càpsula(?:s)?|capsula(?:s)?|gotes?|gotas?|gota|"
    r"aplicaci[oó](?:n|ó)?|unitats?|unidades?|inhalaci[oó]n(?:es)?|inhalaci[oó]|inhalacions?|pegat(?:s)?|parche(?:s)?|dosi|dosis)\b"
    r"(?:\s+(?P<descriptor>bebible|bevible))?\s*"
    r"(?:(?P<interval>\d+)\s*(?P<unit>hores?|horas?|dies?|días?)|(?P<according>segons\s+pauta|seg[uú]n\s+pauta))?",
    re.IGNORECASE,
)


def norm(s):
    return re.sub(r"\s+", " ", s.replace("\u00a0", " ").replace(" ", " ")).strip()


def normalize_strength(s):
    s = s.replace("µg", "mcg").replace("μg", "mcg")
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"\s*\+\s*", " + ", s)
    s = re.sub(r"\s*(mcg|mg|g)\b", lambda m: m.group(1).lower(), s, flags=re.I)
    s = re.sub(r"\s*(ml|inh)\b", lambda m: m.group(1).lower(), s, flags=re.I)
    return norm(s)


def strip_manufacturer(name):
    # Quita el titular/laboratorio cuando aparece al final del nombre comercial.
    return re.sub(rf"\s+(?:{MANUFACTURERS})\s*$", "", name, flags=re.I).strip()


def clean_search_name(raw):
    raw = norm(raw).strip(" -–—")
    sm = STRENGTH_RE.search(raw)
    prefix = raw[:sm.start()] if sm else raw
    # Elimina fragmentos de presentación que a veces preceden a la fecha.
    prefix = re.sub(r"\b\d+\s*$", "", prefix).strip()
    return strip_manufacturer(prefix)


def sentence_case_name(value):
    """Primera letra en mayúscula y el resto en minúscula; conserva separadores."""
    value = norm(value)
    if not value:
        return value
    return value[0].upper() + value[1:].lower()


def normalize_for_match(value):
    value = (value or "").lower()
    value = value.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u").replace("ü", "u")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return norm(value)


@st.cache_data(ttl=86400, show_spinner=False)
def cima_search_and_detail(search_name):
    """Consulta CIMA AEMPS. Devuelve nombre oficial y principios activos, o None."""
    if not search_name:
        return None
    base = "https://cima.aemps.es/cima/rest/"
    params = urllib.parse.urlencode({"nombre": search_name, "pagina": 1})
    request = urllib.request.Request(base + "medicamentos?" + params,
                                     headers={"User-Agent": "GeneradorPauta/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        candidates = payload.get("resultados", [])
        if not candidates:
            return None
        query_norm = normalize_for_match(search_name)
        # Prefer exact base-name match, then the candidate sharing the most query tokens.
        qtokens = set(query_norm.split())
        ranked = []
        for item in candidates:
            cname = normalize_for_match(item.get("nombre", ""))
            ctokens = set(cname.split())
            overlap = len(qtokens & ctokens) / max(1, len(qtokens))
            exact = cname == query_norm
            ranked.append((1 if exact else 0, overlap, item))
        ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
        best = ranked[0]
        # Strict guard: the searched name must be present in the official
        # product name (or vice versa). Never accept a merely similar result.
        official_candidate = normalize_for_match(best[2].get("nombre", ""))
        if not query_norm or not official_candidate or not (query_norm in official_candidate or official_candidate in query_norm):
            return None
        if best[1] < 0.75:
            return None
        nregistro = best[2].get("nregistro")
        if not nregistro:
            return None
        detail_url = base + "medicamento?" + urllib.parse.urlencode({"nregistro": nregistro})
        req_detail = urllib.request.Request(detail_url,
                    headers={"User-Agent": "GeneradorPauta/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req_detail, timeout=8) as response:
            detail = json.loads(response.read().decode("utf-8"))
        ingredients = detail.get("principiosActivos") or []
        active_names = [x.get("nombre", "").strip() for x in ingredients if x.get("nombre")]
        if not active_names:
            pactivos = detail.get("pactivos", "")
            active_names = [x.strip() for x in pactivos.split(",") if x.strip()]
        if not active_names:
            return None
        # CIMA must actually identify the searched generic ingredient when the
        # input begins with an active-substance name; never accept an unrelated
        # result merely because the search endpoint returned it.
        search_norm = normalize_for_match(search_name)
        ingredient_norms = [normalize_for_match(x) for x in active_names]
        if len(search_norm.split()) == 1 and search_norm not in ingredient_norms:
            return None
        # For multiword searches, require meaningful overlap with the official
        # product name as well as the initial search ranking.
        official_norm = normalize_for_match(detail.get("nombre", best[2].get("nombre", "")))
        qtokens = set(search_norm.split())
        if len(qtokens) > 1 and len(qtokens & set(official_norm.split())) / len(qtokens) < 0.75:
            return None
        return {"official_name": detail.get("nombre", best[2].get("nombre", "")),
                "ingredients": active_names}
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError):
        return None


def extract_name_and_strength(raw):
    raw = norm(raw).strip(" -–—")
    sm = STRENGTH_RE.search(raw)
    strength = normalize_strength(sm.group("s")) if sm else ""
    if strength and re.search(r"\binhal|/\s*puls", raw, flags=re.I):
        strength = re.sub(r"/(?:inh|puls(?:aci[oó]n)?|dos(?:is)?)$", "", strength, flags=re.I)
        strength = re.sub(r"\s*(mcg|mg|g)\b", lambda m: " " + m.group(1).lower(), strength, flags=re.I).strip()
        strength += " inh"

    search_name = clean_search_name(raw)
    # First use exact, curated mappings for known brands/generics. This prevents
    # broad CIMA search results from assigning an unrelated active ingredient.
    for pattern, commercial_name, active_ingredient in BRAND_MAP:
        if re.search(pattern, search_name, flags=re.I):
            if normalize_for_match(commercial_name) == normalize_for_match(active_ingredient):
                return active_ingredient, strength
            return f"{commercial_name} ({active_ingredient})", strength

    cima = cima_search_and_detail(search_name)
    if cima:
        ingredients = cima["ingredients"]
        # Nombres preferidos para combinaciones comerciales solicitadas por la usuaria.
        preferred = {
            "atozet": "ezetimibe/atorvastatina",
            "entresto": "sacubitrilo/valsartán",
        }
        preferred_key = normalize_for_match(search_name)
        if preferred_key in preferred:
            ingredients = [preferred[preferred_key]]
        ingredient = "/".join(ingredients)
        # Si el nombre introducido (sin laboratorio) ya es el principio activo,
        # se muestra solo el principio activo. Si es una marca distinta, se conserva.
        search_norm = normalize_for_match(search_name)
        ingredient_norms = [normalize_for_match(x) for x in ingredients]
        is_generic_name = any(search_norm == x or search_norm.startswith(x + " ") for x in ingredient_norms)
        if is_generic_name:
            display_name = ingredient
        else:
            # En combinaciones comerciales también se conserva la marca si difiere.
            display_name = f"{search_name} ({ingredient})"
        return display_name, strength

    # Si parece un genérico con fabricante, se elimina el fabricante pero no se
    # afirma una identificación de CIMA que no se ha podido verificar.
    fallback_name = strip_manufacturer(search_name)
    if fallback_name:
        fallback_name = fallback_name[0].upper() + fallback_name[1:]
    return fallback_name or "Medicamento no identificado", strength

def spanish_interval(unit, number):
    u = unit.lower()
    if u.startswith(("h", "hora")):
        return "hora" if number == 1 else "horas"
    return "día" if number == 1 else "días"


def make_regimen(amount, form, interval, unit, descriptor):
    amount = amount.replace(",", ".")
    f = form.lower().replace("à", "a")
    desc = (descriptor or "").strip().lower()
    # Preserve non-tablet dosage forms and their original administration units.
    if interval is None:
        if "aplic" in f and ("segons pauta" in desc or "segun pauta" in desc):
            return "1 aplicación según pauta"
        return f"{amount} {form} {desc}".strip() if desc else f"{amount} {form}"
    n = int(interval)
    unit_es = spanish_interval(unit, n)
    is_oral_solid = any(x in f for x in ("comprim", "capsula", "càpsula"))
    if is_oral_solid and unit.lower().startswith(("h", "hora", "d", "día", "di")):
        if n == 24 or (n == 1 and unit.lower().startswith(("d", "día", "di"))):
            return f"{amount}-0-0"
        if n == 12:
            return f"{amount}-0-{amount}"
        if n == 8:
            return f"{amount}-{amount}-{amount}"
    if "gota" in f or "gote" in f:
        return f"{amount} gota cada {n} {unit_es}"
    if "aplic" in f:
        return f"{amount} aplicación cada {n} {unit_es}"
    if "sobre" in f:
        return f"{amount} sobre cada {n} {unit_es}"
    if "unitat" in f or "unidad" in f:
        return f"{amount} unidad cada {n} {unit_es}" if amount == "1" else f"{amount} unidades cada {n} {unit_es}"
    if "amp" in f or "vial" in f:
        label = "ampolla" if "amp" in f else "vial"
        if desc and desc not in ("bebible", "bevible"):
            label += " " + desc
        elif desc:
            label += " bebible"
        return f"{amount} {label} cada {n} {unit_es}"
    if "pegat" in f or "parche" in f:
        return f"{amount} parche cada {n} {unit_es}" if amount == "1" else f"{amount} parches cada {n} {unit_es}"
    if "inhal" in f:
        return f"{amount} inhalación cada {n} {unit_es}" if amount == "1" else f"{amount} inhalaciones cada {n} {unit_es}"
    return f"{amount} {form} cada {n} {unit_es}"


def parse_records(text):
    text = norm(text)
    date_matches = list(re.finditer(r"\d{2}/\d{2}/\d{4}\s*a\s*\d{2}/\d{2}/\d{4}", text, re.I))
    results = []
    name_cursor = 0
    for idx, dm in enumerate(date_matches):
        name_raw = text[name_cursor:dm.start()].strip(" -–—")
        next_date = date_matches[idx + 1].start() if idx + 1 < len(date_matches) else len(text)
        after = text[dm.end():next_date]
        dose = DOSE_RE.search(after)
        if not dose:
            # Keep the cursor after this date so the next record is not merged into this one.
            name_cursor = dm.end()
            continue
        # Stop the medication name at its own administration instruction.
        active, strength = extract_name_and_strength(name_raw)
        # Uniforme: nombre del medicamento y principio(s) activo(s) con inicial mayúscula.
        if " (" in active and active.endswith(")"):
            brand, ingredients = active.rsplit(" (", 1)
            ingredients = ingredients[:-1]
            active = f"{sentence_case_name(brand)} ({ingredients.lower()})"
        else:
            active = sentence_case_name(active)
        form = dose.group("form")
        descriptor = dose.group("descriptor") or (dose.group("according") or "")
        regimen = make_regimen(dose.group("amount"), form, dose.group("interval"), dose.group("unit"), descriptor)
        display = " ".join(x for x in (active, strength, regimen) if x).strip()
        if display:
            results.append({"display": display})
        name_cursor = dm.end() + dose.end()
    return results


def clear_all():
    # Los callbacks se ejecutan antes de volver a dibujar los widgets.
    # Así se pueden vaciar sus claves sin provocar StreamlitWidgetAlreadyInstantiatedError.
    st.session_state.source_text = ""
    st.session_state.output_text = ""

if "source_text" not in st.session_state:
    st.session_state.source_text = ""
if "output_text" not in st.session_state:
    st.session_state.output_text = ""

# Botón LIMPIAR en rojo suave para distinguirlo visualmente.
st.markdown("""
<style>
div.stButton > button[kind="secondary"] {
    border: 1px solid #d9534f;
    color: #b42318;
    background: #fff1f0;
}
div.stButton > button[kind="secondary"]:hover {
    border-color: #b42318;
    color: white;
    background: #b42318;
}
</style>
""", unsafe_allow_html=True)

source = st.text_area("Texto de medicación", key="source_text", height=240,
                      placeholder="Pega aquí el texto copiado del tratamiento...")
generate = st.button("Generar pauta", type="primary", use_container_width=True)

if generate:
    records = parse_records(source)
    if not records:
        st.error("No he reconocido medicamentos. Comprueba las fechas y la pauta de cada registro.")
    else:
        st.session_state.output_text = "\n".join(x["display"] for x in records)
        st.success(f"Se han detectado {len(records)} medicamento(s).")

if st.session_state.output_text:
    st.subheader("Resultado")
    st.text_area("Pauta", key="output_text", height=260)
    result_col1, result_col2 = st.columns(2)
    with result_col1:
        # Clipboard access must happen in the user's browser, not on Streamlit's server.
        import json
        safe_output = json.dumps(st.session_state.output_text, ensure_ascii=False)
        components.html(
            f"""<button id="copy-result" style="width:100%;padding:0.5rem 1rem;border:1px solid #999;border-radius:0.5rem;background:white;font-size:16px;cursor:pointer">COPIAR</button>
            <span id="copy-status" style="font:13px sans-serif;margin-left:8px"></span>
            <script>
            const textToCopy = {safe_output};
            document.getElementById('copy-result').addEventListener('click', async () => {{
              const status = document.getElementById('copy-status');
              try {{
                await navigator.clipboard.writeText(textToCopy);
                status.textContent = 'Copiado';
              }} catch (e) {{
                const area = document.createElement('textarea');
                area.value = textToCopy;
                document.body.appendChild(area);
                area.select();
                const ok = document.execCommand('copy');
                area.remove();
                status.textContent = ok ? 'Copiado' : 'Selecciona el texto y copia manualmente';
              }}
            }});
            </script>""",
            height=42,
        )
    with result_col2:
        st.button("LIMPIAR", type="secondary", use_container_width=True,
                  on_click=clear_all)
    st.caption("Los comprimidos y cápsulas se convierten a desayuno-almuerzo-cena cuando la frecuencia lo permite. Otras presentaciones conservan su unidad e intervalo.")
