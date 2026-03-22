/*
 * ESP32 Unit 1 — Building A + Building B (Arduino / C++)
 * Mirrors hardware/esp32_unit1/main.py — pins and behavior aligned for instructor demo.
 *
 * Libraries: ArduinoJson (v6), ESP32Servo
 * Board: ESP32 (Espressif core)
 */

#include <stdio.h>
#include <string.h>
#include <math.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClient.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>

// ─── WiFi (edit before upload) ───────────────────────────────────────────
const char *WIFI_SSID = "YOUR_WIFI_SSID";
const char *WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// ─── Server (edit to match your Flask PC IP) ─────────────────────────────
const char *SERVER_URL = "http://192.168.1.13:5000";

const int DEVICE_ID = 1;
const unsigned long POLL_INTERVAL_MS = 3000;
const float DETECTION_THRESHOLD_CM = 10.0f;
const float MIN_VALID_DISTANCE_CM = 2.0f;
const unsigned long EXIT_COOLDOWN_MS = 30000;

const int EST_A_ID = 1;
const int EST_B_ID = 2;

// Ultrasonic: trig, echo
const int A_SLOT_TRIG[4] = {2, 5, 16, 18};
const int A_SLOT_ECHO[4] = {36, 17, 19, 12};
const int A_EXIT_TRIG = 23, A_EXIT_ECHO = 34;

const int B_SLOT_TRIG[4] = {13, 14, 15, 26};
const int B_SLOT_ECHO[4] = {27, 25, 32, 35};
const int B_EXIT_TRIG = 33, B_EXIT_ECHO = 39;

const char *A_SENS_ID[4] = {"BLDG_A_SENS_1", "BLDG_A_SENS_2", "BLDG_A_SENS_3", "BLDG_A_SENS_4"};
const char *B_SENS_ID[4] = {"BLDG_B_SENS_1", "BLDG_B_SENS_2", "BLDG_B_SENS_3", "BLDG_B_SENS_4"};

// Servos
const int SERVO_A_ENT = 21, SERVO_A_EXIT = 22, SERVO_B_ENT = 4, SERVO_B_EXIT = 0;

Servo servoAEnt, servoAExit, servoBEnt, servoBExit;
WiFiServer httpServer(80);

bool prevA[4] = {false, false, false, false};
bool prevB[4] = {false, false, false, false};
unsigned long exitCooldownUntilA = 0;
unsigned long exitCooldownUntilB = 0;
int heartbeatCounter = 0;

float measureCm(int trigPin, int echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  unsigned long t0 = micros();
  while (digitalRead(echoPin) == LOW) {
    if (micros() - t0 > 30000UL) return 999.0f;
  }
  unsigned long t1 = micros();
  while (digitalRead(echoPin) == HIGH) {
    if (micros() - t1 > 30000UL) return 999.0f;
  }
  unsigned long dt = micros() - t1;
  return roundf((dt * 0.0343f) / 2.0f * 10.0f) / 10.0f;
}

void servoWrite(Servo &s, int angle) {
  s.write(angle);
}

void attachServos() {
  servoAEnt.attach(SERVO_A_ENT, 500, 2500);
  servoAExit.attach(SERVO_A_EXIT, 500, 2500);
  servoBEnt.attach(SERVO_B_ENT, 500, 2500);
  servoBExit.attach(SERVO_B_EXIT, 500, 2500);
  servoWrite(servoAEnt, 0);
  servoWrite(servoAExit, 0);
  servoWrite(servoBEnt, 0);
  servoWrite(servoBExit, 0);
}

void setupUltrasonicPins() {
  for (int i = 0; i < 4; i++) {
    pinMode(A_SLOT_TRIG[i], OUTPUT);
    digitalWrite(A_SLOT_TRIG[i], LOW);
    pinMode(A_SLOT_ECHO[i], INPUT);
    pinMode(B_SLOT_TRIG[i], OUTPUT);
    digitalWrite(B_SLOT_TRIG[i], LOW);
    pinMode(B_SLOT_ECHO[i], INPUT);
  }
  pinMode(A_EXIT_TRIG, OUTPUT);
  digitalWrite(A_EXIT_TRIG, LOW);
  pinMode(A_EXIT_ECHO, INPUT);
  pinMode(B_EXIT_TRIG, OUTPUT);
  digitalWrite(B_EXIT_TRIG, LOW);
  pinMode(B_EXIT_ECHO, INPUT);
}

bool detectedRange(float cm) {
  return (cm > MIN_VALID_DISTANCE_CM && cm < DETECTION_THRESHOLD_CM);
}

void postJson(const char *path, const String &jsonBody) {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  String url = String(SERVER_URL) + path;
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.POST(jsonBody);
  http.end();
}

void sendSlotUpdate(const char *sensorId, bool vehicleDetected) {
  StaticJsonDocument<192> doc;
  doc["sensor_id"] = sensorId;
  doc["vehicle_detected"] = vehicleDetected;
  String body;
  serializeJson(doc, body);
  postJson("/api/slot/update", body);
}

void sendHeartbeat() {
  StaticJsonDocument<64> doc;
  doc["device_id"] = DEVICE_ID;
  String body;
  serializeJson(doc, body);
  postJson("/api/device/heartbeat", body);
}

void notifyExit(int establishmentId) {
  StaticJsonDocument<64> doc;
  doc["establishment_id"] = establishmentId;
  String body;
  serializeJson(doc, body);
  postJson("/api/gate/exit", body);
}

void fetchCommands(String &outBody) {
  outBody = "";
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  String url = String(SERVER_URL) + "/api/hardware/commands/" + String(DEVICE_ID);
  http.begin(url);
  int code = http.GET();
  if (code == HTTP_CODE_OK) outBody = http.getString();
  http.end();
}

void processGateCommands(JsonDocument &doc) {
  JsonObject gc = doc["gate_commands"].as<JsonObject>();
  if (gc.isNull()) return;

  for (JsonPair kv : gc) {
    int estId = atoi(kv.key().c_str());
    JsonArray arr = kv.value().as<JsonArray>();
    for (JsonObject cmd : arr) {
      const char *g = cmd["gate"] | "";
      if (strcmp(g, "entrance") != 0) continue;

      if (estId == EST_A_ID) {
        Serial.println("[BLDG_A Entrance] QR verified - opening entrance gate");
        servoWrite(servoAEnt, 90);
        delay(5000);
        servoWrite(servoAEnt, 0);
        Serial.println("[BLDG_A Entrance] Gate closed");
      } else if (estId == EST_B_ID) {
        Serial.println("[BLDG_B Entrance] QR verified - opening entrance gate");
        servoWrite(servoBEnt, 90);
        delay(5000);
        servoWrite(servoBEnt, 0);
        Serial.println("[BLDG_B Entrance] Gate closed");
      }
    }
  }
}

void handleHttpPing() {
  WiFiClient client = httpServer.available();
  if (!client) return;

  String req;
  unsigned long t0 = millis();
  while (client.connected() && millis() - t0 < 1500) {
    if (client.available()) {
      char c = (char)client.read();
      if (c == '\n') break;
      if (c != '\r' && req.length() < 256) req += c;
    }
  }
  t0 = millis();
  while (client.connected() && millis() - t0 < 300) {
    if (client.available()) client.read();
    else delay(1);
  }

  const char *body = "{\"status\":\"ok\",\"device\":\"ESP32_UNIT_1\"}";
  if (req.indexOf("/ping") >= 0) {
    client.print(F("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: "));
    client.print(strlen(body));
    client.print(F("\r\n\r\n"));
    client.print(body);
  } else {
    client.print(F("HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n"));
  }
  client.stop();
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println(F("ESP32 Unit 1: Building A + B (Arduino)"));

  setupUltrasonicPins();
  attachServos();

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print(F("WiFi connecting"));
  unsigned long w = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - w < 60000) {
    delay(500);
    Serial.print(F("."));
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(F("WiFi OK IP: "));
    Serial.println(WiFi.localIP());
  } else {
    Serial.println(F("WiFi FAILED — fix SSID/password"));
  }

  httpServer.begin();
  Serial.println(F("[HTTP] Port 80 (GET /ping)"));
  Serial.print(F("[Main] Server: "));
  Serial.println(SERVER_URL);
}

void loop() {
  handleHttpPing();

  // 1) Slot sensors
  for (int i = 0; i < 4; i++) {
    float d = measureCm(A_SLOT_TRIG[i], A_SLOT_ECHO[i]);
    bool det = detectedRange(d);
    if (det != prevA[i]) {
      Serial.printf("[BLDG_A Slot%d] %s\n", i + 1, det ? "DETECTED" : "LEFT");
      sendSlotUpdate(A_SENS_ID[i], det);
      prevA[i] = det;
    }
  }
  for (int i = 0; i < 4; i++) {
    float d = measureCm(B_SLOT_TRIG[i], B_SLOT_ECHO[i]);
    bool det = detectedRange(d);
    if (det != prevB[i]) {
      Serial.printf("[BLDG_B Slot%d] %s\n", i + 1, det ? "DETECTED" : "LEFT");
      sendSlotUpdate(B_SENS_ID[i], det);
      prevB[i] = det;
    }
  }

  // 2) Gate commands from server
  String resp;
  fetchCommands(resp);
  if (resp.length() > 0) {
    DynamicJsonDocument doc(12288);
    DeserializationError err = deserializeJson(doc, resp);
    if (!err) processGateCommands(doc);
    else Serial.println(F("[Error] JSON parse commands"));
  }

  // 3) Exit sensors
  unsigned long now = millis();
  float dA = measureCm(A_EXIT_TRIG, A_EXIT_ECHO);
  if (detectedRange(dA) && now >= exitCooldownUntilA) {
    Serial.printf("[BLDG_A Exit] Vehicle detected (%.1fcm)\n", dA);
    servoWrite(servoAExit, 90);
    notifyExit(EST_A_ID);
    delay(5000);
    servoWrite(servoAExit, 0);
    exitCooldownUntilA = now + EXIT_COOLDOWN_MS;
  }

  float dB = measureCm(B_EXIT_TRIG, B_EXIT_ECHO);
  if (detectedRange(dB) && now >= exitCooldownUntilB) {
    Serial.printf("[BLDG_B Exit] Vehicle detected (%.1fcm)\n", dB);
    servoWrite(servoBExit, 90);
    notifyExit(EST_B_ID);
    delay(5000);
    servoWrite(servoBExit, 0);
    exitCooldownUntilB = now + EXIT_COOLDOWN_MS;
  }

  heartbeatCounter++;
  if (heartbeatCounter >= 5) {
    sendHeartbeat();
    heartbeatCounter = 0;
  }

  delay(POLL_INTERVAL_MS);
}
