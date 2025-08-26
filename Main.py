from microdot import Microdot, Response, send_file
import network, time, _thread
from machine import Pin, SoftI2C, ADC
import bme280
import hcsr04

# ==========================
# PIN SETUP (ESP32)
# ==========================
led_red = Pin(15, Pin.OUT, value=0)
led_yellow = Pin(4, Pin.OUT, value=0)
led_green = Pin(16, Pin.OUT, value=0)

# ==========================
# SENSOR BME280 (I2C)
# ==========================
i2c = SoftI2C(scl=Pin(22), sda=Pin(21))
try:
    bme = bme280.BME280(i2c=i2c)
    print("BME280 detected!")
except Exception as e_bme:
    print("Error BME280 init:", e_bme)
    bme = None

# ==========================
# SENSOR ULTRASONIK HC-SR04
# ==========================
# Timeout diperpanjang agar jarak sampai ~5 m bisa terbaca
ultra = hcsr04.HCSR04(trigger_pin=12, echo_pin=13, echo_timeout_us=50000)

# ==========================
# SENSOR GAS MQ-135
# ==========================
mq135 = ADC(Pin(34))      # ADC pin untuk MQ-135
mq135.atten(ADC.ATTN_11DB) # Rentang pembacaan: 0-3.6V

# ==========================
# VARIABEL GLOBAL
# ==========================
state = {
    "temp": None,
    "press": None,
    "altitude": None,
    "distance": None,
    "gas": None,
    "led_red": False,
    "led_yellow": False,
    "led_green": False
}

# ==========================
# WIFI
# ==========================
SSID = "BOE-"
PASSWORD = ""

# ==========================
# KONVERSI TEKANAN KE ALTITUDE
# ==========================
def pressure_to_altitude(p_hpa, p0=1013.25):
    try:
        p = float(p_hpa.replace("hPa","")) if isinstance(p_hpa, str) else float(p_hpa)
        altitude = 44330 * (1 - (p / p0) ** 0.1903)
        return round(altitude, 2)
    except:
        return None

# ==========================
# KONEKSI WIFI
# ==========================
def connect_wifi(ssid, password):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(ssid, password)
        print("Mencoba koneksi WiFi...")
        max_wait = 20
        while max_wait > 0:
            if wlan.isconnected():
                break
            print("Menunggu koneksi...")
            time.sleep(1)
            max_wait -= 1

    if wlan.isconnected():
        ip = wlan.ifconfig()[0]
        print("WiFi terhubung! IP:", ip)
        return ip
    else:
        raise RuntimeError("Gagal konek WiFi")

# ==========================
# LOOP SENSOR
# ==========================
def sensor_loop():
    global state
    while True:
        try:
            # ===== BME280 =====
            if bme:
                try:
                    t, p, _ = bme.values
# Hilangkan huruf satuan di belakang (C, hPa)
                    state["temp"] = t.replace("C", "").strip()
                    state["press"] = p.replace("hPa", "").strip()
                    state["altitude"] = pressure_to_altitude(p)
                except Exception as e_bme_loop:
                    print("Error baca BME280:", e_bme_loop)
                    state["temp"] = state["press"] = state["altitude"] = None
            else:
                state["temp"] = state["press"] = state["altitude"] = None

            # ===== HC-SR04 =====
            try:
                jarak = ultra.distance_cm()
                if jarak is not None:
                    state["distance"] = round(jarak, 1)
                else:
                    state["distance"] = None
            except Exception as e_ultra:
                print("Error HC-SR04:", e_ultra)
                state["distance"] = None

            # ===== MQ-135 =====
            try:
                state["gas"] = mq135.read()
            except Exception as e_gas:
                print("Error MQ-135:", e_gas)
                state["gas"] = None

            # ===== DEBUG PRINT =====
            print("Temp:", state["temp"], 
                  "Press:", state["press"], 
                  "Alt:", state["altitude"], "m",
                  "Dist:", state["distance"], "cm", 
                  "Gas:", state["gas"])
        except Exception as e_loop:
            print("Error loop sensor:", e_loop)
        time.sleep(2)

# ==========================
# WEB SERVER
# ==========================
app = Microdot()
Response.default_content_type = "text/html"

@app.route('/')
def index(request):
    try:
        return send_file("/template/Dashboard.html")
    except Exception as e:
        return f"<h1>Error load HTML: {e}</h1>"

@app.route("/data")
def data(request):
    return {
        "temp": state["temp"],
        "press": state["press"],
        "altitude": state["altitude"],
        "distance": state["distance"],
        "gas": state["gas"],
        "led_red": state["led_red"],
        "led_yellow": state["led_yellow"],
        "led_green": state["led_green"]
    }

@app.route("/led/<name>/<action>")
def led_control(request, name, action):
    value = 1 if action.lower() == "on" else 0
    if name.lower() == "red":
        state["led_red"] = bool(value)
        led_red.value(value)
    elif name.lower() == "yellow":
        state["led_yellow"] = bool(value)
        led_yellow.value(value)
    elif name.lower() == "green":
        state["led_green"] = bool(value)
        led_green.value(value)
    else:
        return {"status": "error", "message": "LED tidak dikenal"}

    print("Kontrol LED:", name, "=>", action)
    return {"status": "ok", "led": name, "value": action}

# ==========================
# MAIN
# ==========================
def main():
    try:
        ip_address = connect_wifi(SSID, PASSWORD)
        _thread.start_new_thread(sensor_loop, ())
        app.run(host="0.0.0.0", port=80)
    except Exception as e_main:
        print("Error main:", e_main)

if __name__ == '__main__':
    main()
