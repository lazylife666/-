import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from typing import List, Tuple, Optional
from pathlib import Path
import db  # 导入修改后的db.py


class DataPage(tk.Frame):
    def __init__(self, master, app, db_path: Path):
        super().__init__(master)
        self.app = app  # 主应用实例
        self.db_path = db_path  # 数据库路径（只传路径，不传连接）
        self.cols = []  # 目录表列名
        self.show_cols = []  # 显示的列
        self.sort_col = None  # 排序列
        self.sort_asc = True  # 排序方向（升序/降序）
        
        # 初始化UI
        self._init_ui()
        # 初始刷新目录
        self.refresh_catalog()

    def _init_ui(self):
        """初始化界面（表格、按钮等）"""
        # 顶部按钮区
        btn_frame = tk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Button(btn_frame, text="刷新目录", command=self.refresh_catalog).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="新增列", command=self._add_column).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="总表查看", command=self._go_summary).pack(side=tk.RIGHT, padx=5)

        # 表格区
        self.tree_frame = tk.Frame(self)
        self.tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        # 滚动条
        self.scrollbar_y = ttk.Scrollbar(self.tree_frame, orient=tk.VERTICAL)
        self.scrollbar_x = ttk.Scrollbar(self.tree_frame, orient=tk.HORIZONTAL)
        
        # 表格（Treeview）
        self.tree = ttk.Treeview(
            self.tree_frame,
            yscrollcommand=self.scrollbar_y.set,
            xscrollcommand=self.scrollbar_x.set,
            show="headings"  # 只显示表头和内容
        )
        
        # 绑定滚动条
        self.scrollbar_y.config(command=self.tree.yview)
        self.scrollbar_x.config(command=self.tree.xview)
        
        # 布局表格和滚动条
        self.scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.tree.pack(fill=tk.BOTH, expand=True)
        
        # 绑定表头点击（排序）和双击（重命名/打开导入页）
        self.tree.heading("#0", text="")  # 隐藏默认列
        self.tree.bind("<Button-1>", self._on_heading)  # 表头点击排序
        self.tree.bind("<Double-1>", self._on_tree_double)  # 双击事件

    def _ensure_tree(self):
        """确保表格列与数据库列一致（清除旧列，添加新列）"""
        # 清除现有列
        for col in self.tree["columns"]:
            self.tree.delete_column(col)
        # 添加新列
        self.tree["columns"] = self.show_cols
        for col in self.show_cols:
            self.tree.heading(col, text=col)  # 表头文字
            self.tree.column(col, width=100, anchor=tk.CENTER)  # 列宽和对齐

    def refresh_catalog(self):
        """刷新目录数据（核心方法，只使用db_path调用db.py函数）"""
        try:
            # 1. 获取最新列名（调用db.py，仅传路径）
            cols_now = db.catalog_columns(self.db_path)
            self._ensure_tree()

            # 2. 同步显示列（确保显示列都是存在的）
            self.show_cols = ["id"] + [c for c in self.show_cols if c in cols_now and c != "id"]
            if not self.show_cols or self.show_cols == ["id"]:
                self.show_cols = ["id"] + [c for c in cols_now if c != "id"]

            # 3. 处理排序列（如果排序列不存在，清空排序）
            if self.sort_col not in cols_now:
                self.sort_col = None

            # 4. 获取数据（带排序或默认）
            if self.sort_col:
                _cols, rows = db.fetch_catalog_sorted(self.db_path, self.sort_col, self.sort_asc)
            else:
                _cols, rows = db.fetch_catalog(self.db_path)

            # 5. 更新表格显示
            self.cols = cols_now  # 保存最新列名
            self._set_tree(cols_now, rows)

        except Exception as e:
            messagebox.showerror("刷新失败", f"目录数据刷新出错：\n{str(e)}")

    def _set_tree(self, cols: List[str], rows: List[Tuple]):
        """更新表格内容"""
        # 清空现有数据
        for item in self.tree.get_children():
            self.tree.delete(item)
        # 添加新数据
        for row in rows:
            # 确保行数据与列数匹配
            values = [row[cols.index(col)] for col in self.show_cols]
            self.tree.insert("", tk.END, values=values)

    def _on_heading(self, event):
        """表头点击排序"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "heading":
            col_id = self.tree.identify_column(event.x)  # 如 '#1'
            try:
                idx = int(col_id.replace("#", "")) - 1  # 转换为索引
                self.sort_col = self.show_cols[idx]
                # 切换排序方向
                if self.sort_col == self.sort_col:
                    self.sort_asc = not self.sort_asc
                else:
                    self.sort_asc = True
                self.refresh_catalog()  # 重新刷新数据
            except (ValueError, IndexError):
                return

    def _on_tree_double(self, event):
        """双击事件：表头重命名列，行打开导入页"""
        region = self.tree.identify("region", event.x, event.y)
        if region == "heading":
            # 重命名列
            col_id = self.tree.identify_column(event.x)
            try:
                idx = int(col_id.replace("#", "")) - 1
                old_col = self.show_cols[idx]
                if old_col == "id":
                    messagebox.showwarning("提示", "“id”列不可重命名")
                    return
                new_col = simpledialog.askstring("重命名列", f"将“{old_col}”改为：", parent=self)
                if new_col and new_col != old_col:
                    db.rename_catalog_column(self.db_path, old_col, new_col)
                    self.refresh_catalog()  # 刷新显示
                    messagebox.showinfo("成功", f"已重命名为“{new_col}”")
            except Exception as e:
                messagebox.showerror("失败", str(e))
        else:
            # 打开导入页（双击行）
            self.open_import()

    def _add_column(self):
        """新增列（简化版，实际可扩展）"""
        new_col = simpledialog.askstring("新增列", "请输入列名：", parent=self)
        if new_col:
            try:
                # 调用db.py添加列（这里假设你有add_catalog_column函数，若没有需补充）
                with sqlite3.connect(str(self.db_path)) as con:
                    con.execute(f'ALTER TABLE catalog ADD COLUMN {_qident(new_col)} TEXT')
                    con.commit()
                self.refresh_catalog()
                messagebox.showinfo("成功", f"已添加列“{new_col}”")
            except Exception as e:
                messagebox.showerror("失败", str(e))

    def open_import(self):
        """打开导入页（跳转到import_page）"""
        # 这里根据你的主程序逻辑实现跳转，例如：
        # self.app.show_page("import", catalog_id=selected_id)
        messagebox.showinfo("提示", "即将打开导入页（实际逻辑需补充）")

    def _go_summary(self):
        """跳转到总表页"""
        # 这里根据你的主程序逻辑实现跳转，例如：
        # self.app.show_page("summary")
        messagebox.showinfo("提示", "即将跳转到总表页（实际逻辑需补充）")