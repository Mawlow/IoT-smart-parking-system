"""
boot.py - ESP32 Unit 2 (Building C + Street Parking)
Connects to Wi-Fi on startup.
Upload this to ESP32 Unit 2 via Thonny IDE.
"""

import network
import time

WIFI_SSID = "YOUR_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if wlan.isconnected():
        print("[WiFi] Already connected:", wlan.ifconfig())
        return wlan

    print(f"[WiFi] Connecting to {WIFI_SSID}...")
    wlan.connect(WIFI_SSID, WIFI_PASSWORD)

    timeout = 20
    while not wlan.isconnected() and timeout > 0:
        time.sleep(1)
        timeout -= 1
        print(f"[WiFi] Waiting... ({20 - timeout}s)")

    if wlan.isconnected():
        print("[WiFi] Connected!")
        print("[WiFi] IP:", wlan.ifconfig()[0])
    else:
        print("[WiFi] Connection failed!")

    return wlan


wlan = connect_wifi()
