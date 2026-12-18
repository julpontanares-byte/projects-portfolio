# Robot: ESP32 firmware

`firmware/firmware.ino` runs on the ESP32. It joins the Wi-Fi network, listens for UDP packets from the laptop (`live_buzzbee.py`, port **4210**) and drives the L298N
motor driver, the red LED and the buzzer. It has no sensors: every decision, including obstacle avoidance, comes from the laptop's computer vision.

## Commands (UDP text, one command per packet)

| Command | What the ESP32 does |
|---|---|
| `GO` | both sides forward, PWM 190 (`SPEED_GO`) |
| `SLOW` | both sides forward, PWM 120 (`SPEED_SLOW`; too low and the four wheels may stall) |
| `TURN` | spin to the right, PWM 170 (`SPEED_TURN`) |
| `TURNL` | spin to the left (used by the camera obstacle check) |
| `STOP` | motors off |
| `BEEP` | buzzer sounds for 300 ms; does not touch the motors or the failsafe timer (the laptop sends it twice in case a packet is lost) |
| `LED:R` / `LED:OFF` | red LED on / off |

Unknown text is ignored. The laptop repeats the current drive command and the LED state every 0.1 s.

## Safety (failsafe)

- If no **drive command** (`GO`, `SLOW`, `TURN`, `TURNL`, `STOP`) arrives for **500 ms** (`FAILSAFE_MS`), the motors stop. This covers a laptop crash, a Wi-Fi drop and a frozen camera, because the laptop also sends `STOP` when it receives no camera frame for 1 s.
- The LED turns off if no `LED:` command arrives for 500 ms, so a stale light is never left on.
- The motors are off after power-up and until the first command arrives.
- TODO: describe the physical emergency stop (rocker switch) once confirmed.

## Wiring

| Signal | L298N pin | ESP32 GPIO | Wire colour |
|---|---|---|---|
| Left motors speed (PWM) | ENA | 27 | brown |
| Left motors direction | IN1 | 14 | red |
| Left motors direction | IN2 | 32 | orange |
| Right motors direction | IN3 | 33 | yellow |
| Right motors direction | IN4 | 25 | green |
| Right motors speed (PWM) | ENB | 26 | blue |

| Part | ESP32 GPIO | Notes |
|---|---|---|
| Active buzzer module | 21 | low-level trigger: the firmware sounds it with `LOW` (`BUZZER_ON = LOW`). TODO: note how VCC is connected |
| Red LED | 22 | GPIO22 -> 220 to 330 ohm resistor -> LED long leg (+), short leg -> GND |

The battery ground, the L298N ground and the ESP32 ground must be connected together. TODO: motor battery voltage measured at the L298N (the yellow TT motors are usually rated 3 to 6 V).

If the robot drives the wrong way, flip `INVERT_LEFT` / `INVERT_RIGHT` (both are `true` on our build).

## Flashing and settings

1. Install the Arduino IDE and the ESP32 board package. Select your ESP32 board and port. The USB-serial chip needs the CH340 driver. The sketch works with the old and the new (3.x) PWM API.
2. Open `firmware/firmware.ino` and set `WIFI_SSID` and `WIFI_PASS` **on your computer only. Never commit the real Wi-Fi password** (the repository keeps the placeholders).
3. The ESP32 uses a **static IP** (`local_IP` 192.168.137.200, gateway 192.168.137.1, a Windows mobile-hotspot style network). Change the four address lines if your network is different.
4. Upload, open the Serial Monitor at 115200 baud. It prints `ESP32 IP: ...` after connecting; use that address as `--esp-ip`.
5. Speeds (`SPEED_GO`, `SPEED_SLOW`, `SPEED_TURN`) must be tuned on the real floor.

## Testing without the vision program

Lift the robot so the wheels are in the air first. From the laptop on the same network:

```bash
python -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sendto(b'BEEP', ('192.168.137.200', 4210))"
```

Send `GO` or `TURN` the same way; the wheels stop by themselves after 0.5 s, which also tests the failsafe.
