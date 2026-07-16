import time
import json
import random
import pandas as pd
from config import LATLONG_CSV, EXTERNAL_ID_CSV, IG_APP_ID

# Faz a chamada de dentro da propria pagina do instagram.com (mesma origem),
# levando os cookies da sessao E o header X-IG-App-ID que a API web exige.
# Isso e MUITO mais confiavel do que abrir a URL e ler a tag <pre>.
FETCH_SCRIPT = r"""
const url = arguments[0];
const appId = arguments[1];
const cb = arguments[arguments.length - 1];
fetch(url, {
  method: 'GET',
  headers: {
    'X-IG-App-ID': appId,
    'X-Requested-With': 'XMLHttpRequest',
    'Accept': '*/*'
  },
  credentials: 'include'
})
.then(r => r.text().then(t => cb({ok: r.ok, status: r.status, body: t})))
.catch(e => cb({ok: false, status: -1, body: String(e)}));
"""


def _location_search(driver, latitude, longitude):
    """Chama o endpoint location_search e devolve o JSON (ou lanca erro claro)."""
    url = f"https://www.instagram.com/location_search/?latitude={latitude}&longitude={longitude}"
    driver.set_script_timeout(30)
    res = driver.execute_async_script(FETCH_SCRIPT, url, IG_APP_ID)
    body = res.get("body", "") or ""

    if not res.get("ok"):
        raise RuntimeError(f"HTTP {res.get('status')} -> {body[:180]}")

    try:
        return json.loads(body)
    except json.JSONDecodeError:
        low = body.lstrip().lower()
        if low.startswith("<!doctype") or "loginform" in low or "/accounts/login" in low:
            raise RuntimeError("Instagram devolveu tela de login (sessao invalida/expirada).")
        raise RuntimeError(f"Resposta nao-JSON: {body[:180]}")


def fetch_external_ids(driver):
    """
    Le latitude/longitude do CSV, busca os venues de cada ponto e salva os
    external_ids (sem duplicar) sobrescrevendo o external_id.csv.
    """
    latlong_data = pd.read_csv(LATLONG_CSV)
    external_ids = set()

    for _, row in latlong_data.iterrows():
        latitude, longitude = row["latitude"], row["longitude"]
        print(f"🌍 Buscando venues em lat={latitude}, lng={longitude}")
        try:
            data = _location_search(driver, latitude, longitude)
            venues = data.get("venues", [])
            if not venues:
                print("   ⚠️ Nenhum venue retornado para este ponto.")
            for venue in venues:
                ext = venue.get("external_id")
                name = venue.get("name", "")
                if ext and ext not in external_ids:
                    external_ids.add(ext)
                    print(f"   📍 {ext}  {name}")
        except Exception as e:
            print(f"   ❌ Erro nesse ponto: {e}")

        time.sleep(random.uniform(3, 6))  # espera aleatoria p/ evitar bloqueio

    if external_ids:
        pd.DataFrame({"external_id": list(external_ids)}).to_csv(EXTERNAL_ID_CSV, index=False)
        print(f"✅ {len(external_ids)} external_ids salvos em {EXTERNAL_ID_CSV} (arquivo sobrescrito).")
    else:
        print("🔍 Nenhum external_id encontrado. "
              "(Confirme que voce esta logado — sem sessao o endpoint nao responde.)")

    return external_ids
