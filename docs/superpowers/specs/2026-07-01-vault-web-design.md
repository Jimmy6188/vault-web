# Vault Web — 本地账户/密钥管理工具设计文档

> 日期：2026-07-01
> 状态：已确认

## 1. 项目概述

一个轻量级 Web 密钥管理工具，用于替代 Excel 管理大模型官网地址、URL、API Key、登录名/密码等信息。支持 AES-256 加密、云同步、自定义字段、Excel 批量导入。

## 2. 核心定位

- **轻量**：单命令启动，浏览器访问
- **安全**：AES-256-GCM 加密，主密码保护
- **灵活**：自定义字段，适应各种信息类型
- **跨设备**：数据库文件放云同步盘（OneDrive/坚果云等）
- **零依赖**：Python 标准库 + 2-3 个轻量包

## 3. 技术栈

| 层 | 技术 | 理由 |
|----|------|------|
| 后端 | Python + Flask | 你环境已有，轻量够用 |
| 数据库 | SQLite | 单文件，天然适合云同步 |
| 加密 | cryptography (Fernet / AES-GCM) | Python 主流加密库 |
| 前端 | 原生 HTML + CSS + JS | 无需构建步骤，保持轻量 |
| 导入 | openpyxl | 读取 Excel 文件 |

## 4. 功能规格

### 4.1 核心功能

| 功能 | 说明 |
|------|------|
| 🔐 主密码解锁 | 首次使用设置主密码，后续输入解锁 |
| ➕ 增删改查 | 添加、编辑、删除、查看条目 |
| 🔍 搜索/筛选 | 按标题、提供商、分类搜索 |
| 📋 一键复制 | 点击复制 API Key / 密码到剪贴板 |
| 🏷️ 分类标签 | AI / Cloud / Dev / Other |
| 📝 自定义字段 | 每个条目可添加任意键值对 |
| 📤 导入/导出 | Excel/CSV 导入 + 加密备份导出 |
| ☁️ 云同步 | 数据库文件放同步盘 |

### 4.2 Excel 导入功能

1. **上传 Excel/CSV** → 工具自动读取列名
2. **列名映射** → 弹窗确认 Excel 列对应到哪个字段
3. **自定义字段** → 未匹配的列自动变成自定义字段
4. **一键导入** → 确认后批量写入

用户 Excel 列映射示例：

| Excel 列名 | 系统字段 |
|------------|----------|
| 提供商名 | provider |
| 提供商官网 | website |
| 登录账户名 | username |
| 密码 | password |
| Url | api_url |
| API Key | api_key |
| 到期日 | → 自定义字段 |
| 额度 | → 自定义字段 |
| 其他说明 | → 自定义字段 |

## 5. 数据模型

### 5.1 条目 (Entry)

```json
{
  "id": "uuid",
  "provider": "Anthropic",
  "website": "https://console.anthropic.com",
  "api_url": "https://api.anthropic.com",
  "api_key": "sk-ant-...",
  "username": "user@example.com",
  "password": "encrypted...",
  "category": "AI",
  "notes": "工作用账号",
  "custom_fields": {
    "到期日": "2026-12-31",
    "额度": "$100",
    "如何更新": "通过官网充值"
  },
  "created_at": "2026-07-01T10:00:00",
  "updated_at": "2026-07-01T10:00:00"
}
```

### 5.2 数据库表

```sql
CREATE TABLE entries (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    website TEXT,
    api_url TEXT,
    api_key TEXT,
    username TEXT,
    password TEXT,
    category TEXT DEFAULT 'Other',
    notes TEXT,
    custom_fields TEXT DEFAULT '{}',  -- JSON 字符串
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
-- meta 表存储: password_hash, salt 等
```

## 6. 安全设计

| 方面 | 方案 |
|------|------|
| 加密算法 | AES-256-GCM |
| 密钥派生 | PBKDF2-HMAC-SHA256, 100k iterations |
| 主密码 | 不存储明文，仅存储 hash 用于验证 |
| 数据库 | 敏感字段（api_key, password）加密存储 |
| 网络 | 仅绑定 127.0.0.1，不暴露到局域网 |
| 自动锁定 | 可选，空闲 N 分钟后重新要求输入主密码 |

## 7. API 设计

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/unlock` | 输入主密码解锁 |
| GET | `/api/entries` | 获取所有条目（支持搜索参数） |
| POST | `/api/entries` | 创建新条目 |
| PUT | `/api/entries/<id>` | 更新条目 |
| DELETE | `/api/entries/<id>` | 删除条目 |
| POST | `/api/import` | 上传 Excel/CSV 并导入 |
| GET | `/api/export` | 导出加密备份 |
| GET | `/api/status` | 检查是否已解锁 |

## 8. 项目结构

```
vault-web/
├── app.py              # Flask 后端（~300 行）
├── crypto_utils.py     # 加密工具模块
├── import_utils.py     # Excel/CSV 导入模块
├── requirements.txt    # flask, cryptography, openpyxl
├── templates/
│   └── index.html      # 单页应用
├── static/
│   ├── style.css
│   └── app.js
├── vault.db            # SQLite 数据库（运行时生成）
└── README.md
```

## 9. 云同步方案

1. 将 `vault-web` 整个文件夹放入 OneDrive/坚果云同步目录
2. `vault.db` 文件会自动同步到云端
3. 在其他设备上用 Python 运行 `python app.py` 即可访问
4. 注意：不要同时在两台设备上运行（SQLite 不支持并发写）

## 10. 实施计划

1. 创建项目目录 ✅
2. 写设计文档 ✅
3. 实现后端 `app.py`（含加密、CRUD、API）
4. 实现前端 `index.html`（含搜索、列表、编辑表单）
5. 实现 Excel/CSV 导入功能
6. 测试运行
