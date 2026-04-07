import serial
import time
import sys
import glob

class SimpleServoController:
    def __init__(self, baud_rate=115200):
        self.baud_rate = baud_rate
        self.connections = {}
    
    def get_available_ports(self):
        """获取可用的串口列表"""
        ports = []
        
        if sys.platform.startswith('win'):
            for i in range(1, 20):
                port = f'COM{i}'
                try:
                    s = serial.Serial(port)
                    s.close()
                    ports.append(port)
                except:
                    pass
        elif sys.platform.startswith('linux'):
            patterns = ['/dev/ttyUSB*', '/dev/ttyACM*', '/dev/ttyS*']
            for pattern in patterns:
                ports.extend(glob.glob(pattern))
        elif sys.platform.startswith('darwin'):
            patterns = ['/dev/tty.usb*', '/dev/tty.wchusb*']
            for pattern in patterns:
                ports.extend(glob.glob(pattern))
        
        return sorted(list(set(ports)))
    
    def connect_port(self, port):
        """连接到指定串口"""
        if port in self.connections:
            return True
        
        try:
            # Linux端口格式处理
            if sys.platform.startswith('linux') and not port.startswith('/dev/'):
                if 'tty' in port:
                    port = f'/dev/{port}'
            
            ser = serial.Serial(port=port, baudrate=self.baud_rate, timeout=1)
            time.sleep(2)  # 等待ESP32初始化
            ser.reset_input_buffer()
            
            self.connections[port] = ser
            return True
        except Exception as e:
            print(f"连接失败: {e}")
            return False
    
    def send_angle(self, port, angle):
        """发送角度到指定串口"""
        if not self.connect_port(port):
            return False
        
        if angle < 0 or angle > 180:
            return False
        
        # 角度限制：小于90度自动调整为90度
        if angle < 90:
            angle = 90
        
        try:
            # 发送角度指令
            command = f"{angle}\n"
            self.connections[port].write(command.encode())
            return True
        except Exception as e:
            print(f"发送失败: {e}")
            return False
    
    def parse_and_execute(self, command):
        """解析并执行命令"""
        command = command.strip()
        if not command:
            return False
        
        # 格式1: COMx: 角度
        if ':' in command:
            parts = command.split(':')
            if len(parts) == 2:
                port_part = parts[0].strip()
                angle_part = parts[1].strip()
                
                # 提取端口
                ports = [p.strip() for p in port_part.split() if p.strip()]
                
                # 提取角度
                angles = []
                for a in angle_part.split():
                    try:
                        angles.append(int(a))
                    except:
                        continue
                
                if not ports or not angles:
                    return False
                
                # 执行控制
                for i, port in enumerate(ports):
                    angle_idx = min(i, len(angles) - 1)
                    if self.send_angle(port, angles[angle_idx]):
                        print(f"{port} -> {angles[angle_idx]}")
                    else:
                        print(f"{port} 控制失败")
                return True
        
        return False
    
    def close_all(self):
        """关闭所有连接"""
        for port, ser in self.connections.items():
            ser.close()
        self.connections.clear()

def main():
    controller = SimpleServoController()
    
    # 显示可用串口
    print("搜索可用串口...")
    ports = controller.get_available_ports()
    if ports:
        print("可用串口:", ports)
    else:
        print("未找到可用串口")
    print()
    
    print("ESP32舵机控制器")
    print("命令格式: COMx: 角度")
    print("         COMx COMy: 角度 角度")
    print("         COMx COMy COMz: 角度 角度")
    print("注意: 角度小于90度会自动调整为90度")
    print("输入 'quit' 退出")
    print()
    
    # 演示命令
    print("示例命令:")
    print("  COM3: 120    # COM3口舵机转到120度")
    print("  COM3 COM4: 120 20  # COM3转120度, COM4转20度")
    print("  COM1 COM2 COM5: 0 90  # COM1转0度, COM2转90度, COM5转90度")
    print()
    
    while True:
        try:
            cmd = input("> ").strip()
            
            if cmd.lower() in ['quit', 'exit', 'q']:
                break
            
            if not controller.parse_and_execute(cmd):
                print("无效命令格式")
        
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"错误: {e}")
    
    controller.close_all()
    print("程序结束")

if __name__ == "__main__":
    main()