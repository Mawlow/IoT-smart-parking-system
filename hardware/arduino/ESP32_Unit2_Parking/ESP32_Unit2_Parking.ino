/*
 * ESP32 Unit 2 — Building C + Street parking (Arduino / C++)
 * Mirrors hardware/esp32_unit2/main.py — pins and behavior aligned for instructor demo.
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

const int DEVICE_ID = 2;
const unsigned long POLL_INTERVAL_MS = 3000;
const float DETECTION_THRESHOLD_CM = 10.0f;
const float MIN_VALID_DISTANCE_CM = 2.0f;
const unsigned long EXIT_COOLDOWN_MS = 30000;

const int EST_C_ID = 3;
const int EST_STREET_ID = 4;

// Building C ultrasonic
const int C_SLOT_TRIG[4] = {2, 5, 16, 18};
const int C_SLOT_ECHO[4] = {36, 39, 19, 12};
const int C_EXIT_TRIG = 23, C_EXIT_ECHO = 34;

// Street ultrasonic
const int S_SLOT_TRIG[4] = {13, 14, 15, 26};
const int S_SLOT_ECHO[4] = {27, 25, 32, 35};

const char *C_SENS_ID[4] = {"BLDG_C_SENS_1", "BLDG_C_SENS_2", "BLDG_C_SENS_3", "BLDG_C_SENS_4"};
const char *S_SENS_ID[4] = {"STREET_SENS_1", "STREET_SENS_2", "STREET_SENS_3", "STREET_SENS_4"};

// Servos: Building C gates + 4 street barriers
const int SERVO_C_ENT = 33, SERVO_C_EXIT = 0;
// Street slot 1 = GPIO 4 (ESP32 strapping pin — if servo 1 fails but others work, try another free GPIO + rewire)
const int SERVO_STREET_PIN[4] = {4, 17, 21, 22};

Servo servoCEnt, servoCExit, servoStreet[4];
WiFiServer httpServer(80);

bool prevC[4] = {false, false, false, false};
bool prevS[4] = {false, false, false, false};
unsigned long exitCooldownUntilC = 0;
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

void servoWrite(Servo &s, int angle) { s.write(angle); }

void setupUltrasonicPins() {
  for (int i = 0; i < 4; i++) {
    pinMode(C_SLOT_TRIG[i], OUTPUT);
    digitalWrite(C_SLOT_TRIG[i], LOW);
    pinMode(C_SLOT_ECHO[i], INPUT);
    pinMode(S_SLOT_TRIG[i], OUTPUT);
    digitalWrite(S_SLOT_TRIG[i], LOW);
    pinMode(S_SLOT_ECHO[i], INPUT);
  }
  pinMode(C_EXIT_TRIG, OUTPUT);
  digitalWrite(C_EXIT_TRIG, LOW);
  pinMode(C_EXIT_ECHO, INPUT);
}

void attachServos() {
  servoCEnt.attach(SERVO_C_ENT, 500, 2500);
  servoCExit.attach(SERVO_C_EXIT, 500, 2500);
  for (int i = 0; i < 4; i++) {
    servoStreet[i].attach(SERVO_STREET_PIN[i], 500, 2500);
    servoWrite(servoStreet[i], 0);
  }
  servoWrite(servoCEnt, 0);
  servoWrite(servoCExit, 0);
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

  char keyC[8];
  snprintf(keyC, sizeof(keyC), "%d", EST_C_ID);
  if (!gc.containsKey(keyC)) return;

  JsonArray arr = gc[keyC].as<JsonArray>();
  for (JsonObject cmd : arr) {
    const char *g = cmd["gate"] | "";
    if (strcmp(g, "entrance") != 0) continue;
    Serial.println(F("[BLDG_C Entrance] QR verified - opening entrance gate"));
    servoWrite(servoCEnt, 90);
    delay(5000);
    servoWrite(servoCEnt, 0);
    Serial.println(F("[BLDG_C Entrance] Gate closed"));
  }
}

void processStreetCommands(JsonDocument &doc) {
  JsonObject est = doc["establishments"].as<JsonObject>();
  if (est.isNull()) return;

  char keyS[8];
  snprintf(keyS, sizeof(keyS), "%d", EST_STREET_ID);
  if (!est.containsKey(keyS)) return;

  JsonArray arr = est[keyS].as<JsonArray>();
  for (JsonObject cmd : arr) {
    int slotNum = cmd["slot_number"].as<int>();
    if (slotNum < 1 || slotNum > 4) continue;
    const char *action = cmd["servo_action"] | "close";
    Servo &sv = servoStreet[slotNum - 1];
    if (strcmp(action, "open") == 0) {
      servoWrite(sv, 90);
    } else if (strcmp(action, "ready") == 0) {
      servoWrite(sv, 45);
    } else {
      servoWrite(sv, 0);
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

  const char *body = "{\"status\":\"ok\",\"device\":\"ESP32_UNIT_2\"}";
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
  Serial.println(F("ESP32 Unit 2: Building C + Street (Arduino)"));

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

  for (int i = 0; i < 4; i++) {
    float d = measureCm(C_SLOT_TRIG[i], C_SLOT_ECHO[i]);
    bool det = detectedRange(d);
    if (det != prevC[i]) {
      Serial.printf("[BLDG_C Slot%d] %s\n", i + 1, det ? "DETECTED" : "LEFT");
      sendSlotUpdate(C_SENS_ID[i], det);
      prevC[i] = det;
    }
  }

  for (int i = 0; i < 4; i++) {
    float d = measureCm(S_SLOT_TRIG[i], S_SLOT_ECHO[i]);
    bool det = detectedRange(d);
    if (det != prevS[i]) {
      Serial.printf("[STREET Slot%d] %s\n", i + 1, det ? "DETECTED" : "LEFT");
      sendSlotUpdate(S_SENS_ID[i], det);
      prevS[i] = det;
    }
  }

  String resp;
  fetchCommands(resp);
  if (resp.length() > 0) {
    DynamicJsonDocument doc(12288);
    DeserializationError err = deserializeJson(doc, resp);
    if (!err) {
      processGateCommands(doc);
      processStreetCommands(doc);
    } else {
      Serial.println(F("[Error] JSON parse commands"));
    }
  }

  unsigned long now = millis();
  float dEx = measureCm(C_EXIT_TRIG, C_EXIT_ECHO);
  if (detectedRange(dEx) && now >= exitCooldownUntilC) {
    Serial.printf("[BLDG_C Exit] Vehicle detected (%.1fcm)\n", dEx);
    servoWrite(servoCExit, 90);
    notifyExit(EST_C_ID);
    delay(5000);
    servoWrite(servoCExit, 0);
    exitCooldownUntilC = now + EXIT_COOLDOWN_MS;
  }

  heartbeatCounter++;
  if (heartbeatCounter >= 5) {
    sendHeartbeat();
    heartbeatCounter = 0;
  }

  delay(POLL_INTERVAL_MS);
}
