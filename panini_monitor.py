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
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    try:
        requests.post(url, json=payload, timeout=10)
        print("Mensaje enviado a Telegram")
    except Exception as e:
        print(f"Error Telegram: {e}")

def get_chrome_driver():
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
    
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
            print(f"Chrome encontrado: {path}")
            break
    
    if chrome_binary:
        chrome_options.binary_location = chrome_binary
    
    driver = webdriver.Chrome(options=chrome_options)
    return driver

def take_screenshot(driver, filename=SCREENSHOT_FILE):
    try:
        driver.save_screenshot(filename)
        print(f"Screenshot guardado: {filename}")
        return filename
    except Exception as e:
        print(f"Error screenshot: {e}")
        return None

def extract_text_from_image(image_path):
    try:
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img, lang='spa')
        print("Texto extraido con OCR")
        return text
    except Exception as e:
        print(f"Error OCR: {e}")
        return ""

def calculate_image_hash(image_path):
    try:
        with Image.open(image_path) as img:
            img.thumbnail((256, 256))
            return hashlib.md5(img.tobytes()).hexdigest()
    except Exception as e:
        print(f"Error hash: {e}")
        return None

def load_previous_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {"text": "", "hash": None, "timestamp": None}
    return {"text": "", "hash": None, "timestamp": None}

def save_state(text, image_hash):
    state = {
        "text": text,
        "hash": image_hash,
        "timestamp": datetime.now().isoformat()
    }
    try:
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        print("Estado guardado")
    except Exception as e:
        print(f"Error guardando: {e}")

def compare_changes(old_text, new_text, old_hash, new_hash):
    changes = {
