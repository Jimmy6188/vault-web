"""
Vault Web — 本地账户/密钥管理工具
单文件 Flask 后端，启动后浏览器访问 http://127.0.0.1:5760
"""

import os
import json
import uuid
import sqlite3
import tempfile
from datetime import datetime
from functools import wraps

from flask import Flask, request, jsonify, render_template, send_file, after_this_request

from crypto_utils import (
    hash_password, verify_password,
    derive_encryption_key, encrypt_data, decrypt_data,
    encrypt_entry, decrypt_entry,
)
from import_utils import parse_excel_or_csv, map_columns, rows_to_entries

# --- 配置 ---
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "vault.db")
PORT = 5760
HOST = "127.0.0.1"

app = Flask(__name__)
app.secret_key = os.urandom(32)

# 全局状态（运行时）
_session = {
    "unlocked": False,
    "encryption_key": None,
}


# --- 数据库操作 ---

def get_db() -> sqlite3.Connection:
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS entries (
            id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            website TEXT,
            api_url TEXT,
            api_key TEXT,
            username TEXT,
            password TEXT,
            category TEXT DEFAULT 'Other',
            notes TEXT,
            custom_fields TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        );
    """)
    conn.commit()
    conn.close()


# --- 认证装饰器 ---

def require_unlocked(f):
    """要求已解锁才能访问的 API"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not _session["unlocked"]:
            return jsonify({"error": "请先解锁数据库"}), 401
        return f(*args, **kwargs)
    return decorated


# --- 页面路由 ---

@app.route("/")
def index():
    return render_template("index.html")


# --- API: 状态与解锁 ---

@app.route("/api/status")
def api_status():
    """检查数据库状态"""
    conn = get_db()
    cursor = conn.execute("SELECT value FROM meta WHERE key='password_hash'")
    row = cursor.fetchone()
    conn.close()
    return jsonify({
        "has_password": row is not None,
        "unlocked": _session["unlocked"],
    })


@app.route("/api/setup", methods=["POST"])
def api_setup():
    """首次使用：设置主密码和安全问题"""
    data = request.get_json(silent=True) or {}
    password = data.get("password", "")
    security_question = data.get("security_question", "")
    security_answer = data.get("security_answer", "")

    if len(password) < 4:
        return jsonify({"error": "密码至少 4 位"}), 400
    if not security_question:
        return jsonify({"error": "请设置安全问题"}), 400
    if len(security_answer) < 2:
        return jsonify({"error": "安全问题答案至少 2 个字符"}), 400

    conn = get_db()
    cursor = conn.execute("SELECT value FROM meta WHERE key='password_hash'")
    if cursor.fetchone():
        conn.close()
        return jsonify({"error": "密码已存在，请使用解锁"}), 400

    pw_hash, salt = hash_password(password)
    # 安全问题答案也用同样方式哈希存储
    answer_hash, answer_salt = hash_password(security_answer.lower())

    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("password_hash", pw_hash))
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("salt", salt.hex()))
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("security_question", security_question))
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("security_answer_hash", answer_hash))
    conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("security_answer_salt", answer_salt.hex()))
    conn.commit()
    conn.close()

    _session["unlocked"] = True
    _session["encryption_key"] = derive_encryption_key(password, salt)

    return jsonify({"ok": True})


@app.route("/api/unlock", methods=["POST"])
def api_unlock():
    """输入主密码解锁"""
    data = request.get_json(silent=True) or {}
    password = data.get("password", "")

    conn = get_db()
    cursor = conn.execute("SELECT value FROM meta WHERE key='password_hash'")
    pw_row = cursor.fetchone()
    cursor = conn.execute("SELECT value FROM meta WHERE key='salt'")
    salt_row = cursor.fetchone()
    conn.close()

    if not pw_row or not salt_row:
        return jsonify({"error": "尚未设置主密码"}), 400

    salt = bytes.fromhex(salt_row["value"])
    if not verify_password(password, pw_row["value"], salt):
        return jsonify({"error": "密码错误"}), 401

    _session["unlocked"] = True
    _session["encryption_key"] = derive_encryption_key(password, salt)

    return jsonify({"ok": True})


@app.route("/api/lock", methods=["POST"])
def api_lock():
    """锁定数据库"""
    _session["unlocked"] = False
    _session["encryption_key"] = None
    return jsonify({"ok": True})


@app.route("/api/security-question")
def api_security_question():
    """获取安全问题（无需解锁，用于忘记密码流程）"""
    conn = get_db()
    row = conn.execute("SELECT value FROM meta WHERE key='security_question'").fetchone()
    conn.close()
    if row:
        return jsonify({"question": row["value"]})
    return jsonify({"question": None})


@app.route("/api/verify-answer", methods=["POST"])
def api_verify_answer():
    """验证安全问题答案（无需解锁）"""
    data = request.get_json(silent=True) or {}
    answer = data.get("answer", "").strip().lower()

    if not answer:
        return jsonify({"error": "请输入答案"}), 400

    conn = get_db()
    hash_row = conn.execute("SELECT value FROM meta WHERE key='security_answer_hash'").fetchone()
    salt_row = conn.execute("SELECT value FROM meta WHERE key='security_answer_salt'").fetchone()
    conn.close()

    if not hash_row or not salt_row:
        return jsonify({"error": "未设置安全问题"}), 400

    salt = bytes.fromhex(salt_row["value"])
    if not verify_password(answer, hash_row["value"], salt):
        return jsonify({"error": "答案错误"}), 401

    return jsonify({"ok": True})


@app.route("/api/reset", methods=["POST"])
def api_reset():
    """重置：删除所有数据和密码（需先通过安全问题验证，前端保证）"""
    _session["unlocked"] = False
    _session["encryption_key"] = None
    conn = get_db()
    conn.execute("DELETE FROM entries")
    conn.execute("DELETE FROM meta")
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/change-password", methods=["POST"])
@require_unlocked
def api_change_password():
    """修改主密码（重新加密所有条目）"""
    data = request.get_json(silent=True) or {}
    old_password = data.get("old_password", "")
    new_password = data.get("new_password", "")

    if len(new_password) < 4:
        return jsonify({"error": "新密码至少 4 位"}), 400

    # 验证旧密码
    conn = get_db()
    cursor = conn.execute("SELECT value FROM meta WHERE key='password_hash'")
    pw_row = cursor.fetchone()
    cursor = conn.execute("SELECT value FROM meta WHERE key='salt'")
    salt_row = cursor.fetchone()

    salt = bytes.fromhex(salt_row["value"])
    if not verify_password(old_password, pw_row["value"], salt):
        conn.close()
        return jsonify({"error": "旧密码错误"}), 401

    # 生成新 salt 和新密钥
    new_pw_hash, new_salt = hash_password(new_password)
    old_key = _session["encryption_key"]
    new_key = derive_encryption_key(new_password, new_salt)

    # 重新加密所有条目
    rows = conn.execute("SELECT * FROM entries").fetchall()
    for row in rows:
        entry = dict(row)
        entry["custom_fields"] = json.loads(entry["custom_fields"])
        # 先用旧密钥解密
        entry = decrypt_entry(entry, old_key)
        # 再用新密钥加密
        entry = encrypt_entry(entry, new_key)
        conn.execute(
            "UPDATE entries SET api_key=:api_key, password=:password WHERE id=:id",
            {"api_key": entry["api_key"], "password": entry["password"], "id": entry["id"]},
        )

    # 更新密码哈希
    conn.execute("UPDATE meta SET value=? WHERE key='password_hash'", (new_pw_hash,))
    conn.execute("UPDATE meta SET value=? WHERE key='salt'", (new_salt.hex(),))
    conn.commit()
    conn.close()

    _session["encryption_key"] = new_key
    return jsonify({"ok": True})


# --- API: 条目 CRUD ---

@app.route("/api/entries")
@require_unlocked
def api_list_entries():
    """获取所有条目（支持搜索）"""
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    conn = get_db()
    query = "SELECT * FROM entries WHERE 1=1"
    params = []

    if search:
        query += " AND (provider LIKE ? OR website LIKE ? OR username LIKE ? OR notes LIKE ? OR custom_fields LIKE ?)"
        like = f"%{search}%"
        params.extend([like] * 5)

    if category:
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY updated_at DESC"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    entries = []
    for row in rows:
        entry = dict(row)
        entry["custom_fields"] = json.loads(entry["custom_fields"])
        entry = decrypt_entry(entry, _session["encryption_key"])
        entries.append(entry)

    return jsonify(entries)


@app.route("/api/entries", methods=["POST"])
@require_unlocked
def api_create_entry():
    """创建新条目"""
    data = request.get_json(silent=True) or {}
    if not data.get("provider", "").strip():
        return jsonify({"error": "提供商名称为必填项"}), 400

    now = datetime.now().isoformat()
    entry = {
        "id": str(uuid.uuid4()),
        "provider": data.get("provider", "未命名"),
        "website": data.get("website", ""),
        "api_url": data.get("api_url", ""),
        "api_key": data.get("api_key", ""),
        "username": data.get("username", ""),
        "password": data.get("password", ""),
        "category": data.get("category", "Other"),
        "notes": data.get("notes", ""),
        "custom_fields": json.dumps(data.get("custom_fields", {}), ensure_ascii=False),
        "created_at": now,
        "updated_at": now,
    }

    encrypted = encrypt_entry(entry, _session["encryption_key"])

    conn = get_db()
    conn.execute(
        """INSERT INTO entries (id, provider, website, api_url, api_key, username, password, category, notes, custom_fields, created_at, updated_at)
           VALUES (:id, :provider, :website, :api_url, :api_key, :username, :password, :category, :notes, :custom_fields, :created_at, :updated_at)""",
        encrypted,
    )
    conn.commit()
    conn.close()

    return jsonify(entry)


@app.route("/api/entries/<entry_id>", methods=["PUT"])
@require_unlocked
def api_update_entry(entry_id):
    """更新条目"""
    data = request.get_json(silent=True) or {}
    now = datetime.now().isoformat()

    conn = get_db()
    row = conn.execute("SELECT * FROM entries WHERE id=?", (entry_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "条目不存在"}), 404

    entry = dict(row)
    entry["custom_fields"] = json.loads(entry["custom_fields"])
    entry = decrypt_entry(entry, _session["encryption_key"])

    # 更新字段
    for field in ["provider", "website", "api_url", "api_key", "username", "password", "category", "notes"]:
        if field in data:
            entry[field] = data[field]

    if "custom_fields" in data:
        entry["custom_fields"] = data["custom_fields"]

    # 确保 custom_fields 是 JSON 字符串（用于 SQL 绑定）
    if isinstance(entry["custom_fields"], dict):
        entry["custom_fields"] = json.dumps(entry["custom_fields"], ensure_ascii=False)

    entry["updated_at"] = now

    encrypted = encrypt_entry(entry, _session["encryption_key"])

    conn.execute(
        """UPDATE entries SET provider=:provider, website=:website, api_url=:api_url,
           api_key=:api_key, username=:username, password=:password, category=:category,
           notes=:notes, custom_fields=:custom_fields, updated_at=:updated_at
           WHERE id=:id""",
        encrypted,
    )
    conn.commit()
    conn.close()

    # 返回时 custom_fields 转为 dict 供前端使用
    entry["custom_fields"] = json.loads(entry["custom_fields"])
    return jsonify(entry)


@app.route("/api/entries/<entry_id>", methods=["DELETE"])
@require_unlocked
def api_delete_entry(entry_id):
    """删除条目"""
    conn = get_db()
    conn.execute("DELETE FROM entries WHERE id=?", (entry_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# --- API: 导入导出 ---

@app.route("/api/import/preview", methods=["POST"])
@require_unlocked
def api_import_preview():
    """上传文件并预览列映射"""
    if "file" not in request.files:
        return jsonify({"error": "请上传文件"}), 400

    file = request.files["file"]
    try:
        raw_rows = parse_excel_or_csv(file)
    except Exception as e:
        return jsonify({"error": f"解析文件失败: {str(e)}"}), 400

    if not raw_rows:
        return jsonify({"error": "文件为空或没有数据"}), 400

    mapped_rows, mapping, unmapped = map_columns(raw_rows)

    return jsonify({
        "total": len(raw_rows),
        "mapping": mapping,
        "unmapped_columns": unmapped,
        "preview": mapped_rows[:5],  # 前 5 条预览
    })


@app.route("/api/import", methods=["POST"])
@require_unlocked
def api_import():
    """确认导入数据"""
    if "file" not in request.files:
        return jsonify({"error": "请上传文件"}), 400

    file = request.files["file"]
    try:
        raw_rows = parse_excel_or_csv(file)
        mapped_rows = map_columns(raw_rows)[0]
        entries = rows_to_entries(mapped_rows)
    except Exception as e:
        return jsonify({"error": f"导入失败: {str(e)}"}), 400

    # 加密并写入
    conn = get_db()
    for entry in entries:
        encrypted = encrypt_entry(entry, _session["encryption_key"])
        conn.execute(
            """INSERT INTO entries (id, provider, website, api_url, api_key, username, password, category, notes, custom_fields, created_at, updated_at)
               VALUES (:id, :provider, :website, :api_url, :api_key, :username, :password, :category, :notes, :custom_fields, :created_at, :updated_at)""",
            encrypted,
        )
    conn.commit()
    conn.close()

    return jsonify({"ok": True, "count": len(entries)})


@app.route("/api/export")
@require_unlocked
def api_export():
    """导出加密备份"""
    conn = get_db()
    rows = conn.execute("SELECT * FROM entries ORDER BY updated_at DESC").fetchall()
    conn.close()

    entries = []
    for row in rows:
        entry = dict(row)
        entry["custom_fields"] = json.loads(entry["custom_fields"])
        entry = decrypt_entry(entry, _session["encryption_key"])
        entries.append(entry)

    export_data = {
        "version": 1,
        "exported_at": datetime.now().isoformat(),
        "entries": entries,
    }

    export_json = json.dumps(export_data, ensure_ascii=False, indent=2)
    encrypted_export = encrypt_data(export_json, _session["encryption_key"])

    # 写入临时文件（避免并发覆盖）
    export_path = os.path.join(tempfile.gettempdir(), f"vault_backup_{os.getpid()}.enc")
    with open(export_path, "w") as f:
        f.write(encrypted_export)

    @after_this_request
    def cleanup(response):
        try:
            os.remove(export_path)
        except OSError:
            pass
        return response

    return send_file(
        export_path,
        as_attachment=True,
        download_name=f"vault_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.enc",
        mimetype="application/octet-stream",
    )


# --- 启动 ---

if __name__ == "__main__":
    init_db()
    import sys
    # Windows 控制台编码兼容
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"\n🔐 Vault Web 已启动")
    print(f"   访问地址: http://{HOST}:{PORT}")
    print(f"   数据库: {DB_PATH}")
    print(f"   按 Ctrl+C 停止\n")
    app.run(host=HOST, port=PORT, debug=False)
