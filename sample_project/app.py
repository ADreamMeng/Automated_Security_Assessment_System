"""
示例 Flask 应用 - 仅供本地安全教学使用
⚠️ 警告：此应用包含故意设计的安全漏洞，禁止部署到任何网络环境！
"""

from flask import Flask, request, jsonify
import os
import subprocess
import pickle
import sqlite3
import hashlib

app = Flask(__name__)

# 硬编码密钥（安全漏洞 #1）
SECRET_KEY = "super_secret_key_12345"
API_KEY = "sk-1234567890abcdef"

# 初始化数据库
def init_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY, username TEXT, password TEXT, email TEXT)''')
    # 插入测试数据
    c.execute("INSERT OR IGNORE INTO users VALUES (1, 'admin', 'admin123', 'admin@example.com')")
    c.execute("INSERT OR IGNORE INTO users VALUES (2, 'user', 'password123', 'user@example.com')")
    conn.commit()
    conn.close()

@app.route('/')
def index():
    return """
    <h1>示例应用</h1>
    <p>⚠️ 此应用仅供安全教学演示，包含故意设计的漏洞</p>
    <ul>
        <li><a href="/search?name=admin">搜索用户 (SQL注入)</a></li>
        <li><a href="/ping?host=127.0.0.1">Ping测试 (命令注入)</a></li>
        <li><a href="/read?file=README.md">读取文件 (路径遍历)</a></li>
        <li><a href="/execute?data=test">执行操作 (反序列化)</a></li>
    </ul>
    """

# 漏洞 #1: SQL注入
@app.route('/search')
def search():
    name = request.args.get('name', '')
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    # 不安全的字符串拼接SQL查询
    query = f"SELECT * FROM users WHERE username = '{name}'"
    try:
        c.execute(query)
        results = c.fetchall()
        return jsonify([{"id": r[0], "username": r[1], "email": r[3]} for r in results])
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        conn.close()

# 漏洞 #2: 命令注入
@app.route('/ping')
def ping():
    host = request.args.get('host', '127.0.0.1')
    # 不安全的命令执行
    try:
        result = subprocess.run(
            f"ping -n 1 {host}",
            shell=True,
            capture_output=True,
            text=True,
            timeout=5
        )
        return jsonify({"output": result.stdout, "error": result.stderr})
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Timeout"}), 500

# 漏洞 #3: 路径遍历
@app.route('/read')
def read_file():
    filename = request.args.get('file', '')
    # 不安全的文件读取，没有路径验证
    try:
        with open(filename, 'r') as f:
            content = f.read()
        return jsonify({"content": content})
    except FileNotFoundError:
        return jsonify({"error": "File not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# 漏洞 #4: 不安全反序列化
@app.route('/execute', methods=['POST'])
def execute():
    data = request.get_data(as_text=True)
    # 不安全的pickle反序列化
    try:
        obj = pickle.loads(data.encode())
        return jsonify({"result": str(obj)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# 漏洞 #5: 硬编码凭据的管理接口
@app.route('/admin/backup')
def admin_backup():
    # 使用硬编码密钥进行身份验证
    token = request.headers.get('Authorization', '')
    if token != f"Bearer {SECRET_KEY}":
        return jsonify({"error": "Unauthorized"}), 401

    # 执行备份操作
    backup_file = f"backup_{hashlib.md5(str(os.time()).encode()).hexdigest()}.db"
    subprocess.run(f"cp users.db {backup_file}", shell=True)
    return jsonify({"backup": backup_file})

if __name__ == '__main__':
    init_db()
    # 不安全的配置：监听所有接口，调试模式开启
    app.run(host='0.0.0.0', port=5000, debug=True)
