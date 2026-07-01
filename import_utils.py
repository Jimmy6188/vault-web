"""Excel/CSV 导入工具模块"""

import csv
import io
import json
import uuid
from datetime import datetime


# 列名映射：Excel 列名 → 系统字段名
COLUMN_MAPPING = {
    # 提供商
    "提供商名": "provider",
    "提供商": "provider",
    "provider": "provider",
    "name": "provider",
    "名称": "provider",
    # 官网
    "提供商官网": "website",
    "官网": "website",
    "website": "website",
    "url": "website",
    "网址": "website",
    # API URL
    "api_url": "api_url",
    "api url": "api_url",
    "接口地址": "api_url",
    # API Key
    "api_key": "api_key",
    "api key": "api_key",
    "apikey": "api_key",
    "密钥": "api_key",
    # 用户名
    "登录账户名": "username",
    "用户名": "username",
    "username": "username",
    "账号": "username",
    "登录名": "username",
    # 密码
    "密码": "password",
    "password": "password",
    # 分类
    "分类": "category",
    "category": "category",
    # 备注
    "备注": "notes",
    "notes": "notes",
    "说明": "notes",
    "其他说明": "notes",
}


def parse_excel_or_csv(file_storage) -> list[dict]:
    """
    解析上传的 Excel 或 CSV 文件，返回原始行数据列表
    每行是一个 {列名: 值} 的字典
    """
    filename = file_storage.filename.lower()

    if filename.endswith(".csv"):
        return _parse_csv(file_storage)
    elif filename.endswith((".xlsx", ".xls")):
        return _parse_excel(file_storage)
    else:
        raise ValueError(f"不支持的文件格式: {filename}，请上传 .csv 或 .xlsx")


def _parse_csv(file_storage) -> list[dict]:
    """解析 CSV 文件"""
    stream = io.StringIO(file_storage.stream.read().decode("utf-8-sig"))
    reader = csv.DictReader(stream)
    rows = []
    for row in reader:
        # 过滤空行
        if any(v.strip() for v in row.values() if v):
            rows.append({k.strip(): (v or "").strip() for k, v in row.items() if k})
    return rows


def _parse_excel(file_storage) -> list[dict]:
    """解析 Excel 文件"""
    from openpyxl import load_workbook

    wb = load_workbook(file_storage.stream, read_only=True, data_only=True)
    ws = wb.active

    rows = []
    headers = None

    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            headers = [str(cell).strip() if cell else f"列{j+1}" for j, cell in enumerate(row)]
            continue

        values = [str(cell).strip() if cell is not None else "" for cell in row]
        if any(v for v in values):
            row_dict = dict(zip(headers, values))
            rows.append(row_dict)

    return rows


def map_columns(raw_rows: list[dict]) -> tuple[list[dict], dict[str, str], list[str]]:
    """
    将原始列名映射到系统字段

    返回:
        - mapped_rows: 映射后的行数据
        - mapping: {原始列名: 系统字段名} 映射关系
        - unmapped_columns: 未匹配的列名列表（将作为自定义字段）
    """
    if not raw_rows:
        return [], {}, []

    # 分析所有原始列名
    all_columns = set()
    for row in raw_rows:
        all_columns.update(row.keys())

    mapping = {}
    unmapped = []

    for col in all_columns:
        col_lower = col.lower().strip()
        if col_lower in COLUMN_MAPPING:
            mapping[col] = COLUMN_MAPPING[col_lower]
        else:
            unmapped.append(col)

    # 映射行数据
    mapped_rows = []
    for raw_row in raw_rows:
        mapped = {}
        custom_fields = {}

        for col, val in raw_row.items():
            if not val:
                continue
            if col in mapping:
                field_name = mapping[col]
                # 如果目标字段已有值，用分号拼接
                if mapped.get(field_name):
                    mapped[field_name] += f"; {val}"
                else:
                    mapped[field_name] = val
            elif col in unmapped:
                custom_fields[col] = val

        if custom_fields:
            mapped["custom_fields"] = custom_fields

        if mapped:
            mapped_rows.append(mapped)

    return mapped_rows, mapping, unmapped


def rows_to_entries(mapped_rows: list[dict]) -> list[dict]:
    """将映射后的行数据转换为条目格式"""
    entries = []
    now = datetime.now().isoformat()

    for row in mapped_rows:
        custom = row.pop("custom_fields", {})

        entry = {
            "id": str(uuid.uuid4()),
            "provider": row.get("provider", "未命名"),
            "website": row.get("website", ""),
            "api_url": row.get("api_url", ""),
            "api_key": row.get("api_key", ""),
            "username": row.get("username", ""),
            "password": row.get("password", ""),
            "category": row.get("category", "Other"),
            "notes": row.get("notes", ""),
            "custom_fields": json.dumps(custom, ensure_ascii=False) if custom else "{}",
            "created_at": now,
            "updated_at": now,
        }
        entries.append(entry)

    return entries
