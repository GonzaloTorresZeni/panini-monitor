import os
import time
import json
import requests
import hashlib
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from PIL import Image
import pytesseract
import difflib

TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')
MELI_URL = "https://www.mercadolibre.com.ar/tienda/panini"

STATE_FILE = "panini_state.json"
SCREENSHOT_FILE = "panini_screenshot.png"

def send_telegram_message(message):
    url = "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    try:
        requests.post(url, json=payload, timeout=10)
        print("Mensaje enviado a Telegram")
    except Exception as e:
        print("Error Telegram: " + str(e))

def get_chrome_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0")
    
    chrome_paths = [
        "/usr/bin/chromium-browser",
        "/usr/bin/chromium",
        "/snap/bin/chromium",
        "/usr/bin/google-chrome",
    ]
    
    chrome_binary = None
    for path in chrome_paths:
        if os.path.exists(path):
            chrome_binary = path
            print("Chrome: " + path)
            break
    
    if chrome_binary:
        chrome_options.binary_location = chrome_binary
    
    driver = webdriver.Chrome(options=chrome_options)
    return driver

def take_screenshot(driver):
    try:
        driver.save_screenshot(SCREENSHOT_FILE)
        print("Screenshot ok")
        return SCREENSHOT_FILE
    except Exception as e:
        print("Error: " + str(e))
        return None

def extract_text_from_image(image_path):
    try:
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img, lang='spa')
        print("OCR ok")
        return text
    except Exception as e:
        print("OCR error: " + str(e))
        return ""

def calculate_image_hash(image_path):
    try:
        with Image.open(image_path) as img:
            img.thumbnail((256, 256))
            return hashlib.md5(img.tobytes()).hexdigest()
    except Exception as e:
        print("Hash error: " + str(e))
        return None

def load_previous_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"text": "", "hash": None}
    return {"text": "", "hash": None}

def save_state(text, img_hash):
    state = {
        "text": text,
        "hash": img_hash,
        "timestamp": datetime.now().isoformat()
    }
    try:
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        print("State saved")
    except Exception as e:
        print("Save error: " + str(e))

def compare_changes(old_text, new_text, old_hash, new_hash):
    text_changed = old_text != new_text
    visual_changed = old_hash != new_hash
    
    diff_lines = []
    if old_text and new_text:
        old_lines = old_text.split('\n')
        new_lines = new_text.split('\n')
        differ = difflib.unified_diff(old_lines, new_lines, lineterm='')
        diff = list(differ)
        diff_lines = [line for line in diff if line.startswith('+') or line.startswith('-')]
    
    return {"text_changed": text_changed, "visual_changed": visual_changed, "diff_lines": diff_lines}

def format_alert(changes, has_previous):
    if not has_previous:
        return "MONITOR INICIADO\nTienda bajo monitoreo\nHora: " + datetime.now().strftime('%H:%M:%S')
    
    if not (changes.get("text_changed") or changes.get("visual_changed")):
        return None
    
    msg = "CAMBIOS EN PANINI\nHora: " + datetime.now().strftime('%H:%M:%S') + "\n"
    
    if changes.get("visual_changed"):
        msg += "Cambios visuales\n"
    
    if changes.get("text_changed"):
        msg += "Cambios contenido\n"
    
    return msg

def monitor_panini():
    print("Monitoreo iniciado")
    
    driver = None
    try:
        previous_state = load_previous_state()
        old_text = previous_state.get("text", "")
        old_hash = previous_state.get("hash")
        has_previous = bool(old_text or old_hash)
        
        print("Abriendo sitio")
        driver = get_chrome_driver()
        driver.get(MELI_URL)
        time.sleep(3)
        
        screenshot_path = take_screenshot(driver)
        if not screenshot_path:
            raise Exception("No screenshot")
        
        new_text = extract_text_from_image(screenshot_path)
        new_hash = calculate_image_hash(screenshot_path)
        
        print("Caracteres: " + str(len(new_text)))
        
        if has_previous:
            changes = compare_changes(old_text, new_text, old_hash, new_hash)
            if changes["text_changed"] or changes["visual_changed"]:
                print("CAMBIOS")
                alert = format_alert(changes, has_previous)
                if alert:
                    send_telegram_message(alert)
        else:
            print("Primera vez")
            send_telegram_message("MONITOR INICIADO")
        
        save_state(new_text, new_hash)
        
    except Exception as e:
        print("Error: " + str(e))
        send_telegram_message("Error: " + str(e)[:50])
    finally:
        if driver:
            driver.quit()

if __name__ == "__main__":
    monitor_panini()
