# IMU-Based Squat Counter with Trunk-Stability Check

**Laboratory of Sensors and Sensing Systems** – MSc in Automation and Control of Complex Systems, University of Catania (A.Y. 2025/2026)

A wearable system that **counts squat repetitions in real time** and **counts only the correct ones**: a repetition is valid only if the squat is deep enough *and* the trunk stays stable. It uses two STMicroelectronics **SensorTile.box** IMUs connected over Bluetooth Low Energy, with the processing done in **LabVIEW**.

📊 Project presentation: [`docs/presentation.pdf`](docs/presentation.pdf)

---

## The idea: two sensors, two jobs

<p align="center">
  <img src="docs/images/thigh_accelerometer.png" height="320" alt="Accelerometer on the thigh">
  &nbsp;&nbsp;&nbsp;
  <img src="docs/images/shoulder_gyroscope.png" height="320" alt="Gyroscope on the shoulder">
</p>

| Sensor | Position | Signal used | Job |
|---|---|---|---|
| **Accelerometer** | Thigh, X axis along the thigh | Acceleration on the X axis | **Count** the repetitions |
| **Gyroscope** | Shoulder, X axis perpendicular to the shoulder | Angular velocity on the Y axis | **Check** that the trunk does not rotate or tilt to one side |

- **Thigh:** the thigh has the largest angular excursion during a squat, so it gives a clean signal with clear peaks, and it is not disturbed by trunk movements.
- **Shoulder:** the trunk is where compensatory movements happen. Being far from the centre of rotation, the shoulder sees a larger angular velocity for the same posture error, so imbalances are easier to detect.

## How a repetition is validated

```
 Thigh accelerometer                Shoulder gyroscope
 ─────────────────────              ──────────────────────
 descent crosses the lower          |angular velocity on Y|
 threshold, ascent returns          stays below the
 above the upper threshold          instability threshold
 (+ minimum time between reps)
            │                                  │
            └───────────────┬──────────────────┘
                            ▼
                          AND
                  ┌─────────┴─────────┐
              both true           gyroscope over threshold
                  │                   │
            ✓ VALID REP         ⚠ INSTABILITY (right / left)
           counter + 1          rep not counted
```

- **Repetition counting** uses *threshold crossing* on the dominant accelerometer axis: one full descent–ascent cycle is one repetition. A minimum time between repetitions prevents double counting caused by noise or small movements.
- **Stability check**: in a correct squat the gyroscope signal stays close to zero. When it exceeds a threshold, the system flags a **right** or **left** imbalance.
- The sensors stream **raw values** (not converted to g or °/s), so all thresholds were **calibrated experimentally** on the raw signals.

![LabVIEW counter logic](docs/images/labview_counter_logic.png)

## Architecture: Python ↔ LabVIEW

```
 SensorTile.box ──BLE──► Python (bleak) ──Python Node──► LabVIEW VI
  (accelerometer,         labview_ble_*.py                acquisition loop,
   gyroscope,             background thread,              thresholds, AND logic,
   environment)           data buffer                     counter and UI
```

LabVIEW calls five functions of the Python script:

| Function | What it does |
|---|---|
| `start_ble()` | Finds the sensor by name, connects and starts streaming in a background thread |
| `is_ready()` | Returns `True` when the sensor is connected and streaming |
| `get_data()` | Returns all IMU samples received since the last call: `[ax, ay, az, gx, gy, gz, mx, my, mz]` |
| `get_env_data()` | Returns the last environmental reading: `[pressure, humidity, temperature]` |
| `stop_ble()` | Stops streaming and disconnects |

There is one script per sensor (`labview_ble_6.py` and `labview_ble_8.py`): they are identical except for the BLE name of the SensorTile.box they connect to (`LAB6430` and `LAB8430`).

## Testing

1. **First attempt – two sensors on the thighs:** compare the two mirror-image sensors. Discarded because of high noise and a sampling offset between the two devices.
2. **Final setup – one sensor per task:** thigh for counting, shoulder for stability, combined with AND logic in LabVIEW.

**Results:** reliable repetition counting and consistent detection of right/left trunk imbalances during the test sessions.

**Edge cases:**
- *False positive*: a trunk tilt that is not extreme enough stays under the gyroscope threshold, so the repetition is still counted as clean.
- *False negative*: a very slow descent may never reach the acceleration threshold, so a valid repetition is not counted.

## Repository structure

```
imu-squat-counter/
├── README.md
├── labview/
│   └── squat_counter.vi        ← main LabVIEW VI (acquisition + counting logic)
├── python/
│   ├── labview_ble_6.py        ← BLE bridge for SensorTile "LAB6430"
│   └── labview_ble_8.py        ← BLE bridge for SensorTile "LAB8430"
└── docs/
    ├── presentation.pdf
    └── images/
```

## How to run

Requirements:
- **LabVIEW 2026** or newer (the VI was saved with LabVIEW 2026)
- **Python 3.10** with `bleak`: `pip install bleak`
- Two SensorTile.box boards and a PC with Bluetooth

Steps:
1. If your boards have different BLE names, change `DEVICE_NAME` at the top of the two Python scripts.
2. In LabVIEW, open `labview/squat_counter.vi` and check that the Python Nodes point to the scripts in `python/` and to your Python 3.10 installation.
3. Place the sensors as shown above, run the VI and start doing squats.

> The Python scripts were reconstructed from the compiled bytecode (`.pyc`) of the original scripts: the code is functionally identical, but the original comments were not available.

## Future work

- **Adaptive thresholds**, updated automatically from the peak amplitude and calibrated on each user
- **Other exercises** (lunges, push-ups, sit-to-stand) by re-mapping axes and thresholds
- **Mobile app** with real-time feedback and a workout history
- **Tele-rehabilitation**: guided home exercises with reports for the physiotherapist

## References

1. Soro et al. (2019), *Sensors* 19(3)
2. Preatoni et al. (2023), *PLOS ONE*
3. Lee et al. (2020), *Automatic Classification of Squat Posture Using Inertial Sensors*, *Sensors* 20(2)
4. O'Reilly et al. (2017), *Journal of Biomechanics*
5. Whelan et al. (2018), *Formulift: Wearable Sensor-Based Exercise Biofeedback System*, *JMIR mHealth*
