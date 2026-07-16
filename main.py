import time
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import WebDriverException
from config import CHROMEDRIVER_PATH
from auth import login_instagram
from crawler import fetch_external_ids
from storage import navigate_and_download_images


def check_internet():
    """Verifica conexao com a internet."""
    try:
        requests.get("https://www.google.com", timeout=5)
        return True
    except requests.RequestException:
        return False


def configure_driver():
    """Configura e inicia o Chrome via Selenium."""
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    service = Service(executable_path=CHROMEDRIVER_PATH)

    attempt = 0
    while True:
        try:
            driver = webdriver.Chrome(service=service, options=options)
            driver.set_script_timeout(30)
            # esconde o navigator.webdriver (ajuda a nao ser flagado como bot)
            try:
                driver.execute_cdp_cmd(
                    "Page.addScriptToEvaluateOnNewDocument",
                    {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"},
                )
            except Exception:
                pass
            return driver
        except WebDriverException as e:
            wait_time = min(2 ** attempt, 60)
            print(f"⚠️ Erro ao iniciar o WebDriver: {e}. Tentando de novo em {wait_time}s...")
            time.sleep(wait_time)
            attempt += 1


def main():
    # 1) internet
    attempt = 0
    while not check_internet():
        wait_time = min(2 ** attempt, 60)
        print(f"❌ Sem conexao com a internet. Tentando de novo em {wait_time}s...")
        time.sleep(wait_time)
        attempt += 1

    # 2) navegador
    driver = configure_driver()

    try:
        # 3) LOGIN MANUAL (abre a pagina, espera voce logar, ENTER, salva cookie)
        login_instagram(driver)

        # 4) lat/long -> external_ids
        fetch_external_ids(driver)

        # 5) abre cada place e baixa as imagens
        navigate_and_download_images(driver)

    except WebDriverException as e:
        print(f"⚠️ Erro no WebDriver durante a execucao: {e}")
    finally:
        input("\n✅ Processo finalizado. Pressione ENTER para fechar o navegador... ")
        print("🚪 Encerrando o navegador...")
        driver.quit()


if __name__ == "__main__":
    main()
