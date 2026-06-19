import os
import time
import json
import requests
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import pytesseract
from PIL import Image
import hashlib

# Variables de Telegram
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')
MELI_URL = "https://www.mercadolibre.com.ar/tienda/panini"

# Archivo para almacenar estado anterior
STATE_FILE = "panini_state.json"

def send_telegram_message(message):
    """Envía un mensaje a Telegram"""
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    try:
        requests.post(url, json=payload, timeout=10)
        print(f"✓ Mensaje enviado a Telegram: {message[:50]}...")
    except Exception as e:
        print(f"✗ Error enviando a Telegram: {e}")

def get_chrome_driver():
    """Configura y retorna un driver de Chrome"""
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    
    driver = webdriver.Chrome(options=chrome_options)
    return driver

def extract_products(driver):
    """Extrae información de productos de la página"""
    try:
        # Espera a que carguen los productos
        WebDriverWait(driver, 10).until(
            EC.presence_of_all_elements_located((By.CLASS_NAME, "poly-component"))
        )
        time.sleep(2)  # Espera adicional para asegurar carga completa
        
        products = []
        
        # Busca los contenedores de productos
        product_containers = driver.find_elements(By.CLASS_NAME, "poly-component")
        
        for container in product_containers:
            try:
                # Extrae título
                title_elem = container.find_element(By.CLASS_NAME, "poly-title")
                title = title_elem.text.strip()
                
                # Extrae precio
                price_elem = container.find_element(By.CLASS_NAME, "poly-price__current")
                price = price_elem.text.strip()
                
                # Intenta extraer información de disponibilidad
                try:
                    stock_elem = container.find_element(By.CLASS_NAME, "poly-stock")
                    stock = stock_elem.text.strip()
                except:
                    stock = "Sin info"
                
                products.append({
                    "title": title,
                    "price": price,
                    "stock": stock
                })
            except Exception as e:
                print(f"Error extrayendo producto individual: {e}")
                continue
        
        return products
    except Exception as e:
        print(f"Error en extract_products: {e}")
        return []

def take_screenshot(driver, filename="panini_screenshot.png"):
    """Toma screenshot de la página"""
    try:
        driver.save_screenshot(filename)
        return filename
    except Exception as e:
        print(f"Error tomando screenshot: {e}")
        return None

def load_previous_state():
    """Carga el estado anterior desde archivo"""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"products": [], "timestamp": None, "count": 0}
    return {"products": [], "timestamp": None, "count": 0}

def save_state(products):
    """Guarda el estado actual en archivo"""
    state = {
        "products": products,
        "timestamp": datetime.now().isoformat(),
        "count": len(products)
    }
    try:
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error guardando estado: {e}")

def compare_products(old_products, new_products):
    """Compara productos antiguos vs nuevos y detecta cambios"""
    changes = {
        "new": [],
        "removed": [],
        "price_changed": [],
        "total_change": False
    }
    
    old_count = len(old_products)
    new_count = len(new_products)
    
    # Crea diccionarios para comparación fácil
    old_dict = {p["title"]: p for p in old_products}
    new_dict = {p["title"]: p for p in new_products}
    
    # Detecta productos nuevos
    for title, product in new_dict.items():
        if title not in old_dict:
            changes["new"].append(product)
    
    # Detecta productos removidos
    for title, product in old_dict.items():
        if title not in new_dict:
            changes["removed"].append(product)
    
    # Detecta cambios de precio
    for title in old_dict:
        if title in new_dict:
            if old_dict[title]["price"] != new_dict[title]["price"]:
                changes["price_changed"].append({
                    "title": title,
                    "old_price": old_dict[title]["price"],
                    "new_price": new_dict[title]["price"]
                })
    
    # Detecta cambio en cantidad total
    if old_count != new_count:
        changes["total_change"] = True
    
    return changes

def format_alert(changes, old_count, new_count):
    """Formatea el mensaje de alerta"""
    if not any([changes["new"], changes["removed"], changes["price_changed"], changes["total_change"]]):
        return None
    
    message = f"🔔 <b>CAMBIOS EN TIENDA PANINI</b>\n"
    message += f"⏰ {datetime.now().strftime('%H:%M:%S')}\n\n"
    
    # Cambio en cantidad total
    if changes["total_change"]:
        message += f"📊 <b>Cantidad de productos:</b> {old_count} → {new_count}\n"
        if new_count > old_count:
            message += f"   ✅ <b>+{new_count - old_count} nuevos</b>\n"
        else:
            message += f"   ❌ <b>-{old_count - new_count} removidos</b>\n"
        message += "\n"
    
    # Productos nuevos
    if changes["new"]:
        message += f"✨ <b>NUEVOS PRODUCTOS ({len(changes['new'])}):</b>\n"
        for product in changes["new"]:
            message += f"  • {product['title']}\n"
            message += f"    ${product['price']}\n"
        message += "\n"
    
    # Productos removidos
    if changes["removed"]:
        message += f"🗑️ <b>REMOVIDOS ({len(changes['removed'])}):</b>\n"
        for product in changes["removed"]:
            message += f"  • {product['title']}\n"
        message += "\n"
    
    # Cambios de precio
    if changes["price_changed"]:
        message += f"💰 <b>CAMBIOS DE PRECIO ({len(changes['price_changed'])}):</b>\n"
        for change in changes["price_changed"]:
            message += f"  • {change['title']}\n"
            message += f"    {change['old_price']} → {change['new_price']}\n"
        message += "\n"
    
    return message

def monitor_panini():
    """Función principal de monitoreo"""
    print(f"\n{'='*60}")
    print(f"Monitoreo Panini - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}")
    
    driver = None
    try:
        # Carga estado anterior
        previous_state = load_previous_state()
        old_products = previous_state.get("products", [])
        old_count = previous_state.get("count", 0)
        
        print(f"📦 Productos anteriores: {old_count}")
        
        # Abre navegador y navega a la tienda
        print(f"🌐 Abriendo {MELI_URL}...")
        driver = get_chrome_driver()
        driver.get(MELI_URL)
        
        # Extrae productos nuevos
        print("🔍 Extrayendo productos...")
        new_products = extract_products(driver)
        new_count = len(new_products)
        
        print(f"📦 Productos encontrados: {new_count}")
        
        # Compara con estado anterior
        if old_count > 0:
            changes = compare_products(old_products, new_products)
            
            # Si hay cambios, envía alerta
            if changes["total_change"] or changes["new"] or changes["removed"] or changes["price_changed"]:
                alert = format_alert(changes, old_count, new_count)
                if alert:
                    print("⚠️ CAMBIOS DETECTADOS")
                    print(alert)
                    send_telegram_message(alert)
            else:
                print("✓ Sin cambios")
        else:
            print("ℹ️ Primera ejecución, guardando estado base...")
            initial_msg = f"🟢 Monitor iniciado\n📦 Productos encontrados: {new_count}\n⏰ {datetime.now().strftime('%H:%M:%S')}"
            send_telegram_message(initial_msg)
        
        # Guarda estado actual
        save_state(new_products)
        
    except Exception as e:
        print(f"❌ Error: {e}")
        error_msg = f"❌ Error en monitoreo Panini:\n{str(e)}\n⏰ {datetime.now().strftime('%H:%M:%S')}"
        send_telegram_message(error_msg)
    finally:
        if driver:
            driver.quit()
        print(f"{'='*60}\n")

if __name__ == "__main__":
    monitor_panini()
