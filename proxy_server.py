#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
服务器B - 中转API服务
功能：
1. 接收客户端上传的任意文件
2. 保存到固定目录 /usr/local/apps/test_data
3. 转发检测请求到服务器A
"""
from flask import Flask, request, jsonify
import requests
import os
from pathlib import Path
from datetime import datetime
import traceback

app = Flask(__name__)

# ========================================
# 配置区域
# ========================================

# 服务器A的API地址
API_SERVER_A = "http://45.120.102.120:10025/detect/batch/urls"

# 文件服务器配置（固定路径）
FILE_SERVER_ROOT = Path("/usr/local/apps/test_data")
FILE_SERVER_PORT = 20006

# 服务器B的公网IP（就是你SSH登录的那个IP）
SERVER_B_PUBLIC_URL = "http://45.120.103.27"

# ========================================
# API 端点
# ========================================

@app.route('/health', methods=['GET'])
def health_check():
    """健康检查"""
    return jsonify({
        "status": "ok",
        "service": "proxy_server",
        "file_server_root": str(FILE_SERVER_ROOT.absolute()),
        "api_server_a": API_SERVER_A,
        "server_b_url": SERVER_B_PUBLIC_URL
    })


@app.route('/upload', methods=['POST'])
def upload_files():
    """
    接收客户端上传的文件（任意文件名）
    
    期望的表单数据:
    - whiteboard: 原始图像文件（文件名由客户端决定）
    - annotated: 标注图像文件（文件名由客户端决定）
    
    返回:
    {
        "whiteboard_url": "http://45.120.103.27:20006/xxxxx.bmp",
        "annotated_url": "http://45.120.103.27:20006/xxxxx.bmp"
    }
    """
    try:
        # 检查文件是否存在
        if 'whiteboard' not in request.files:
            return jsonify({"error": "Missing 'whiteboard' file"}), 400
        if 'annotated' not in request.files:
            return jsonify({"error": "Missing 'annotated' file"}), 400
        
        whiteboard = request.files['whiteboard']
        annotated = request.files['annotated']
        
        # 检查文件名
        if whiteboard.filename == '':
            return jsonify({"error": "Whiteboard filename is empty"}), 400
        if annotated.filename == '':
            return jsonify({"error": "Annotated filename is empty"}), 400
        
        # 确保文件服务器目录存在
        FILE_SERVER_ROOT.mkdir(parents=True, exist_ok=True)
        
        # 生成唯一文件名（时间戳 + 原始文件名）
        # 这样可以处理任意文件名，不会冲突
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        
        # 保留客户端上传的原始文件名
        wb_filename = f"{timestamp}_wb_{whiteboard.filename}"
        ann_filename = f"{timestamp}_ann_{annotated.filename}"
        
        # 保存到固定路径 /usr/local/apps/test_data
        wb_path = FILE_SERVER_ROOT / wb_filename
        ann_path = FILE_SERVER_ROOT / ann_filename
        
        whiteboard.save(str(wb_path))
        annotated.save(str(ann_path))
        
        print(f"✅ 文件已保存到服务器B:")
        print(f"   Whiteboard: {wb_path}")
        print(f"   Annotated: {ann_path}")
        
        # 生成可访问的URL（服务器B的HTTP文件服务器）
        wb_url = f"{SERVER_B_PUBLIC_URL}:{FILE_SERVER_PORT}/{wb_filename}"
        ann_url = f"{SERVER_B_PUBLIC_URL}:{FILE_SERVER_PORT}/{ann_filename}"
        
        print(f"📄 文件URL:")
        print(f"   Whiteboard: {wb_url}")
        print(f"   Annotated: {ann_url}")
        
        return jsonify({
            "status": "success",
            "whiteboard_url": wb_url,
            "annotated_url": ann_url,
            "whiteboard_filename": wb_filename,
            "annotated_filename": ann_filename,
            "saved_to": str(FILE_SERVER_ROOT.absolute())
        }), 200
        
    except Exception as e:
        print(f"❌ 上传失败: {str(e)}")
        traceback.print_exc()
        return jsonify({
            "error": str(e),
            "traceback": traceback.format_exc()
        }), 500


@app.route('/detect', methods=['POST'])
def detect():
    """
    转发检测请求到服务器A
    
    期望的JSON数据:
    {
        "whiteboard_urls": ["http://45.120.103.27:20006/xxxxx.bmp"],
        "annotated_urls": ["http://45.120.103.27:20006/xxxxx.bmp"]
    }
    
    返回: 服务器A的响应
    """
    try:
        data = request.json
        
        if not data:
            return jsonify({"error": "No JSON data provided"}), 400
        
        if 'whiteboard_urls' not in data or 'annotated_urls' not in data:
            return jsonify({"error": "Missing 'whiteboard_urls' or 'annotated_urls'"}), 400
        
        print(f"\n{'='*60}")
        print(f"🔍 转发检测请求到服务器A")
        print(f"{'='*60}")
        print(f"API URL: {API_SERVER_A}")
        print(f"Whiteboard URLs: {data['whiteboard_urls']}")
        print(f"Annotated URLs: {data['annotated_urls']}")
        
        # 从服务器B调用服务器A的API（B在A的白名单内）
        response = requests.post(
            API_SERVER_A,
            json={
                "whiteboard_urls": data['whiteboard_urls'],
                "annotated_urls": data['annotated_urls']
            },
            timeout=1200  # 20分钟超时
        )
        
        print(f"✅ 服务器A响应状态码: {response.status_code}")
        
        if response.status_code != 200:
            print(f"❌ 服务器A返回错误: {response.text}")
            return jsonify({
                "error": f"API Server A returned {response.status_code}",
                "detail": response.text
            }), response.status_code
        
        result = response.json()
        print(f"✅ 检测完成，返回结果")
        
        return jsonify(result), 200
        
    except requests.exceptions.Timeout:
        print(f"❌ 请求超时")
        return jsonify({"error": "Request to API Server A timeout"}), 504
    except requests.exceptions.ConnectionError as e:
        print(f"❌ 连接错误: {str(e)}")
        return jsonify({"error": f"Cannot connect to API Server A: {str(e)}"}), 502
    except Exception as e:
        print(f"❌ 检测失败: {str(e)}")
        traceback.print_exc()
        return jsonify({
            "error": str(e),
            "traceback": traceback.format_exc()
        }), 500


if __name__ == '__main__':
    print("="*60)
    print("🚀 服务器B - 中转服务启动")
    print("="*60)
    print(f"📁 文件存储路径: {FILE_SERVER_ROOT.absolute()}")
    print(f"🌐 文件服务器端口: {FILE_SERVER_PORT}")
    print(f"🔗 API服务器A: {API_SERVER_A}")
    print(f"🌍 服务器B地址: {SERVER_B_PUBLIC_URL}")
    print(f"🚪 中转服务端口: 5000")
    print("="*60)
    print(f"📝 使用方式:")
    print(f"   健康检查: curl {SERVER_B_PUBLIC_URL}:5000/health")
    print(f"   上传文件: POST {SERVER_B_PUBLIC_URL}:5000/upload")
    print(f"   调用检测: POST {SERVER_B_PUBLIC_URL}:5000/detect")
    print("="*60)
    
    # 监听所有IP，允许外部访问
    app.run(host='0.0.0.0', port=5000, debug=True)