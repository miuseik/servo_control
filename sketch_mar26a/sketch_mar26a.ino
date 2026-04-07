/*
 * ESP32 Servo Controller v1.0
 * 引脚: GPIO15
 * 协议: 串口角度指令 (0-180)
 */

#include <Arduino.h>

// 硬件配置
#define SERVO_PIN 15           // 舵机信号引脚
#define SERIAL_BAUD 115200     // 串口波特率
#define SERVO_PERIOD 20000     // 舵机周期(20ms, 50Hz)

// 舵机参数
struct ServoConfig {
  uint16_t min_pulse;  // 最小脉宽(us)
  uint16_t max_pulse;  // 最大脉宽(us)
  uint8_t angle;       // 当前角度(0-180)
};

// 全局变量
static ServoConfig servo = {500, 2400, 90};
static uint32_t last_pulse_time = 0;
static uint32_t last_command_time = 0;
static uint8_t target_angle = 90;
static uint8_t current_angle = 90;
static bool angle_changed = false;

// 初始化舵机
void servo_init() {
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
}

// 计算脉宽
uint16_t calculate_pulse_width(uint8_t angle) {
  if (angle > 180) angle = 180;
  return map(angle, 0, 180, servo.min_pulse, servo.max_pulse);
}

// 发送舵机脉冲
void send_servo_pulse(uint8_t angle) {
  uint16_t pulse_width = calculate_pulse_width(angle);
  
  digitalWrite(SERVO_PIN, HIGH);
  delayMicroseconds(pulse_width);
  digitalWrite(SERVO_PIN, LOW);
}

// 处理串口命令
void process_command(const char* cmd) {
  if (!cmd || !*cmd) return;
  
  char* endptr;
  long value = strtol(cmd, &endptr, 10);
  
  if (endptr != cmd && *endptr == '\0') {
    if (value >= 0 && value <= 180) {
      target_angle = (uint8_t)value;
      angle_changed = true;
      last_command_time = millis();
    }
  }
}

// 读取串口命令
bool read_serial_command(char* buffer, size_t size) {
  static String input = "";
  
  while (Serial.available()) {
    char c = Serial.read();
    
    if (c == '\n' || c == '\r') {
      if (input.length() > 0) {
        strncpy(buffer, input.c_str(), size - 1);
        buffer[size - 1] = '\0';
        input = "";
        return true;
      }
    } else if (input.length() < 64) {
      input += c;
    }
  }
  
  return false;
}

// 平滑移动到目标角度
void update_servo_angle() {
  if (!angle_changed && current_angle == target_angle) {
    return;
  }
  
  // 平滑过渡
  if (current_angle < target_angle) {
    current_angle++;
  } else if (current_angle > target_angle) {
    current_angle--;
  } else {
    angle_changed = false;
  }
}

// 系统初始化
void setup() {
  Serial.begin(SERIAL_BAUD);
  servo_init();
  
  // 禁用看门狗以防止重启
  disableCore0WDT();
  disableCore1WDT();
  disableLoopWDT();
  
  // 启动信息
  Serial.println("ESP32 Servo Controller v1.0");
  Serial.println("Ready");
  Serial.print("Pin: GPIO");
  Serial.println(SERVO_PIN);
  Serial.println("Format: 0-180");
}

// 主循环
void loop() {
  char cmd[32];
  
  // 读取串口命令
  if (read_serial_command(cmd, sizeof(cmd))) {
    process_command(cmd);
  }
  
  // 更新角度
  update_servo_angle();
  
  // 发送舵机脉冲
  uint32_t now = micros();
  if (now - last_pulse_time >= SERVO_PERIOD) {
    send_servo_pulse(current_angle);
    last_pulse_time = now;
  }
}