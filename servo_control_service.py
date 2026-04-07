"""
servo_control_service.py
舵机控制服务 - 通用接口
可以通过多种方式调用
"""

import serial
import time
import json
import sys
import os
import threading
from typing import Dict, List, Tuple
from dataclasses import dataclass
import asyncio
import websockets
from flask import Flask, request, jsonify
import zmq
import pickle
import socket
import tempfile

# 基础舵机控制器
class ServoController:
    def __init__(self, baud_rate=115200):
        self.baud_rate = baud_rate
        self.connections = {}
        self.lock = threading.Lock()
    
    def get_available_ports(self):
        """获取可用串口列表"""
        import glob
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
        return ports
    
    def send_angle(self, port, angle):
        """发送角度到指定串口"""
        with self.lock:
            if angle < 90:
                angle = 90
            
            if port not in self.connections:
                try:
                    ser = serial.Serial(port, self.baud_rate, timeout=1)
                    time.sleep(2)
                    ser.reset_input_buffer()
                    self.connections[port] = ser
                except Exception as e:
                    return False, f"连接失败: {e}"
            
            try:
                self.connections[port].write(f"{angle}\n".encode())
                return True, f"{port} -> {angle}°"
            except Exception as e:
                return False, f"发送失败: {e}"

# 接口1：命令行接口
def command_line_interface():
    """命令行接口 - 可以直接在终端调用"""
    controller = ServoController()
    
    if len(sys.argv) < 3:
        print("用法: python servo_control_service.py 端口 角度")
        print("示例: python servo_control_service.py COM3 120")
        print("示例: python servo_control_service.py /dev/ttyUSB0 90")
        sys.exit(1)
    
    port = sys.argv[1]
    try:
        angle = int(sys.argv[2])
    except ValueError:
        print("错误: 角度必须是数字")
        sys.exit(1)
    
    success, message = controller.send_angle(port, angle)
    print(message)
    return 0 if success else 1

# 接口2：REST API接口
def start_rest_api(host='127.0.0.1', port=5000):
    """启动REST API服务"""
    app = Flask(__name__)
    controller = ServoController()
    
    @app.route('/servo', methods=['POST'])
    def control_servo():
        """控制舵机接口"""
        data = request.json
        if not data or 'port' not in data or 'angle' not in data:
            return jsonify({'error': '缺少参数'}), 400
        
        success, message = controller.send_angle(data['port'], data['angle'])
        return jsonify({'success': success, 'message': message})
    
    @app.route('/servo/batch', methods=['POST'])
    def control_servo_batch():
        """批量控制舵机接口"""
        data = request.json
        if not data or not isinstance(data, list):
            return jsonify({'error': '参数应为列表'}), 400
        
        results = []
        for item in data:
            if 'port' in item and 'angle' in item:
                success, message = controller.send_angle(item['port'], item['angle'])
                results.append({'port': item['port'], 'success': success, 'message': message})
        
        return jsonify({'results': results})
    
    @app.route('/ports', methods=['GET'])
    def get_ports():
        """获取可用串口列表"""
        ports = controller.get_available_ports()
        return jsonify({'ports': ports})
    
    print(f"REST API服务启动: http://{host}:{port}")
    app.run(host=host, port=port, debug=False)

# 接口3：ZeroMQ消息接口
def start_zmq_server(port=5555):
    """启动ZeroMQ消息服务器"""
    context = zmq.Context()
    socket = context.socket(zmq.REP)
    socket.bind(f"tcp://*:{port}")
    
    controller = ServoController()
    print(f"ZeroMQ服务启动: tcp://*:{port}")
    
    while True:
        try:
            # 接收消息
            message = socket.recv_json()
            
            if message.get('command') == 'set_angle':
                port_name = message.get('port')
                angle = message.get('angle')
                if port_name and angle is not None:
                    success, msg = controller.send_angle(port_name, angle)
                    socket.send_json({'success': success, 'message': msg})
                else:
                    socket.send_json({'success': False, 'message': '参数错误'})
            
            elif message.get('command') == 'get_ports':
                ports = controller.get_available_ports()
                socket.send_json({'ports': ports})
            
            else:
                socket.send_json({'success': False, 'message': '未知命令'})
        
        except KeyboardInterrupt:
            break
        except Exception as e:
            socket.send_json({'success': False, 'message': str(e)})
    
    socket.close()
    context.term()

# 接口4：Unix Socket接口（Linux/macOS）
def start_unix_socket_server(socket_path='/tmp/servo_control.sock'):
    """启动Unix Socket服务器（仅限Linux/macOS）"""
    if os.path.exists(socket_path):
        os.unlink(socket_path)
    
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(socket_path)
    server.listen(1)
    
    controller = ServoController()
    print(f"Unix Socket服务启动: {socket_path}")
    
    while True:
        try:
            conn, addr = server.accept()
            data = conn.recv(1024)
            
            if data:
                try:
                    command = pickle.loads(data)
                    if isinstance(command, dict) and 'port' in command and 'angle' in command:
                        success, msg = controller.send_angle(command['port'], command['angle'])
                        conn.send(pickle.dumps({'success': success, 'message': msg}))
                except Exception as e:
                    conn.send(pickle.dumps({'success': False, 'message': str(e)}))
            
            conn.close()
        
        except KeyboardInterrupt:
            break
    
    server.close()
    if os.path.exists(socket_path):
        os.unlink(socket_path)

# 接口5：WebSocket接口
async def websocket_server(websocket, path):
    """WebSocket服务器"""
    controller = ServoController()
    
    async for message in websocket:
        try:
            data = json.loads(message)
            if 'port' in data and 'angle' in data:
                success, msg = controller.send_angle(data['port'], data['angle'])
                await websocket.send(json.dumps({'success': success, 'message': msg}))
            elif 'command' in data and data['command'] == 'get_ports':
                ports = controller.get_available_ports()
                await websocket.send(json.dumps({'ports': ports}))
        except Exception as e:
            await websocket.send(json.dumps({'success': False, 'message': str(e)}))

def start_websocket_server(host='127.0.0.1', port=8765):
    """启动WebSocket服务器"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    start_server = websockets.serve(websocket_server, host, port)
    print(f"WebSocket服务启动: ws://{host}:{port}")
    loop.run_until_complete(start_server)
    loop.run_forever()

# 接口6：文件监听接口
def start_file_watcher(watch_file='/tmp/servo_command.txt'):
    """文件监听接口 - 监控文件变化执行命令"""
    import time
    import hashlib
    
    controller = ServoController()
    last_hash = None
    
    print(f"文件监听服务启动: {watch_file}")
    print("写入格式: PORT:ANGLE 或 PORT1,PORT2:ANGLE1,ANGLE2")
    
    while True:
        try:
            if os.path.exists(watch_file):
                with open(watch_file, 'r') as f:
                    content = f.read().strip()
                    current_hash = hashlib.md5(content.encode()).hexdigest()
                    
                    if content and current_hash != last_hash:
                        last_hash = current_hash
                        print(f"执行命令: {content}")
                        
                        if ':' in content:
                            ports_part, angles_part = content.split(':', 1)
                            ports = [p.strip() for p in ports_part.split(',') if p.strip()]
                            angles = [int(a.strip()) for a in angles_part.split(',') if a.strip()]
                            
                            for i, port in enumerate(ports):
                                if i < len(angles):
                                    success, msg = controller.send_angle(port, angles[i])
                                    print(msg)
            
            time.sleep(0.5)
        
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"错误: {e}")
            time.sleep(1)

# 接口7：环境变量接口
def env_var_interface():
    """环境变量接口 - 通过环境变量传递命令"""
    import os
    
    controller = ServoController()
    
    # 从环境变量读取命令
    servo_cmd = os.environ.get('SERVO_CMD')
    if servo_cmd:
        try:
            if ':' in servo_cmd:
                ports_part, angles_part = servo_cmd.split(':', 1)
                ports = [p.strip() for p in ports_part.split(',') if p.strip()]
                angles = [int(a.strip()) for a in angles_part.split(',') if a.strip()]
                
                for i, port in enumerate(ports):
                    if i < len(angles):
                        success, msg = controller.send_angle(port, angles[i])
                        print(msg)
        except Exception as e:
            print(f"错误: {e}")
            return 1
    
    return 0

# 统一启动接口
def main():
    """主入口函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='舵机控制服务')
    parser.add_argument('--mode', choices=['cli', 'rest', 'zmq', 'unix', 'websocket', 'file', 'env'], 
                       default='cli', help='运行模式')
    parser.add_argument('--host', default='127.0.0.1', help='服务器主机')
    parser.add_argument('--port', type=int, default=5000, help='服务器端口')
    parser.add_argument('--socket', default='/tmp/servo_control.sock', help='Unix Socket路径')
    parser.add_argument('--watch', default='/tmp/servo_command.txt', help='监控文件路径')
    parser.add_argument('--servo-port', help='舵机串口号（CLI模式使用）')
    parser.add_argument('--angle', type=int, help='舵机角度（CLI模式使用）')
    
    args = parser.parse_args()
    
    if args.mode == 'cli':
        if args.servo_port and args.angle is not None:
            controller = ServoController()
            success, message = controller.send_angle(args.servo_port, args.angle)
            print(message)
        else:
            command_line_interface()
    
    elif args.mode == 'rest':
        start_rest_api(args.host, args.port)
    
    elif args.mode == 'zmq':
        start_zmq_server(args.port)
    
    elif args.mode == 'unix':
        if sys.platform.startswith('win'):
            print("错误: Unix Socket仅支持Linux/macOS")
            return 1
        start_unix_socket_server(args.socket)
    
    elif args.mode == 'websocket':
        start_websocket_server(args.host, args.port)
    
    elif args.mode == 'file':
        start_file_watcher(args.watch)
    
    elif args.mode == 'env':
        return env_var_interface()

if __name__ == "__main__":
    sys.exit(main())