# pages/home.py —— 首页（创建/打开数据库）优化版
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import sqlite3
from typing import Callable, Optional
import threading

# 导入数据库核心操作
from db import create_schema, ensure_catalog


class HomePage(ttk.Frame):
    """首页：负责数据库的创建和打开"""
    
    def __init__(
        self, 
        master: tk.Widget, 
        on_open_db: Callable[[Path], None], 
        on_create_db: Callable[[Path], None]
    ):
        super().__init__(master)
        self.on_open_db = on_open_db  # 打开数据库后的回调
        self.on_create_db = on_create_db  # 创建数据库后的回调
        self.last_dir: Optional[Path] = None  # 记录上次文件选择路径，提升体验
        self.is_loading = False  # 防止重复操作的加载状态标记
        
        self._init_ui()
    
    def _init_ui(self) -> None:
        """初始化界面布局"""
        # 主容器（添加内边距和对齐方式）
        main_frame = ttk.Frame(self, padding="20 20 20 20")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 标题
        title_label = ttk.Label(
            main_frame, 
            text="材料数据库管理系统", 
            font=("SimHei", 20, "bold")
        )
        title_label.pack(pady=(0, 30))
        
        # 功能区框架
        func_frame = ttk.Frame(main_frame)
        func_frame.pack(fill=tk.X, pady=10)
        
        # 打开数据库按钮
        self.open_btn = ttk.Button(
            func_frame, 
            text="打开已有数据库", 
            command=self._open_database,
            width=20
        )
        self.open_btn.pack(side=tk.LEFT, padx=(0, 20))
        
        # 创建数据库按钮
        self.create_btn = ttk.Button(
            func_frame, 
            text="新建数据库", 
            command=self._show_create_options,
            width=20
        )
        self.create_btn.pack(side=tk.LEFT)
        
        # 数据库类型选择区（创建数据库时显示）
        self.type_frame = ttk.LabelFrame(main_frame, text="数据库类型", padding="10 10 10 10")
        self.type_frame.pack(fill=tk.X, pady=20, ipady=10)
        self.type_frame.pack_forget()  # 默认隐藏
        
        # 预置类型选择
        self.db_type = tk.StringVar(value="高水材料")
        type_options = ["高水材料", "注浆材料", "煤矸石混凝土", "自定义类型"]
        
        ttk.Label(self.type_frame, text="选择类型：").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.type_combobox = ttk.Combobox(
            self.type_frame, 
            textvariable=self.db_type, 
            values=type_options,
            state="readonly",
            width=20
        )
        self.type_combobox.grid(row=0, column=1, sticky=tk.W, pady=5, padx=5)
        self.type_combobox.bind("<<ComboboxSelected>>", self._toggle_custom_fields)
        
        # 自定义类型字段（默认隐藏）
        self.custom_frame = ttk.Frame(self.type_frame)
        self.custom_frame.grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=5)
        
        ttk.Label(self.custom_frame, text="数据库名称：").grid(row=0, column=0, sticky=tk.W, pady=3)
        self.custom_name = ttk.Entry(self.custom_frame, width=30)
        self.custom_name.grid(row=0, column=1, sticky=tk.W, pady=3, padx=5)
        
        ttk.Label(self.custom_frame, text="类型描述：").grid(row=1, column=0, sticky=tk.W, pady=3)
        self.custom_desc = ttk.Entry(self.custom_frame, width=30)
        self.custom_desc.grid(row=1, column=1, sticky=tk.W, pady=3, padx=5)
        
        self._toggle_custom_fields()  # 初始隐藏自定义字段
        
        # 确认创建按钮
        self.confirm_create_btn = ttk.Button(
            self.type_frame, 
            text="确认创建", 
            command=self._create_database
        )
        self.confirm_create_btn.grid(row=2, column=0, columnspan=2, pady=10)
        
        # 状态提示区
        self.status_var = tk.StringVar(value="请选择操作：打开已有数据库或新建数据库")
        status_label = ttk.Label(
            main_frame, 
            textvariable=self.status_var, 
            foreground="#666666",
            font=("SimHei", 10)
        )
        status_label.pack(side=tk.BOTTOM, pady=20)
    
    def _toggle_custom_fields(self, event: Optional[tk.Event] = None) -> None:
        """根据选择的数据库类型，显示/隐藏自定义字段"""
        is_custom = self.db_type.get() == "自定义类型"
        state = "normal" if is_custom else "disabled"
        
        # 启用/禁用自定义字段
        for widget in self.custom_frame.winfo_children():
            widget.configure(state=state)
        
        # 清空自定义字段（当切换到非自定义类型时）
        if not is_custom:
            self.custom_name.delete(0, tk.END)
            self.custom_desc.delete(0, tk.END)
    
    def _show_create_options(self) -> None:
        """显示创建数据库的选项区域"""
        self.type_frame.pack(fill=tk.X, pady=20, ipady=10)
        self.status_var.set("请选择数据库类型，或自定义类型后点击“确认创建”")
    
    def _open_database(self) -> None:
        """打开已有数据库文件"""
        if self.is_loading:
            return  # 防止重复操作
        
        # 记录上次打开路径，提升用户体验
        initial_dir = str(self.last_dir) if self.last_dir else None
        
        # 打开文件选择对话框
        file_path = filedialog.askopenfilename(
            title="选择数据库文件",
            filetypes=[("SQLite数据库", "*.db"), ("所有文件", "*.*")],
            initialdir=initial_dir
        )
        
        if not file_path:
            return  # 用户取消选择
        
        db_path = Path(file_path)
        self.last_dir = db_path.parent  # 更新上次路径
        
        # 验证文件是否有效
        self._set_loading(True)
        self.status_var.set(f"正在验证数据库文件：{db_path.name}...")
        
        # 子线程中验证数据库，避免UI阻塞
        def validate_task():
            try:
                # 尝试连接并验证目录表是否存在
                with sqlite3.connect(str(db_path)) as con:
                    con.execute("SELECT * FROM catalog LIMIT 1")
                # 验证成功，回调打开数据库
                self.master.after(0, lambda: self.on_open_db(db_path))
            except sqlite3.Error as e:
                self.master.after(0, lambda: messagebox.showerror(
                    "打开失败", 
                    f"数据库文件无效或已损坏：\n{str(e)}"
                ))
            finally:
                self.master.after(0, lambda: self._set_loading(False))
                self.master.after(0, lambda: self.status_var.set("请选择操作：打开已有数据库或新建数据库"))
        
        threading.Thread(target=validate_task, daemon=True).start()
    
    def _create_database(self) -> None:
        """创建新的数据库文件"""
        if self.is_loading:
            return  # 防止重复操作
        
        db_type = self.db_type.get()
        custom_name = self.custom_name.get().strip()
        
        # 验证自定义类型的名称
        if db_type == "自定义类型" and not custom_name:
            messagebox.showwarning("输入错误", "自定义类型的数据库名称不能为空")
            return
        
        # 选择保存路径
        initial_dir = str(self.last_dir) if self.last_dir else None
        default_name = custom_name if custom_name else f"{db_type}数据库.db"
        
        file_path = filedialog.asksaveasfilename(
            title="保存数据库文件",
            defaultextension=".db",
            filetypes=[("SQLite数据库", "*.db"), ("所有文件", "*.*")],
            initialdir=initial_dir,
            initialfile=default_name
        )
        
        if not file_path:
            return  # 用户取消选择
        
        db_path = Path(file_path)
        self.last_dir = db_path.parent  # 更新上次路径
        
        # 检查文件是否已存在
        if db_path.exists():
            if not messagebox.askyesno("文件已存在", "该文件已存在，是否覆盖？"):
                return
        
        # 创建数据库（子线程中执行，避免UI阻塞）
        self._set_loading(True)
        self.status_var.set(f"正在创建数据库：{db_path.name}...")
        
        def create_task():
            try:
                # 创建数据库文件和目录表
                with sqlite3.connect(str(db_path)) as con:
                    ensure_catalog(db_path, con)  # 创建目录表
                    # 如果是预置类型，创建对应表结构
                    if db_type in ["高水材料", "注浆材料", "煤矸石混凝土"]:
                        create_schema(db_path, db_type)
                
                # 创建成功，回调打开数据库
                self.master.after(0, lambda: self.on_create_db(db_path))
            except Exception as e:
                self.master.after(0, lambda e=e: messagebox.showerror(
                    "创建失败", 
                    f"数据库创建出错：\n{str(e)}"
                ))
            finally:
                self.master.after(0, lambda: self._set_loading(False))
                self.master.after(0, lambda: self.status_var.set("请选择操作：打开已有数据库或新建数据库"))
        
        threading.Thread(target=create_task, daemon=True).start()
    
    def _set_loading(self, loading: bool) -> None:
        """设置加载状态，禁用/启用按钮"""
        self.is_loading = loading
        state = "disabled" if loading else "normal"
        
        self.open_btn.configure(state=state)
        self.create_btn.configure(state=state)
        self.confirm_create_btn.configure(state=state)
        self.type_combobox.configure(state="disabled" if loading else "readonly")
    
    def destroy(self) -> None:
        """销毁页面时清理资源"""
        self.is_loading = False  # 重置状态
        super().destroy()