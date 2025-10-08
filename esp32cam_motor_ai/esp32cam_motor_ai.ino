// File: esp32cam_motor_ai.ino
// Requires: ArduinoJson (https://arduinojson.org/)
// Board: AI-Thinker ESP32-CAM

#include "esp_camera.h"
#include <WiFi.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// ---------- WiFi & AI Server Configuration ----------
const char* WIFI_SSID = "Sinh Pro 1";
const char* WIFI_PASS = "tranvanhoang1";
// AI server (Flask) URL to receive image: POST raw image (image/jpeg)
// Dev test case: http://192.168.1.100:5000/upload
const char* AI_SERVER = "http://192.168.1.100:5000/upload";

// ---------- Motor configuration (change if needed) ----------
const int MOTOR_LEFT_IN1  = 12;
const int MOTOR_LEFT_IN2  = 13;
const int MOTOR_RIGHT_IN1 = 14;
const int MOTOR_RIGHT_IN2 = 15;

// If your driver has enable (PWM), you can configure more, e.g.:
// const int MOTOR_ENA = 2; const int MOTOR_ENB = 4;

// ---------- Camera configuration for AI-Thinker ----------
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27

#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

// ---------- Web server for stream + control ----------
WebServer server(80);

// Time interval to send image to AI server (ms)
const unsigned long SEND_INTERVAL_MS = 3000; // every 3s (customizable)
unsigned long lastSend = 0;

// Function declarations
void setupCamera();
void setupServer();
void handleStream();
void handleControl();
void moveForward();
void moveBackward();
void turnLeft();
void turnRight();
void stopMotors();
bool sendImageToServerAndHandleResponse();

// ---------- Setup ----------
void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println();
  Serial.println("ESP32-CAM Motor + AI bridge starting...");

  // Motor pins
  pinMode(MOTOR_LEFT_IN1, OUTPUT);
  pinMode(MOTOR_LEFT_IN2, OUTPUT);
  pinMode(MOTOR_RIGHT_IN1, OUTPUT);
  pinMode(MOTOR_RIGHT_IN2, OUTPUT);
  stopMotors();

  // Camera init
  setupCamera();

  // WiFi
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting to WiFi");
  int wifi_try = 0;
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    wifi_try++;
    if (wifi_try > 40) { // timeout ~20s
      Serial.println("\nWiFi connect timeout - restart");
      ESP.restart();
    }
  }
  Serial.println();
  Serial.print("Connected! IP: ");
  Serial.println(WiFi.localIP());

  // Web server routes
  setupServer();
  server.begin();
  Serial.println("HTTP server started.");

  lastSend = millis();
}

// ---------- Loop ----------
void loop() {
  server.handleClient();

  // Periodically send image to AI server
  if (millis() - lastSend >= SEND_INTERVAL_MS) {
    lastSend = millis();
    bool ok = sendImageToServerAndHandleResponse();
    if (!ok) {
      Serial.println("Failed to send image to AI server or no response.");
    }
  }
}

// ---------------- Camera setup ----------------
void setupCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  // FRAMESIZE_QVGA (320x240) helps reduce bandwidth and increase speed
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12; // lower => smaller file
  config.fb_count = 1;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed with error 0x%x\n", err);
    return;
  }
  Serial.println("Camera init OK");
}

// ---------------- Web server setup ----------------
void setupServer() {
  // Stream at /stream (MJPEG)
  server.on("/stream", HTTP_GET, []() {
    handleStream();
  });

  // Control endpoint: /control?cmd=forward|backward|left|right|stop
  server.on("/control", HTTP_GET, handleControl);

  // root: instructions
  server.on("/", HTTP_GET, []() {
    String html = "<html><body><h2>ESP32-CAM Motor Control</h2>";
    html += "<p>/stream => video stream (MJPEG)</p>";
    html += "<p>/control?cmd=forward|backward|left|right|stop</p>";
    html += "</body></html>";
    server.send(200, "text/html", html);
  });
}

// ---------------- MJPEG streaming handler ----------------
// Note: this handler is simple (based on camera webserver example)
void handleStream() {
  WiFiClient client = server.client();

  String response = "HTTP/1.1 200 OK\r\n";
  response += "Content-Type: multipart/x-mixed-replace; boundary=frame\r\n";
  response += "\r\n";
  server.client().write(response.c_str());

  while (true) {
    camera_fb_t * fb = esp_camera_fb_get();
    if (!fb) {
      Serial.println("Camera capture failed");
      break;
    }
    String partHeader = "--frame\r\n";
    partHeader += "Content-Type: image/jpeg\r\n";
    partHeader += "Content-Length: " + String(fb->len) + "\r\n\r\n";
    server.client().write(partHeader.c_str());
    server.client().write(fb->buf, fb->len);
    server.client().write("\r\n");
    esp_camera_fb_return(fb);

    // Break if client disconnects
    if (!server.client().connected()) {
      break;
    }
    // Small delay to avoid saturating
    delay(10);
  }
}

// ---------------- Control handler ----------------
void handleControl() {
  if (server.hasArg("cmd")) {
    String cmd = server.arg("cmd");
    cmd.toLowerCase();
    Serial.print("Received cmd: ");
    Serial.println(cmd);
    if (cmd == "forward") moveForward();
    else if (cmd == "backward") moveBackward();
    else if (cmd == "left") turnLeft();
    else if (cmd == "right") turnRight();
    else if (cmd == "stop") stopMotors();

    // Return simple JSON
    String resp = "{\"status\":\"ok\",\"cmd\":\"" + cmd + "\"}";
    server.send(200, "application/json", resp);
  } else {
    server.send(400, "application/json", "{\"error\":\"missing cmd\"}");
  }
}

// ---------------- Motor control helpers ----------------
void moveForward() {
  digitalWrite(MOTOR_LEFT_IN1, HIGH);
  digitalWrite(MOTOR_LEFT_IN2, LOW);
  digitalWrite(MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(MOTOR_RIGHT_IN2, LOW);
  Serial.println("Motors: forward");
}

void moveBackward() {
  digitalWrite(MOTOR_LEFT_IN1, LOW);
  digitalWrite(MOTOR_LEFT_IN2, HIGH);
  digitalWrite(MOTOR_RIGHT_IN1, LOW);
  digitalWrite(MOTOR_RIGHT_IN2, HIGH);
  Serial.println("Motors: backward");
}

void turnLeft() {
  // Left stop, right forward
  digitalWrite(MOTOR_LEFT_IN1, LOW);
  digitalWrite(MOTOR_LEFT_IN2, LOW);
  digitalWrite(MOTOR_RIGHT_IN1, HIGH);
  digitalWrite(MOTOR_RIGHT_IN2, LOW);
  Serial.println("Motors: turn left");
}

void turnRight() {
  // Right stop, left forward
  digitalWrite(MOTOR_LEFT_IN1, HIGH);
  digitalWrite(MOTOR_LEFT_IN2, LOW);
  digitalWrite(MOTOR_RIGHT_IN1, LOW);
  digitalWrite(MOTOR_RIGHT_IN2, LOW);
  Serial.println("Motors: turn right");
}

void stopMotors() {
  digitalWrite(MOTOR_LEFT_IN1, LOW);
  digitalWrite(MOTOR_LEFT_IN2, LOW);
  digitalWrite(MOTOR_RIGHT_IN1, LOW);
  digitalWrite(MOTOR_RIGHT_IN2, LOW);
  Serial.println("Motors: stop");
}

// ---------------- Send image to AI server and handle response ----------------
bool sendImageToServerAndHandleResponse() {
  camera_fb_t * fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("Camera capture failed (sendImage)");
    return false;
  }

  HTTPClient http;
  WiFiClient client;
  http.begin(client, AI_SERVER);
  http.addHeader("Content-Type", "image/jpeg");

  int httpResponseCode = http.POST(fb->buf, fb->len);
  esp_camera_fb_return(fb);

  if (httpResponseCode <= 0) {
    Serial.printf("HTTP POST failed, error: %d\n", httpResponseCode);
    http.end();
    return false;
  }

  String payload = http.getString();
  Serial.println("AI server response:");
  Serial.println(payload);
  http.end();

  // Use ArduinoJson to parse JSON (if server returns JSON)
  // Example server response: {"result": "STOP detected", "details": [{"label":"Stop","confidence":0.87}]}
  StaticJsonDocument<1024> doc;
  DeserializationError err = deserializeJson(doc, payload);
  if (err) {
    Serial.println("JSON parse error (maybe plain text) - try substring matching");
    String pl = payload;
    pl.toLowerCase();
    if (pl.indexOf("stop") >= 0) {
      Serial.println("Detected STOP (by substring)");
      stopMotors();
      return true;
    }
    // If cannot parse, do nothing
    return false;
  }

  // If parse is successful, check "result" or "detected" fields
  if (doc.containsKey("result")) {
    String result = doc["result"].as<String>();
    result.toLowerCase();
    if (result.indexOf("stop") >= 0) {
      stopMotors();
      return true;
    }
  }

  if (doc.containsKey("detected")) {
    // detected can be an array of names
    JsonVariant det = doc["detected"];
    if (det.is<JsonArray>()) {
      for (JsonVariant v : det.as<JsonArray>()) {
        String label = v.as<String>();
        label.toLowerCase();
        Serial.print("Detected label: ");
        Serial.println(label);
        if (label.indexOf("stop") >= 0) {
          stopMotors();
          return true;
        }
        // Map other labels → actions
        if (label.indexOf("left") >= 0) {
          turnLeft();
          return true;
        }
        if (label.indexOf("right") >= 0) {
          turnRight();
          return true;
        }
      }
    }
  }

  return true;
}
