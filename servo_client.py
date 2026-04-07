"""
servo_client.py
舵机控制客户端库 - 现有机器人代码可以直接import使用
"""

import requests
import zmq
import json
import subprocess
import os
import sys
import pickle
import socket
import asyncio
import websockets
from typing import Dict, List, Tuple, Any

class ServoClient:
    """通用舵机控制客户端"""
    
    @staticmethod
    def via_cli(port: str, angle: int) -> Tuple[bool, str]:
        """通过命令行调用"""
        cmd = [sys.executable, 'servo_control_service.py', '--mode', 'cli', 
               '--servo-port', port, '--angle', str(angle)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.returncode == 0, result.stdout.strip()
    
    @staticmethod
    def via_rest(port: str, angle: int, server_url='http://127.0.0.1:5000') -> Tuple[bool, str]:
        """通过REST API调用"""
        try:
            response = requests.post(f"{server_url}/servo", 
                                   json={'port': port, 'angle': angle}, timeout=5)
            data = response.json()
            return data.get('success', False), data.get('message', '')
        except Exception as e:
            return False, f"REST调用失败: {e}"
    
    @staticmethod
    def via_zmq(port: str, angle: int, server_addr='tcp://127.0.0.1:5555') -> Tuple[bool, str]:
        """通过ZeroMQ调用"""
        context = zmq.Context()
        socket = context.socket(zmq.REQ)
        socket.connect(server_addr)
        
        try:
            socket.send_json({'command': 'set_angle', 'port': port, 'angle': angle})
            response = socket.recv_json()
            return response.get('success', False), response.get('message', '')
        except Exception as e:
            return False, f"ZeroMQ调用失败: {e}"
        finally:
            socket.close()
            context.term()
    
    @staticmethod
    def via_unix_socket(port: str, angle: int, socket_path='/tmp/servo_control.sock') -> Tuple[bool, str]:
        """通过Unix Socket调用"""
        if not os.path.exists(socket_path):
            return False, f"Socket文件不存在: {socket_path}"
        
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(socket_path)
            client.send(pickle.dumps({'port': port, 'angle': angle}))
            response = pickle.loads(client.recv(1024))
            return response.get('success', False), response.get('message', '')
        except Exception as e:
            return False, f"Unix Socket调用失败: {e}"
        finally:
            client.close()
    
    @staticmethod
    async def via_websocket(port: str, angle: int, server_url='ws://127.0.0.1:8765') -> Tuple[bool, str]:
        """通过WebSocket调用"""
        try:
            async with websockets.connect(server_url) as websocket:
                await websocket.send(json.dumps({'port': port, 'angle': angle}))
                response = json.loads(await websocket.recv())
                return response.get('success', False), response.get('message', '')
        except Exception as e:
            return False, f"WebSocket调用失败: {e}"
    
    @staticmethod
    def via_file(port: str, angle: int, file_path='/tmp/servo_command.txt'):
        """通过文件写入调用"""
        try:
            with open(file_path, 'w') as f:
                f.write(f"{port}:{angle}")
            return True, f"命令已写入文件: {file_path}"
        except Exception as e:
            return False, f"文件写入失败: {e}"
    
    @staticmethod
    def via_env_var(port: str, angle: int):
        """通过环境变量调用"""
        try:
            os.environ['SERVO_CMD'] = f"{port}:{angle}"
            result = subprocess.run([sys.executable, 'servo_control_service.py', '--mode', 'env'], 
                                  capture_output=True, text=True)
            return result.returncode == 0, result.stdout.strip()
        except Exception as e:
            return False, f"环境变量调用失败: {e}"

# 简化接口函数
def set_servo_angle(port: str, angle: int, method: str = 'auto') -> bool:
    """
    设置舵机角度 - 通用接口函数
    
    Args:
        port: 串口号
        angle: 角度值
        method: 调用方法 (auto, cli, rest, zmq, unix, websocket, file, env)
    
    Returns:
        是否成功
    """
    client = ServoClient()
    
    if method == 'auto':
        # 自动选择可用的方法
        methods = ['rest', 'zmq', 'websocket', 'unix', 'cli']
    else:
        methods = [method]
    
    for method in methods:
        try:
            if method == 'cli':
                success, message = client.via_cli(port, angle)
            elif method == 'rest':
                success, message = client.via_rest(port, angle)
            elif method == 'zmq':
                success, message = client.via_zmq(port, angle)
            elif method == 'unix':
                success, message = client.via_unix_socket(port, angle)
            elif method == 'websocket':
                success, message = asyncio.run(client.via_websocket(port, angle))
            elif method == 'file':
                success, message = client.via_file(port, angle)
            elif method == 'env':
                success, message = client.via_env_var(port, angle)
            else:
                continue
            
            if success:
                return True
        except:
            continue
    
    return False

# 批量控制接口
def set_servo_angles(port_angle_pairs: List[Tuple[str, int]], method: str = 'auto') -> bool:
    """
    批量设置舵机角度
    
    Args:
        port_angle_pairs: [(port1, angle1), (port2, angle2), ...]
        method: 调用方法
    
    Returns:
        是否全部成功
    """
    all_success = True
    for port, angle in port_angle_pairs:
        success = set_servo_angle(port, angle, method)
        if not success:
            all_success = False
    
    return all_success

# 测试代码
if __name__ == "__main__":
    # 示例1：通过REST API控制
    success = set_servo_angle("COM3", 120, method="rest")
    print(f"控制结果: {success}")
    
    # 示例2：批量控制
    commands = [("COM3", 120), ("COM4", 20), ("COM5", 90)]
    success = set_servo_angles(commands, method="zmq")
    print(f"批量控制结果: {success}")