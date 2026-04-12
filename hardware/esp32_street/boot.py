"""
boot.py — ESP32 Street parking (MicroPython)
Upload to the ESP32 that serves Side Street parking only.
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

    print("[WiFi] Connecting to {}...".format(WIFI_SSID))
    wlan.connect(WIFI_SSID, WIFI_PASSWORD)

    timeout = 20
    while not wlan.isconnected() and timeout > 0:
        time.sleep(1)
        timeout -= 1
        print("[WiFi] Waiting... ({}s)".format(20 - timeout))

    if wlan.isconnected():
        print("[WiFi] Connected! IP:", wlan.ifconfig()[0])
    else:
        print("[WiFi] Connection failed!")

    return wlan


wlan = connect_wifi()
