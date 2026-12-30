IoT Workbench Condition and Equipment Movement Monitoring System
A real-time embedded IoT monitoring and control system developed using the RT-Spark STM32F407ZGT6 microcontroller, STM32Cube HAL, and FreeRTOS. The system monitors environmental conditions and equipment movement in a shared workspace using multiple sensors, including temperature, humidity, ambient light, proximity, motion, and sound level sensors.

It uses an RW007 Wi-Fi module to transmit sensor readings and device status through MQTT. The collected data is processed by a Python ingestion service, stored in InfluxDB, and visualized through Grafana dashboards. The system can also detect equipment movement, trigger local alerts, and control an indicator LED remotely through MQTT commands or physical buttons.

    [Workbench Monitor]
Hardware and Firmware Stack
- Microcontroller: RT-Spark STM32F407ZGT6
- Processor Speed: 168 MHz
- Firmware Framework: STM32Cube HAL
- Real-Time Operating System: FreeRTOS
- Wireless Communication: RW007 Wi-Fi Module
- Communication Protocol: MQTT
- Programming Environment: PlatformIO
- Backend Processing: Python
- Database: InfluxDB
- Data Visualization: Grafana
- Container Management: Docker Compose
- Development Platform: Visual Studio Code
Sensors and Monitoring Components
- Temperature and Humidity Sensor: Measures the surrounding temperature and humidity levels.
- Ambient Light Sensor: Measures the amount of light present in the workspace.
- Proximity Sensor: Detects nearby objects and changes in distance.
- Motion Sensor: Monitors movement and helps identify when equipment is moved.
- Sound Level Sensor: Measures the surrounding sound level.
The collected sensor readings are transmitted to the backend for storage, monitoring, and visualization.
How the System Works
1. Firmware and Sensor Initialization

The STM32F407ZGT6 initializes the connected sensors and runs multiple FreeRTOS tasks to handle sensor readings, communication, equipment monitoring, and device control.

2. Sensor Data Collection

The system continuously gathers environmental measurements, including temperature, humidity, light intensity, proximity, movement, and sound levels.

3. Wireless Communication

The collected sensor data is transmitted through the RW007 Wi-Fi module using MQTT. The device also receives commands from the MQTT broker.

4. Data Processing and Storage

A Python ingestion service receives incoming telemetry and records the sensor measurements in InfluxDB for historical tracking and analysis.

5. Real-Time Visualization

Grafana retrieves the stored measurements and displays them through a monitoring dashboard called Workbench Monitor. Users can observe sensor readings, device connectivity, and workspace conditions.

6. Equipment Movement Detection

The system monitors movement and detects changes that may indicate equipment has been moved. When movement is detected, the device can provide local alerts.

7. Remote Device Control

The indicator LED can be switched on or off through MQTT commands. Physical buttons are also available to control the LED, mute or unmute the buzzer, change the LCD display page, and perform module self-tests.
Key Features
- Real-time environmental monitoring.
- Multi-sensor data collection.
- Equipment movement detection.
- FreeRTOS-based task management.
- Wi-Fi communication using the RW007 module.
- MQTT-based telemetry and device control.
- Automatic sensor data logging through InfluxDB.
- Live monitoring through Grafana dashboards.
- Remote LED control through MQTT.
- Local alerts using an indicator and buzzer.
- Physical button controls.
- Device connectivity monitoring and automatic reconnection.
- Command acknowledgment and response monitoring.
- Sensor and hardware module self-testing.
Software and Backend Components
The project uses several software components to handle communication, data storage, monitoring, and control.
Component	Purpose
STM32Cube HAL	Hardware-level communication and peripheral management
FreeRTOS	Handles multiple real-time firmware tasks
RW007	Provides wireless network connectivity
Mosquitto	Manages MQTT messaging
Python	Handles incoming sensor data and device commands
InfluxDB	Stores time-series sensor measurements
Grafana	Displays real-time readings and historical trends
Docker Compose	Manages the backend services
Testing and Verification
The firmware and monitoring system underwent hardware testing using the actual RT-Spark development board.
- Firmware version 1.1.0 was tested on the physical board on December 3, 2026.
- A 30.5-minute monitoring session successfully received and stored 367 out of 367 messages.
- Device control testing passed 25 out of 25 tests.
- Command latency testing passed 20 out of 20 tests.
- The LCD redraw performance target was not met, recording 43.657 ms against the 40 ms target.
The project also includes offline testing, simulated device testing, command validation, and system recovery checks.
Project Classification
Project Type: Embedded Systems, Internet of Things (IoT), Real-Time Operating Systems, and Remote Monitoring and Control.

Primary Objective: To develop a connected workspace monitoring system capable of tracking environmental conditions, detecting equipment movement, recording sensor data, and providing remote device control through an IoT-based architecture.
