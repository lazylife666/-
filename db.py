# db.py —— 数据库核心操作模块（优化版）
import sqlite3
from pathlib import Path
import pandas as pd
from typing import List, Tuple, Dict, Optional, Any


# ------------------------------ 工具函数 ------------------------------
def _qident(name: str) -> str:
    """安全转义SQL标识符（表名/列名），支持中文"""
    if not name or not str(name).strip():
        raise ValueError("列名/表名不能为空")
    s = str(name).strip().replace("\n", " ").replace("\r", " ")
    return '"' + s.replace('"', '""') + '"'


def _sanitize_column(name: str) -> str:
    """清洗DataFrame列名，确保可作为SQL列名"""
    if not name:
        return "列"
    s = str(name).strip().replace("\n", " ").replace("\r", " ")
    return s if s else "列"


def _get_table_columns(con: sqlite3.Connection, table_name: str) -> List[str]:
    """获取指定表的列名列表（复用逻辑，减少重复查询）"""
    return [row[1] for row in con.execute(f"PRAGMA table_info({_qident(table_name)})")]


# ------------------------------ 预置表结构 ------------------------------
SCHEMAS = {
    "高水材料": """
        CREATE TABLE IF NOT EXISTS highwater(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rec_date TEXT, source TEXT, name TEXT NOT NULL,
            gw_powder REAL, water REAL, note TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_highwater_name ON highwater(name);
    """,
    "注浆材料": """
        CREATE TABLE IF NOT EXISTS grout(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rec_date TEXT, source TEXT, name TEXT NOT NULL,
            cement REAL, water REAL, w_c REAL, note TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_grout_name ON grout(name);
    """,
    "煤矸石混凝土": """
        CREATE TABLE IF NOT EXISTS cgc_mixes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rec_date TEXT, source TEXT, name TEXT NOT NULL,
            cement REAL, water REAL, sand REAL, agg REAL,
            fiber REAL, w_b REAL, fc28 REAL, note TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_cgc_mixes_name ON cgc_mixes(name);
    """
}

TABLE_NAME = {
    "高水材料": "highwater",
    "注浆材料": "grout",
    "煤矸石混凝土": "cgc_mixes"
}


def create_schema(db_path: Path, db_type: str) -> None:
    """创建预置类型的表结构（含索引）"""
    script = SCHEMAS.get(db_type)
    if not script:
        raise ValueError(f"未知的数据库类型：{db_type}")
    with sqlite3.connect(str(db_path)) as con:
        con.executescript(script)
        con.commit()


def table_of(db_type: str) -> str:
    """返回预置类型对应的表名，自定义类型默认使用'records'"""
    return TABLE_NAME.get(db_type, "records")


# ------------------------------ 目录表操作 ------------------------------
def ensure_catalog(db_path: Path, con: Optional[sqlite3.Connection] = None) -> None:
    """确保catalog表存在（含索引），支持外部传入连接"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS catalog(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            文件名 TEXT,           -- 文件名
            作者 TEXT,             -- 作者
            录入日期 TEXT,         -- 录入日期
            录入人 TEXT,           -- 录入人
            备注 TEXT,             -- 备注
            文件路径 TEXT,         -- 文件路径
            状态 TEXT              -- 状态
        );
        -- 为常用查询列创建索引
        CREATE INDEX IF NOT EXISTS idx_catalog_id ON catalog(id);
        CREATE INDEX IF NOT EXISTS idx_catalog_date ON catalog(录入日期);
        """)
        con.commit()
    finally:
        if internal_con:
            con.close()


def catalog_columns(db_path: Path, con: Optional[sqlite3.Connection] = None) -> List[str]:
    """获取catalog表的列名列表"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        return _get_table_columns(con, "catalog")
    finally:
        if internal_con:
            con.close()


def fetch_catalog(db_path: Path, con: Optional[sqlite3.Connection] = None) -> Tuple[List[str], List[Tuple]]:
    """查询catalog表所有数据（按id倒序）"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        cols = _get_table_columns(con, "catalog")
        rows = con.execute("SELECT * FROM catalog ORDER BY id DESC").fetchall()
        return cols, rows
    finally:
        if internal_con:
            con.close()


def fetch_catalog_sorted(
    db_path: Path, 
    col: str, 
    asc: bool = True, 
    con: Optional[sqlite3.Connection] = None
) -> Tuple[List[str], List[Tuple]]:
    """按指定列排序查询catalog表（仅允许合法列名）"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        cols = _get_table_columns(con, "catalog")
        if col not in cols:
            # 列名不存在时默认按id排序
            rows = con.execute("SELECT * FROM catalog ORDER BY id DESC").fetchall()
            return cols, rows
        order = "ASC" if asc else "DESC"
        rows = con.execute(
            f'SELECT * FROM catalog ORDER BY {_qident(col)} COLLATE NOCASE {order}'
        ).fetchall()
        return cols, rows
    finally:
        if internal_con:
            con.close()


def insert_or_update_catalog(
    db_path: Path, 
    data: Dict[str, Any], 
    row_id: Optional[int] = None, 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """新增或更新catalog表数据"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        cols = _get_table_columns(con, "catalog")
        cols_wo_id = [c for c in cols if c != "id"]
        
        # 填充默认状态
        if "状态" in cols_wo_id and not data.get("状态"):
            data["状态"] = "未导入"
        
        if row_id:
            # 更新操作
            set_expr = ", ".join([f"{_qident(c)}=?" for c in cols_wo_id])
            vals = [data.get(c) for c in cols_wo_id] + [row_id]
            con.execute(f"UPDATE catalog SET {set_expr} WHERE id=?", vals)
        else:
            # 新增操作
            placeholders = ", ".join(["?"] * len(cols_wo_id))
            cols_sql = ", ".join([_qident(c) for c in cols_wo_id])
            vals = [data.get(c) for c in cols_wo_id]
            con.execute(f"INSERT INTO catalog ({cols_sql}) VALUES ({placeholders})", vals)
        con.commit()
    finally:
        if internal_con:
            con.close()


def delete_catalog(
    db_path: Path, 
    row_id: int, 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """删除catalog表指定行（级联删除对应data_<id>表）"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        # 级联删除数据子表
        con.execute(f"DROP TABLE IF EXISTS data_{row_id}")
        # 删除目录行
        con.execute("DELETE FROM catalog WHERE id=?", (row_id,))
        con.commit()
    finally:
        if internal_con:
            con.close()


def add_catalog_column(
    db_path: Path, 
    col_name: str, 
    col_type: str = "TEXT", 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """为catalog表添加列"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        con.execute(f"ALTER TABLE catalog ADD COLUMN {_qident(col_name)} {col_type}")
        con.commit()
    finally:
        if internal_con:
            con.close()


def rename_catalog_column(
    db_path: Path, 
    old: str, 
    new: str, 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """重命名catalog表的列"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        cols = _get_table_columns(con, "catalog")
        if old not in cols:
            raise ValueError(f"找不到列：{old}")
        if new in cols:
            raise ValueError(f"列名“{new}”已存在，请更换名称")
        con.execute(f"ALTER TABLE catalog RENAME COLUMN {_qident(old)} TO {_qident(new)}")
        con.commit()
    finally:
        if internal_con:
            con.close()


def drop_catalog_column(
    db_path: Path, 
    col_name: str, 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """删除catalog表的列（安全重建表结构）"""
    if col_name == "id":
        raise ValueError("“id/序号”列不允许删除")
    
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        # 获取当前表结构
        info = list(con.execute("PRAGMA table_info(catalog)"))
        cols = [row[1] for row in info]
        if col_name not in cols:
            raise ValueError(f"列“{col_name}”不存在")
        
        # 筛选需要保留的列
        keep_cols = [row for row in info if row[1] != col_name]
        keep_names = [row[1] for row in keep_cols]
        
        # 构建新表SQL
        schema_parts = []
        for cid, name, ctype, notnull, dflt, pk in keep_cols:
            if name == "id":
                schema_parts.append("id INTEGER PRIMARY KEY AUTOINCREMENT")
            else:
                col_type = ctype or "TEXT"
                schema_parts.append(f"{_qident(name)} {col_type}")
        schema = ", ".join(schema_parts)
        
        # 事务内安全重建表
        con.execute("BEGIN")
        con.execute(f"CREATE TABLE catalog_new ({schema})")
        col_list = ", ".join(_qident(name) for name in keep_names)
        con.execute(f"INSERT INTO catalog_new ({col_list}) SELECT {col_list} FROM catalog")
        con.execute("DROP TABLE catalog")
        con.execute("ALTER TABLE catalog_new RENAME TO catalog")
        # 重建索引
        con.execute("CREATE INDEX IF NOT EXISTS idx_catalog_id ON catalog(id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_catalog_date ON catalog(录入日期)")
        con.commit()
    finally:
        if internal_con:
            con.close()


# ------------------------------ 数据导入操作 ------------------------------
def import_dataframe_as_table(
    db_path: Path, 
    catalog_id: int, 
    df: pd.DataFrame, 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """将DataFrame导入到data_<catalog_id>表（含索引优化）"""
    table_name = f"data_{int(catalog_id)}"
    df = df.copy()
    df.columns = [_sanitize_column(c) for c in df.columns]  # 清洗列名
    
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        # 删除旧表（如需增量更新可修改此处逻辑）
        con.execute(f"DROP TABLE IF EXISTS {_qident(table_name)}")
        
        # 创建新表（所有列先按TEXT类型兼容，后续可扩展类型推断）
        cols_sql = ", ".join([f"{_qident(c)} TEXT" for c in df.columns])
        con.execute(f"CREATE TABLE {_qident(table_name)} (id INTEGER PRIMARY KEY AUTOINCREMENT, {cols_sql})")
        
        # 批量插入数据
        if not df.empty:
            placeholders = ", ".join(["?"] * len(df.columns))
            col_list = ", ".join(_qident(c) for c in df.columns)
            # 转换空值为字符串，避免SQLite存储NULL
            rows = df.fillna("").astype(str).itertuples(index=False, name=None)
            con.executemany(
                f"INSERT INTO {_qident(table_name)} ({col_list}) VALUES ({placeholders})",
                rows
            )
        
        # 为第一列创建索引（通常是关键标识列）
        if len(df.columns) > 0:
            first_col = _sanitize_column(df.columns[0])
            con.execute(f"CREATE INDEX IF NOT EXISTS idx_{table_name}_0 ON {_qident(table_name)}({_qident(first_col)})")
        
        con.commit()
    finally:
        if internal_con:
            con.close()


def update_catalog_after_import(
    db_path: Path, 
    catalog_id: int, 
    file_path: str, 
    con: Optional[sqlite3.Connection] = None
) -> None:
    """导入后更新catalog表的文件路径和状态"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        cols = _get_table_columns(con, "catalog")
        updates = []
        params = []
        
        # 更新文件路径（兼容中英文列名）
        for fp_col in ("文件路径", "file_path"):
            if fp_col in cols:
                updates.append(f"{_qident(fp_col)}=?")
                params.append(file_path)
                break
        
        # 更新状态（兼容中英文列名）
        for st_col in ("状态", "status"):
            if st_col in cols:
                updates.append(f"{_qident(st_col)}=?")
                params.append("已导入")
                break
        
        if updates:
            params.append(int(catalog_id))
            con.execute(f"UPDATE catalog SET {', '.join(updates)} WHERE id=?", params)
            con.commit()
    finally:
        if internal_con:
            con.close()


def get_catalog_brief(
    db_path: Path, 
    catalog_id: int, 
    con: Optional[sqlite3.Connection] = None
) -> Dict[str, Any]:
    """获取指定目录行的简要信息"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        cols = _get_table_columns(con, "catalog")
        row = con.execute("SELECT * FROM catalog WHERE id=?", (int(catalog_id),)).fetchone()
        return {cols[i]: row[i] for i in range(len(cols))} if row else {}
    finally:
        if internal_con:
            con.close()


# ------------------------------ 总表汇总操作 ------------------------------
def list_data_tables(db_path: Path, con: Optional[sqlite3.Connection] = None) -> List[str]:
    """获取所有data_<id>表名列表"""
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        rows = con.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name LIKE 'data_%' 
            ORDER BY name
        """).fetchall()
        return [row[0] for row in rows]
    finally:
        if internal_con:
            con.close()


def _get_catalog_meta(db_path: Path, catalog_id: int, con: sqlite3.Connection) -> Dict[str, str]:
    """获取目录元信息（统一字段名）"""
    cols = _get_table_columns(con, "catalog")
    row = con.execute("SELECT * FROM catalog WHERE id=?", (int(catalog_id),)).fetchone()
    if not row:
        return {"目录ID": str(catalog_id), "状态": "目录行不存在"}
    
    raw_meta = {cols[i]: row[i] for i in range(len(cols))}
    # 统一元信息字段名（兼容中英文）
    return {
        "目录ID": str(catalog_id),
        "文件名": raw_meta.get("文件名") or raw_meta.get("file_name") or "",
        "作者": raw_meta.get("作者") or raw_meta.get("file_author") or "",
        "录入日期": raw_meta.get("录入日期") or raw_meta.get("rec_date") or "",
        "录入人": raw_meta.get("录入人") or raw_meta.get("recorder") or "",
        "备注": raw_meta.get("备注") or raw_meta.get("note") or "",
        "文件路径": raw_meta.get("文件路径") or raw_meta.get("file_path") or "",
        "状态": raw_meta.get("状态") or raw_meta.get("status") or ""
    }


def build_total_dataframe(db_path: Path, con: Optional[sqlite3.Connection] = None) -> pd.DataFrame:
    """
    汇总所有data_<id>表数据（优化内存占用）
    1. 分表读取，增量合并
    2. 仅保留必要列，避免冗余数据
    """
    internal_con = False
    if not con:
        con = sqlite3.connect(str(db_path))
        internal_con = True
    try:
        data_tables = list_data_tables(db_path, con)
        total_df = None
        
        for table in data_tables:
            # 解析目录ID
            try:
                catalog_id = int(table.split("_", 1)[1])
            except (IndexError, ValueError):
                continue  # 跳过命名不规范的表
            
            # 读取子表数据（仅前1000行用于预览，全量导出时可去掉限制）
            try:
                sub_df = pd.read_sql_query(
                    f"SELECT * FROM {_qident(table)} LIMIT 1000", 
                    con,
                    parse_dates=False  # 避免自动解析日期导致类型问题
                )
            except Exception as e:
                continue  # 跳过读取失败的表
            
            # 移除子表自增ID，避免冲突
            if "id" in sub_df.columns:
                sub_df = sub_df.drop(columns=["id"])
            
            # 添加目录元信息
            meta = _get_catalog_meta(db_path, catalog_id, con)
            meta_df = pd.DataFrame([meta] * len(sub_df), index=sub_df.index)
            sub_df = pd.concat([meta_df, sub_df], axis=1)
            
            # 增量合并（降低内存峰值）
            if total_df is None:
                total_df = sub_df
            else:
                total_df = pd.concat([total_df, sub_df], ignore_index=True, sort=False)
        
        # 处理空数据场景
        if total_df is None:
            return pd.DataFrame(columns=[
                "目录ID", "文件名", "作者", "录入日期", 
                "录入人", "备注", "文件路径", "状态"
            ])
        
        # 统一空值为字符串（避免界面显示NaN）
        return total_df.fillna("")
    
    finally:
        if internal_con:
            con.close()


def export_total_to_excel(db_path: Path, out_path: str, con: Optional[sqlite3.Connection] = None) -> None:
    """导出总表到Excel（全量数据）"""
    # 全量导出时读取所有行（去掉LIMIT限制）
    original_build = build_total_dataframe
    try:
        # 临时替换build函数为全量读取版本
        def full_build(*args, **kwargs):
            kwargs["con"] = con or sqlite3.connect(str(db_path))
            data_tables = list_data_tables(db_path, kwargs["con"])
            total_df = None
            for table in data_tables:
                try:
                    catalog_id = int(table.split("_", 1)[1])
                except (IndexError, ValueError):
                    continue
                try:
                    sub_df = pd.read_sql_query(f"SELECT * FROM {_qident(table)}", kwargs["con"])
                except Exception:
                    continue
                if "id" in sub_df.columns:
                    sub_df = sub_df.drop(columns=["id"])
                meta = _get_catalog_meta(db_path, catalog_id, kwargs["con"])
                meta_df = pd.DataFrame([meta] * len(sub_df), index=sub_df.index)
                sub_df = pd.concat([meta_df, sub_df], axis=1)
                total_df = sub_df if total_df is None else pd.concat([total_df, sub_df], ignore_index=True, sort=False)
            return (total_df.fillna("") if total_df is not None 
                    else pd.DataFrame(columns=["目录ID", "文件名", "作者", "录入日期", "录入人", "备注", "文件路径", "状态"]))
        
        build_total_dataframe = full_build
        df = build_total_dataframe(db_path, con=con)
        with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="总表")
    finally:
        build_total_dataframe = original_build  # 恢复原始函数