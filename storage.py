import os
import time
import json
import random
import requests
import pandas as pd
from config import (IMAGE_DIR, EXTERNAL_ID_CSV, INSTAGRAM_URL, IG_APP_ID,
                    LOCATION_MAX_PAGES, LOCATION_TAB)

# baixar do CDN sem um Referer valido as vezes retorna 403
REQ_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Referer": "https://www.instagram.com/",
}

# ---------------------------------------------------------------------------
# Chamada da API interna de midia da location.
# A pagina renderizada (explore/locations/{id}/) hoje da "Something went wrong",
# entao pegamos as fotos direto do endpoint que o proprio app web usa por baixo:
#   POST /api/v1/locations/{id}/sections/
# feita de dentro da pagina do instagram.com (mesma origem -> leva os cookies)
# com o header X-IG-App-ID e o X-CSRFToken (lido do cookie csrftoken).
# ---------------------------------------------------------------------------
SECTIONS_SCRIPT = r"""
const locId  = arguments[0];
const appId  = arguments[1];
const tab    = arguments[2];
const maxId  = arguments[3];
const page   = arguments[4];
const nextIds = arguments[5];
const cb = arguments[arguments.length - 1];

function getCookie(name){
  const m = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
  return m ? m.pop() : '';
}

const body = new URLSearchParams();
body.append('tab', tab);
if (page)   body.append('page', page);
if (maxId)  body.append('max_id', maxId);
if (nextIds) body.append('next_media_ids', nextIds);

fetch('https://www.instagram.com/api/v1/locations/' + locId + '/sections/', {
  method: 'POST',
  headers: {
    'X-IG-App-ID': appId,
    'X-CSRFToken': getCookie('csrftoken'),
    'X-Requested-With': 'XMLHttpRequest',
    'Content-Type': 'application/x-www-form-urlencoded',
    'Accept': '*/*'
  },
  credentials: 'include',
  body: body.toString()
})
.then(r => r.text().then(t => cb({ok: r.ok, status: r.status, body: t})))
.catch(e => cb({ok: false, status: -1, body: String(e)}));
"""


def _best_candidate(m):
    """Melhor URL de imagem (maior resolucao) de um objeto de midia."""
    cands = ((m.get("image_versions2") or {}).get("candidates")) or []
    return cands[0].get("url") if cands else None


def _media_images(media):
    """URLs de imagem de um post (trata carrossel e post unico)."""
    urls = []
    carousel = media.get("carousel_media")
    if carousel:
        for c in carousel:
            u = _best_candidate(c)
            if u:
                urls.append(u)
    else:
        u = _best_candidate(media)
        if u:
            urls.append(u)
    return urls


def _iter_media_objs(node):
    """
    Percorre o JSON e coleta objetos que sao 'media' de post.
    Para de descer ao achar um media (nao entra no carrossel dele aqui).
    """
    found = []

    def walk(o):
        if isinstance(o, dict):
            if "image_versions2" in o:
                found.append(o)
                return
            if isinstance(o.get("media"), dict):
                found.append(o["media"])
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(node)
    return found


def fetch_location_medias(driver, location_id, max_pages=LOCATION_MAX_PAGES, tab=LOCATION_TAB):
    """
    Puxa a midia de uma location pela API interna, com paginacao.
    Retorna lista de dicts: {"code": <shortcode>, "image_urls": [...]}.
    """
    driver.set_script_timeout(40)
    medias = []
    seen = set()
    max_id, page, next_ids = "", "", ""

    for _ in range(max_pages):
        res = driver.execute_async_script(
            SECTIONS_SCRIPT, str(location_id), IG_APP_ID, tab, max_id, str(page), next_ids
        )
        body = res.get("body", "") or ""

        if not res.get("ok"):
            low = body.lstrip().lower()
            if res.get("status") in (401, 403) or "login_required" in low or "/accounts/login" in low:
                raise RuntimeError(f"sessao expirada / login exigido (HTTP {res.get('status')}).")
            raise RuntimeError(f"HTTP {res.get('status')} -> {body[:160]}")

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            raise RuntimeError(f"resposta nao-JSON: {body[:160]}")

        for media in _iter_media_objs(data.get("sections", data)):
            key = media.get("code") or media.get("id")
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            imgs = _media_images(media)
            if imgs:
                medias.append({"code": media.get("code"), "image_urls": imgs})

        if not data.get("more_available"):
            break
        page = data.get("next_page") or ""
        max_id = data.get("max_id") or data.get("next_max_id") or ""
        nmi = data.get("next_media_ids")
        next_ids = json.dumps(nmi) if nmi else ""
        time.sleep(random.uniform(2, 4))

    return medias


def download_location_medias(external_id, medias):
    """Baixa as imagens de uma location e grava um .txt com os links por imagem."""
    output_dir = os.path.join(IMAGE_DIR, str(external_id))
    os.makedirs(output_dir, exist_ok=True)
    existing = set(os.listdir(output_dir))
    saved = 0

    for m in medias:
        code = m.get("code") or ""
        post_url = f"https://www.instagram.com/p/{code}/" if code else "Desconhecido"
        for i, url in enumerate(m.get("image_urls", [])):
            base = code if code else str(abs(hash(url)) % (10 ** 12))
            name = f"{base}_{i}.jpg"
            if name in existing:
                continue
            path = os.path.join(output_dir, name)
            try:
                r = requests.get(url, headers=REQ_HEADERS, timeout=20)
                r.raise_for_status()
                with open(path, "wb") as f:
                    f.write(r.content)
                with open(path + ".txt", "w") as t:
                    t.write(f"Location ID: {external_id}\n")
                    t.write(f"Location URL: https://www.instagram.com/explore/locations/{external_id}/\n")
                    t.write(f"Post URL: {post_url}\n")
                    t.write(f"Image URL: {url}\n")
                existing.add(name)
                saved += 1
                print(f"      ✅ {name}")
            except Exception as e:
                print(f"      ❌ falha ao baixar {url[:70]}: {e}")

    print(f"   📦 {saved} imagens novas salvas em {output_dir}")
    return saved


def navigate_and_download_images(driver):
    """
    Para cada external_id (place): puxa a midia pela API interna e baixa as fotos.
    Nao depende mais da pagina renderizada (que da 'Something went wrong').
    """
    external_ids = pd.read_csv(EXTERNAL_ID_CSV)["external_id"]
    total = len(external_ids)

    # a API precisa ser chamada estando na origem instagram.com
    if "instagram.com" not in (driver.current_url or ""):
        driver.get(INSTAGRAM_URL)
        time.sleep(2)

    for idx, external_id in enumerate(external_ids, 1):
        print(f"\n🔗 [{idx}/{total}] Location {external_id} "
              f"(https://www.instagram.com/explore/locations/{external_id}/)")
        try:
            medias = fetch_location_medias(driver, external_id)
        except RuntimeError as e:
            msg = str(e)
            print(f"   ❌ {msg}")
            if "sessao expirada" in msg:
                print("   🔒 Rode de novo e refaca o login. Interrompendo aqui.")
                break
            continue
        except Exception as e:
            print(f"   ❌ Erro inesperado: {e}")
            continue

        if not medias:
            print("   ⚠️ Nenhuma midia (location vazia/privada ou sem posts publicos).")
        else:
            print(f"   🖼️  {len(medias)} posts encontrados.")
            download_location_medias(external_id, medias)

        time.sleep(random.uniform(4, 8))  # respiro entre locations p/ evitar bloqueio
