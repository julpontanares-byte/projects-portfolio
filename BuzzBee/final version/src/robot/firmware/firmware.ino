/*
  BuzzBee ESP32 - receives GO / SLOW / STOP / TURN / TURNL / BEEP / LED:R / LED:OFF over Wi-Fi (UDP)
  from live_buzzbee_esp.py and drives the L298N. No sensors: all decisions
  (signs AND wall/obstacle avoidance) come from the laptop's computer vision.

  Wiring (wire color -> L298N pin -> ESP32 GPIO):
    Brown  ENA -> 27      Red    IN1 -> 14
    Orange IN2 -> 32      Yellow IN3 -> 33
    Green  IN4 -> 25      Blue   ENB -> 26
  Buzzer (active): + to GPIO21, - to GND.
  Red LED: GPIO22 -> 220-330 ohm resistor -> LED long leg (+), short leg -> GND.
    Red LED + buzzer = destination reached.
  Battery GND, L298N GND and ESP32 GND must all be connected together.
*/
#include <WiFi.h>
#include <WiFiUdp.h>

const char* WIFI_SSID = "WIFI_SSID";
const char* WIFI_PASS = "WIFI_PASSWORD";
const int   UDP_PORT  = 4210;

// Static IP configuration (change to match your network)
IPAddress local_IP(192, 168, 137, 200);
IPAddress gateway(192, 168, 137, 1);
IPAddress subnet(255, 255, 255, 0);
IPAddress primaryDNS(8, 8, 8, 8);
IPAddress secondaryDNS(8, 8, 4, 4);

const int ENA = 27, IN1 = 14, IN2 = 32;
const int IN3 = 33, IN4 = 25, ENB = 26;
const int BUZZER = 21;
const int LED_R = 22;

const int BUZZER_ON  = LOW;
const int BUZZER_OFF = HIGH;

// ---- Tune these on the real floor (0-255) ----
int SPEED_GO   = 190;   // normal driving
// int SPEED_SLOW = 140;   // wet-floor slow down (too low and the 4 wheels may stall)
int SPEED_SLOW = 120;   // wet-floor slow down (too low and the 4 wheels may stall)
int SPEED_TURN = 170;   // spin in place (needs enough power to scrub all 4 wheels)

// If the car drives the wrong way, flip these (true = reverse that side's direction).
const bool INVERT_LEFT  = true;
const bool INVERT_RIGHT = true;

const unsigned long FAILSAFE_MS = 500;   // no packet for this long -> stop
const int PWM_FREQ = 1000, PWM_BITS = 8;

WiFiUDP udp;
unsigned long lastDriveCmd = 0;
unsigned long beepUntil = 0;
char ledState = 'O';                     // R (on) or O (off), set by the laptop
unsigned long lastLedCmd = 0;

void pwmSetup(int pin) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(pin, PWM_FREQ, PWM_BITS);
#else
  static int ch = 0;
  ledcSetup(ch, PWM_FREQ, PWM_BITS);
  ledcAttachPin(pin, ch++);
#endif
}
void pwmWrite(int pin, int duty) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(pin, duty);
#else
  ledcWrite(pin == ENA ? 0 : 1, duty);
#endif
}

// left/right: -255..255 (negative = backward)
void drive(int left, int right) {
  if (INVERT_LEFT)  left  = -left;
  if (INVERT_RIGHT) right = -right;
  digitalWrite(IN1, left > 0);  digitalWrite(IN2, left < 0);  pwmWrite(ENA, abs(left));
  digitalWrite(IN3, right > 0); digitalWrite(IN4, right < 0); pwmWrite(ENB, abs(right));
}
void stopCar() { drive(0, 0); }

void handle(const String& cmd) {
  if (cmd.startsWith("LED:") && cmd.length() > 4) {   // does not touch the motors or the motor failsafe
    ledState = cmd.charAt(4);                         // R / O(FF)
    lastLedCmd = millis();
    return;
  }
  if (cmd == "BEEP") {                    // does not touch the motors or the failsafe timer
    beepUntil = millis() + 300;
    return;
  }
  if      (cmd == "GO")    drive(SPEED_GO, SPEED_GO);
  else if (cmd == "SLOW")  drive(SPEED_SLOW, SPEED_SLOW);
  else if (cmd == "TURN")  drive(SPEED_TURN, -SPEED_TURN);   // spin right
  else if (cmd == "TURNL") drive(-SPEED_TURN, SPEED_TURN);   // spin left
  else if (cmd == "STOP")  stopCar();
  else return;                            // unknown text: ignore
  lastDriveCmd = millis();
}

void setup() {
  Serial.begin(115200);
  pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, BUZZER_OFF);  // Keep buzzer OFF initially

  pinMode(LED_R, OUTPUT);
  pwmSetup(ENA); pwmSetup(ENB);
  stopCar();

  WiFi.mode(WIFI_STA);

  // Configure static IP
  if (!WiFi.config(local_IP, gateway, subnet, primaryDNS, secondaryDNS)) {
    Serial.println("Static IP configuration failed!");
  }

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting");
  while (WiFi.status() != WL_CONNECTED) { delay(300); Serial.print("."); }
  Serial.print("\nESP32 IP: "); Serial.println(WiFi.localIP());   // use this as --esp-ip
  udp.begin(UDP_PORT);
}

void loop() {
  int n = udp.parsePacket();
  if (n > 0) {
    char buf[16];
    int len = udp.read(buf, sizeof(buf) - 1);
    if (len > 0) {
      buf[len] = 0;
      String cmd = String(buf);
      cmd.trim();
      cmd.toUpperCase();
      handle(cmd);
    }
  }

  // Failsafe: laptop crashed, Wi-Fi dropped, or camera froze -> stop
  if (millis() - lastDriveCmd > FAILSAFE_MS) stopCar();

  digitalWrite(BUZZER, millis() < beepUntil ? BUZZER_ON : BUZZER_OFF);

  // LEDs go dark if the laptop stops talking, so a stale light is never left on
  char led = (millis() - lastLedCmd < FAILSAFE_MS) ? ledState : 'O';
  digitalWrite(LED_R, led == 'R');
}