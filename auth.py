import json
import os
import time
from config import INSTAGRAM_URL, COOKIES_FILE


def is_logged_in(driver):
    """
    Detecta login pela presenca do cookie de sessao do Instagram.
    Nao depende de HTML/classes (que a Meta muda toda hora).
    """
    names = {c["name"] for c in driver.get_cookies()}
    return "ds_user_id" in names or "sessionid" in names


def carregar_cookies(driver):
    """Aplica os cookies salvos na sessao atual do navegador."""
    if not os.path.exists(COOKIES_FILE):
        return False

    with open(COOKIES_FILE, "r") as f:
        cookies = json.load(f)

    added = 0
    for cookie in cookies:
        # o Selenium rejeita alguns valores de sameSite / expiry
        cookie.pop("sameSite", None)
        if "expiry" in cookie:
            try:
                cookie["expiry"] = int(cookie["expiry"])
            except (TypeError, ValueError):
                cookie.pop("expiry", None)
        try:
            driver.add_cookie(cookie)
            added += 1
        except Exception:
            # tenta de novo sem o domain (as vezes bate mismatch)
            cookie.pop("domain", None)
            try:
                driver.add_cookie(cookie)
                added += 1
            except Exception:
                pass

    print(f"✅ {added} cookies carregados de {COOKIES_FILE}.")
    return added > 0


def salvar_cookies(driver):
    """Grava os cookies da sessao logada em disco."""
    cookies = driver.get_cookies()
    with open(COOKIES_FILE, "w") as f:
        json.dump(cookies, f, indent=2)
    print(f"💾 Cookies salvos em {COOKIES_FILE} ({len(cookies)} itens).")


def login_instagram(driver):
    """
    LOGIN MANUAL (o que voce pediu):
      1. Abre o Instagram no navegador.
      2. Tenta restaurar a sessao pelos cookies salvos.
      3. Se NAO estiver logado, espera VOCE logar na janela do Chrome.
      4. Voce pressiona ENTER aqui no terminal.
      5. O script CONFIRMA que o login deu certo, salva os cookies e so
         entao prossegue. (Se nao detectar login, ele pede pra tentar de novo.)
    """
    driver.get(INSTAGRAM_URL)
    time.sleep(2)

    # 1) Tenta reaproveitar cookies salvos de execucoes anteriores
    if carregar_cookies(driver):
        driver.get(INSTAGRAM_URL)   # recarrega para os cookies valerem
        time.sleep(3)
        if is_logged_in(driver):
            print("✅ Sessao restaurada pelos cookies salvos!")
            resp = input("Usar esta conta salva? (s = sim / n = logar de novo): ").strip().lower()
            if resp == "s":
                return
            print("➡️  Ok, faca login com outra conta na janela do navegador.")
        else:
            print("⚠️ Cookies expiraram — precisa logar manualmente de novo.")

    # 2) Login manual
    driver.get(INSTAGRAM_URL)
    print("\n" + "=" * 62)
    print("🔐 LOGIN MANUAL")
    print("Na janela do Chrome que abriu:")
    print("  1. Faca login normalmente (usuario, senha, e o 2FA se pedir).")
    print("  2. Espere carregar o feed / sua pagina inicial.")
    print("  3. Volte AQUI no terminal e pressione ENTER.")
    print("=" * 62)

    while True:
        input("⏳ Depois de logar no navegador, pressione ENTER aqui... ")
        if is_logged_in(driver):
            print("✅ Login detectado!")
            break
        print("❌ Ainda nao detectei a sessao logada. "
              "Confirme que o feed carregou de verdade e pressione ENTER de novo.")

    # 3) Salva os cookies SO depois de confirmar o login
    salvar_cookies(driver)
