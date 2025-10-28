# pages/import_page.py —— 导入页（数据导入功能）优化版
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any
import pandas as pd
import threading
import time
from datetime import datetime

# 导入数据库核心操作
from db import (
    import_dataframe_as_table,
    update_catalog_after_import,
    get_catalog_brief
)


class ImportPage(ttk.Frame):
    """导入页：负责将CSV/Excel数据导入到对应的数据表"""
    
    def __init__(
        self,
        master: tk.Widget,
        db_path: Path,
        catalog_id: int,
        on_back: Callable[[], None],
        app: Any  # 主应用实例，用于安全更新UI
    ):
        super().__init__(master)
        self.db_path = db_path
        self.catalog_id = catalog_id  # 当前目录ID
        self.on_back = on_back
        self.app = app  # 用于调用app.safe_call()
        
        # 状态管理
        self.is_importing = False  # 导入状态标记
        self.last_dir: Optional[Path] = None  # 上次文件选择路径
        self.current_file: Optional[Path] = None  # 当前选中的文件
        
        # 初始化UI
        self._init_ui()
        # 加载目录信息
        self._load_catalog_info()
    
    def _init_ui(self) -> None:
        """初始化界面布局"""
        # 顶部操作区
        top_frame = ttk.Frame(self)
        top_frame.pack(fill=tk.X, pady=(0, 10))
        
        # 返回按钮
        ttk.Button(
            top_frame,
            text="返回目录",
            command=self.on_back
        ).pack(side=tk.LEFT, padx=(0, 10))
        
        # 目录信息区
        self.catalog_info = ttk.LabelFrame(self, text="目录信息")
        self.catalog_info.pack(fill=tk.X, pady=(0, 10), ipady=5)
        
        self.info_labels: Dict[str, ttk.Label] = {}
        info_keys = ["目录ID", "文件名", "作者", "录入日期", "状态"]
        for i, key in enumerate(info_keys):
            ttk.Label(self.catalog_info, text=f"{key}:").grid(
                row=i, column=0, sticky=tk.W, pady=2, padx=(10, 5)
            )
            label = ttk.Label(self.catalog_info, text="--")
            label.grid(row=i, column=1, sticky=tk.W, pady=2, padx=5)
            self.info_labels[key] = label
        
        # 文件选择区
        file_frame = ttk.LabelFrame(self, text="选择文件")
        file_frame.pack(fill=tk.X, pady=(0, 10), ipady=5)
        
        ttk.Button(
            file_frame,
            text="选择CSV/Excel文件",
            command=self._select_file
        ).pack(side=tk.LEFT, padx=10, pady=5)
        
        self.file_path_var = tk.StringVar(value="未选择文件")
        ttk.Label(
            file_frame,
            textvariable=self.file_path_var,
            wraplength=800  # 自动换行
        ).pack(side=tk.LEFT, padx=10, pady=5, fill=tk.X, expand=True)
        
        # 预览区
        preview_frame = ttk.LabelFrame(self, text="数据预览（最多显示前200行）")
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # 预览表格滚动条
        vsb = ttk.Scrollbar(preview_frame)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        
        hsb = ttk.Scrollbar(preview_frame, orient=tk.HORIZONTAL)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 预览表格
        self.preview_tree = ttk.Treeview(
            preview_frame,
            yscrollcommand=vsb.set,
            xscrollcommand=hsb.set,
            selectmode="none"  # 不可选择
        )
        self.preview_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        vsb.config(command=self.preview_tree.yview)
        hsb.config(command=self.preview_tree.xview)
        
        # 表格样式
        style = ttk.Style()
        style.configure("Preview.Treeview", rowheight=25)
        self.preview_tree.configure(style="Preview.Treeview")
        
        # 操作区
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, pady=10)
        
        # 导入按钮
        self.import_btn = ttk.Button(
            btn_frame,
            text="导入数据",
            command=self._start_import,
            state="disabled"  # 未选文件时禁用
        )
        self.import_btn.pack(side=tk.LEFT, padx=10)
        
        # 进度条（默认隐藏）
        self.progress_frame = ttk.Frame(btn_frame)
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            self.progress_frame,
            variable=self.progress_var,
            length=300,
            mode="determinate"
        )
        self.progress_label = ttk.Label(self.progress_frame, text="准备中...")
        
        # 状态提示区
        self.status_var = tk.StringVar(value="请选择CSV或Excel文件进行预览和导入")
        status_label = ttk.Label(
            self,
            textvariable=self.status_var,
            foreground="#666666",
            anchor=tk.W
        )
        status_label.pack(side=tk.BOTTOM, fill=tk.X, pady=5)
    
    def _load_catalog_info(self) -> None:
        """加载目录信息（子线程执行）"""
        def task():
            try:
                brief = get_catalog_brief(self.db_path, self.catalog_id)
                # 更新UI显示
                self.app.safe_call(self._update_catalog_info, brief)
            except Exception as e:
                self.app.safe_call(
                    messagebox.showerror,
                    "加载失败",
                    f"目录信息加载出错：\n{str(e)}"
                )
        
        threading.Thread(target=task, daemon=True).start()
    
    def _update_catalog_info(self, brief: Dict[str, Any]) -> None:
        """更新目录信息显示（UI线程执行）"""
        for key, label in self.info_labels.items():
            if key == "目录ID":
                label.config(text=str(self.catalog_id))
            else:
                label.config(text=str(brief.get(key, "--")))
    
    def _select_file(self) -> None:
        """选择CSV/Excel文件"""
        if self.is_importing:
            return  # 导入中不允许选择新文件
        
        # 上次路径记忆
        initial_dir = str(self.last_dir) if self.last_dir else None
        
        # 文件选择对话框
        file_path = filedialog.askopenfilename(
            title="选择数据文件",
            filetypes=[
                ("Excel文件", "*.xlsx *.xls"),
                ("CSV文件", "*.csv"),
                ("所有文件", "*.*")
            ],
            initialdir=initial_dir
        )
        
        if not file_path:
            return  # 用户取消
        
        self.current_file = Path(file_path)
        self.last_dir = self.current_file.parent  # 更新上次路径
        self.file_path_var.set(str(self.current_file))
        
        # 预览文件数据
        self._preview_file()
    
    def _preview_file(self) -> None:
        """预览文件数据（子线程执行，限制行数提升效率）"""
        if not self.current_file:
            return
        
        self.status_var.set(f"正在预览文件：{self.current_file.name}...")
        self.import_btn.config(state="disabled")  # 预览时禁用导入按钮
        
        def task():
            try:
                # 读取文件（限制前200行，提升大文件预览速度）
                df = self._read_file_chunk(self.current_file, max_rows=200)
                
                # 清空预览表格（UI线程）
                self.app.safe_call(lambda: self.preview_tree.delete(*self.preview_tree.get_children()))
                
                if df.empty:
                    self.app.safe_call(lambda: self.status_var.set("文件为空，无法导入"))
                    return
                
                # 更新预览表格列（UI线程）
                self.app.safe_call(self._update_preview_columns, df.columns.tolist())
                
                # 插入预览数据（UI线程）
                self.app.safe_call(self._insert_preview_data, df)
                
                # 启用导入按钮（UI线程）
                self.app.safe_call(lambda: self.import_btn.config(state="normal"))
                self.app.safe_call(
                    lambda: self.status_var.set(
                        f"文件预览完成（共 {len(df)} 行，仅显示前200行），可点击“导入数据”"
                    )
                )
            
            except Exception as e:
                error_msg = f"文件预览失败：{str(e)}"
                self.app.safe_call(lambda: self.status_var.set(error_msg))
                self.app.safe_call(
                    messagebox.showerror,
                    "预览错误",
                    error_msg
                )
        
        threading.Thread(target=task, daemon=True).start()
    
    def _read_file_chunk(self, file_path: Path, max_rows: int = 200) -> pd.DataFrame:
        """读取文件的前N行（分块读取，优化大文件处理）"""
        ext = file_path.suffix.lower()
        
        if ext in [".xlsx", ".xls"]:
            # Excel文件：直接读取前max_rows行
            return pd.read_excel(
                str(file_path),
                nrows=max_rows,
                engine="openpyxl" if ext == ".xlsx" else "xlrd"
            )
        
        elif ext == ".csv":
            # CSV文件：分块读取，避免内存溢出
            chunks = pd.read_csv(
                str(file_path),
                chunksize=max_rows,
                encoding_errors="ignore"  # 忽略编码错误
            )
            return next(chunks)  # 只取第一块（前max_rows行）
        
        else:
            raise ValueError(f"不支持的文件格式：{ext}，请选择Excel或CSV文件")
    
    def _update_preview_columns(self, columns: List[str]) -> None:
        """更新预览表格列（UI线程执行）"""
        # 清除现有列
        for col in self.preview_tree["columns"]:
            self.preview_tree.delete_column(col)
        
        # 设置新列
        self.preview_tree["columns"] = columns
        for col in columns:
            self.preview_tree.heading(col, text=col)
            self.preview_tree.column(col, width=120, stretch=tk.YES)
    
    def _insert_preview_data(self, df: pd.DataFrame) -> None:
        """插入预览数据到表格（UI线程执行）"""
        # 替换空值为字符串
        df = df.fillna("")
        # 插入行（最多显示200行）
        for i, row in df.iterrows():
            self.preview_tree.insert(
                "", tk.END,
                text=str(i + 1),  # 行号（从1开始）
                values=row.tolist()
            )
            if i >= 199:  # 严格限制200行
                break
    
    def _start_import(self) -> None:
        """开始导入数据（子线程执行，显示进度）"""
        if not self.current_file or self.is_importing:
            return
        
        # 确认导入
        if not messagebox.askyesno(
            "确认导入",
            f"确定要将 {self.current_file.name} 导入到目录ID: {self.catalog_id} 吗？\n"
            f"现有数据将被覆盖！"
        ):
            return
        
        # 初始化导入状态
        self.is_importing = True
        self.import_btn.config(state="disabled")
        self.progress_frame.pack(side=tk.LEFT, padx=20, fill=tk.X, expand=True)
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.progress_label.pack(side=tk.LEFT, padx=5)
        self.status_var.set("开始导入数据...")
        
        def task():
            try:
                # 1. 读取完整文件（分块处理大文件）
                total_rows = self._get_file_total_rows(self.current_file)
                if total_rows == 0:
                    raise ValueError("文件为空，没有可导入的数据")
                
                # 2. 分块导入（每1000行更新一次进度）
                chunk_size = 1000
                imported = 0
                
                for chunk in self._read_file_chunks(self.current_file, chunk_size):
                    # 导入当前块
                    import_dataframe_as_table(
                        self.db_path,
                        self.catalog_id,
                        chunk,
                        # 注意：这里使用新连接，因为导入可能耗时较长，避免长连接超时
                    )
                    imported += len(chunk)
                    
                    # 更新进度（UI线程）
                    progress = min(95, (imported / total_rows) * 100)  # 预留5%给后续操作
                    self.app.safe_call(self.progress_var.set, progress)
                    self.app.safe_call(
                        self.progress_label.config,
                        text=f"已导入 {imported}/{total_rows} 行"
                    )
                
                # 3. 更新目录状态（标记为已导入）
                self.app.safe_call(self.progress_label.config, text="更新目录状态...")
                update_catalog_after_import(
                    self.db_path,
                    self.catalog_id,
                    str(self.current_file)
                )
                
                # 4. 导入完成（UI线程）
                self.app.safe_call(self.progress_var.set, 100)
                self.app.safe_call(self.progress_label.config, text="导入完成")
                self.app.safe_call(
                    lambda: self.status_var.set(f"数据导入成功，共 {total_rows} 行")
                )
                self.app.safe_call(
                    messagebox.showinfo,
                    "导入成功",
                    f"已成功导入 {total_rows} 行数据到目录ID: {self.catalog_id}"
                )
                
                # 询问是否返回目录页
                if messagebox.askyesno("操作完成", "是否返回目录页？"):
                    self.app.safe_call(self.on_back)
                
            except Exception as e:
                error_msg = f"导入失败：{str(e)}"
                self.app.safe_call(lambda: self.status_var.set(error_msg))
                self.app.safe_call(
                    messagebox.showerror,
                    "导入错误",
                    error_msg
                )
            
            finally:
                # 恢复状态（UI线程）
                def reset_import_state():
                    self.is_importing = False
                self.app.safe_call(reset_import_state)
                self.app.safe_call(lambda: self.import_btn.config(state="normal"))
                self.app.safe_call(lambda: self.progress_frame.pack_forget())
                # 刷新目录信息
                self.app.safe_call(self._load_catalog_info)
        
        threading.Thread(target=task, daemon=True).start()
    
    def _get_file_total_rows(self, file_path: Path) -> int:
        """获取文件总行数（用于进度计算）"""
        ext = file_path.suffix.lower()
        if ext in [".xlsx", ".xls"]:
            # Excel：通过sheet获取行数
            with pd.ExcelFile(str(file_path)) as xls:
                sheet = xls.sheet_names[0]  # 取第一个sheet
                return pd.read_excel(xls, sheet_name=sheet, engine="openpyxl").shape[0]
        elif ext == ".csv":
            # CSV：快速计数（不加载完整数据）
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return sum(1 for _ in f) - 1  # 减1是因为表头行
        return 0
    
    def _read_file_chunks(self, file_path: Path, chunk_size: int) -> pd.DataFrame:
        """分块读取文件（大文件导入优化）"""
        ext = file_path.suffix.lower()
        if ext in [".xlsx", ".xls"]:
            # Excel：按行数分块（需要先读取完整数据）
            df = pd.read_excel(str(file_path), engine="openpyxl" if ext == ".xlsx" else "xlrd")
            for i in range(0, len(df), chunk_size):
                yield df[i:i+chunk_size]
        elif ext == ".csv":
            # CSV：原生支持分块读取
            for chunk in pd.read_csv(
                str(file_path),
                chunksize=chunk_size,
                encoding_errors="ignore"
            ):
                yield chunk
        else:
            raise ValueError(f"不支持的文件格式：{ext}")
    
    def destroy(self) -> None:
        """销毁页面时清理状态"""
        self.is_importing = False
        super().destroy()