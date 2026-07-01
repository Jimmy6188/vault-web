# Vault Web — 本地账户/密钥管理工具

轻量级 Web 密钥管理工具，替代 Excel 管理大模型官网地址、URL、API Key、登录名/密码等信息。

## 特性

- 🔐 AES-256-GCM 加密 + 主密码保护
- 🌐 Web 界面，浏览器访问
- 📝 自定义字段，灵活扩展
- 📥 Excel/CSV 批量导入（自动列映射）
- 📤 加密备份导出
- 🔍 搜索 + 分类筛选
- ☁️ 云同步支持（数据库放同步盘）

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动
python app.py

# 3. 浏览器访问
# http://127.0.0.1:5760
```

首次使用会要求设置主密码，之后输入密码解锁即可。

## 导入 Excel

1. 点击「导入」按钮
2. 上传你的 Excel 或 CSV 文件
3. 确认列映射（自动匹配）
4. 一键导入

不需要整理 Excel 格式，工具会自动识别列名。

## 云同步

将整个 `vault-web` 文件夹放入 OneDrive / 坚果云等同步目录即可跨设备使用。

> ⚠️ 不要同时在两台设备上运行（SQLite 不支持并发写）

## 项目结构

```
vault-web/
├── app.py              # Flask 后端
├── crypto_utils.py     # 加密模块
├── import_utils.py     # Excel/CSV 导入模块
├── requirements.txt
├── templates/
│   └── index.html
├── static/
│   ├── style.css
│   └── app.js
└── vault.db            # SQLite 数据库（运行时生成）
```

## 安全说明

- 敏感字段（API Key、密码）使用 AES-256-GCM 加密存储
- 主密码通过 PBKDF2-SHA256（10万次迭代）派生密钥
- 主密码本身不存储，仅内存中保留
- 服务仅绑定 127.0.0.1，不暴露到网络
