# pages/summary.py —— 总表页（数据汇总与导出）优化版
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any
import pandas as pd
import threading
from datetime import datetime

# 导入数据库核心操作
from db import build_total_dataframe, export_total_to_excel, list_data_tables


class SummaryPage(ttk.Frame):
    """总表页：汇总所有数据并支持导出Excel"""
    
    def __init__(
        self,
        master: tk.Widget,
        db_path: Path,
        on_back: Callable[[], None],
        app: Any  # 主应用实例，用于安全更新UI
    ):
        super().__init__(master)
        self.db_path = db_path
        self.on_back = on_back
        self.app = app  # 用于调用app.safe_call()
        
        # 状态管理
        self.is_refreshing = False  # 汇总刷新状态
        self.is_exporting = False   # 导出状态
        self.last_export_dir: Optional[Path] = None  # 上次导出路径
        self.total_df: Optional[pd.DataFrame] = None  # 缓存汇总数据
        
        # 分页控制
        self.current_page = 1
        self.page_size = 200  # 每页显示200行（平衡渲染速度和浏览体验）
        self.total_pages = 1
        self.total_rows = 0
        
        # 可见列配置
        self.visible_columns: List[str] = []
        
        # 初始化UI
        self._init_ui()
    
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
        
        # 刷新按钮
        self.refresh_btn = ttk.Button(
            top_frame,
            text="刷新总表",
            command=self.refresh_summary
        )
        self.refresh_btn.pack(side=tk.LEFT, padx=(0, 10))
        
        # 导出按钮
        self.export_btn = ttk.Button(
            top_frame,
            text="导出Excel",
            command=self._export_excel,
            state="disabled"  # 未加载数据时禁用
        )
        self.export_btn.pack(side=tk.LEFT, padx=(0, 10))
        
        # 列管理按钮
        self.col_menu_btn = ttk.Menubutton(top_frame, text="列管理")
        self.col_menu = tk.Menu(self.col_menu_btn, tearoff=0)
        self.col_menu.add_command(label="选择显示列", command=self._choose_visible_columns)
        self.col_menu.add_command(label="新增临时列", command=self._add_temp_column)
        self.col_menu_btn.config(menu=self.col_menu)
        self.col_menu_btn.pack(side=tk.LEFT)
        
        # 总表信息区
        info_frame = ttk.Frame(self)
        info_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.table_count_var = tk.StringVar(value="数据表数量：--")
        ttk.Label(info_frame, textvariable=self.table_count_var).pack(side=tk.LEFT, padx=10)
        
        self.total_rows_var = tk.StringVar(value="总记录数：--")
        ttk.Label(info_frame, textvariable=self.total_rows_var).pack(side=tk.LEFT, padx=10)
        
        # 表格区域（带滚动条）
        table_frame = ttk.LabelFrame(self, text="总表数据（汇总所有导入数据）")
        table_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # 滚动条
        vsb = ttk.Scrollbar(table_frame)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        
        hsb = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 总表表格
        self.summary_tree = ttk.Treeview(
            table_frame,
            yscrollcommand=vsb.set,
            xscrollcommand=hsb.set,
            selectmode="none"  # 不可选择（数据量大时选择功能意义不大）
        )
        self.summary_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        vsb.config(command=self.summary_tree.yview)
        hsb.config(command=self.summary_tree.xview)
        
        # 表格样式
        style = ttk.Style()
        style.configure("Summary.Treeview", rowheight=25)
        self.summary_tree.configure(style="Summary.Treeview")
        
        # 分页控制区
        self.pagination_frame = ttk.Frame(self)
        self.pagination_frame.pack(fill=tk.X, pady=10)
        
        self.prev_btn = ttk.Button(
            self.pagination_frame,
            text="上一页",
            command=self._prev_page,
            state="disabled"
        )
        self.prev_btn.pack(side=tk.LEFT, padx=(0, 10))
        
        self.page_label = ttk.Label(self.pagination_frame, text="第 1 页 / 共 1 页")
        self.page_label.pack(side=tk.LEFT, padx=(0, 10))
        
        self.next_btn = ttk.Button(
            self.pagination_frame,
            text="下一页",
            command=self._next_page,
            state="disabled"
        )
        self.next_btn.pack(side=tk.LEFT)
        
        # 进度条区域（默认隐藏）
        self.progress_frame = ttk.Frame(self)
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            self.progress_frame,
            variable=self.progress_var,
            length=400,
            mode="indeterminate"  # 汇总阶段进度未知，用循环进度条
        )
        self.progress_label = ttk.Label(self.progress_frame, text="汇总数据中...")
        
        # 状态提示区
        self.status_var = tk.StringVar(value="请点击“刷新总表”加载汇总数据")
        status_label = ttk.Label(
            self,
            textvariable=self.status_var,
            foreground="#666666",
            anchor=tk.W
        )
        status_label.pack(side=tk.BOTTOM, fill=tk.X, pady=5)
    
    def refresh_summary(self) -> None:
        """刷新总表数据（核心功能，子线程执行）"""
        if self.is_refreshing or self.is_exporting:
            return
        
        # 初始化刷新状态
        self.is_refreshing = True
        self.refresh_btn.config(state="disabled")
        self.export_btn.config(state="disabled")
        self.progress_frame.pack(fill=tk.X, pady=10)
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10)
        self.progress_label.pack(side=tk.LEFT, padx=10)
        self.progress_bar.start()  # 启动循环进度条
        self.status_var.set("正在汇总所有数据表...（数据量大时可能耗时较长）")
        
        def task():
            try:
                # 1. 获取数据表数量（用于状态提示）
                table_count = len(list_data_tables(self.db_path))
                self.app.safe_call(
                    lambda: self.table_count_var.set(f"数据表数量：{table_count}")
                )
                
                # 2. 汇总数据（使用优化后的build_total_dataframe，分表加载）
                self.total_df = build_total_dataframe(self.db_path)
                if self.total_df.empty:
                    self.app.safe_call(
                        lambda: self.status_var.set("没有可汇总的数据，请先导入数据")
                    )
                    return
                
                # 3. 初始化分页参数
                self.total_rows = len(self.total_df)
                self.total_pages = max(1, (self.total_rows + self.page_size - 1) // self.page_size)
                self.current_page = 1  # 重置到第一页
                
                # 4. 初始化可见列（首次加载显示所有列）
                if not self.visible_columns:
                    self.visible_columns = self.total_df.columns.tolist()
                
                # 5. 更新UI（表格列、数据、分页）
                self.app.safe_call(self._update_summary_columns)
                self.app.safe_call(self._render_current_page)
                self.app.safe_call(self._update_pagination)
                
                # 6. 更新状态和按钮
                self.app.safe_call(
                    lambda: self.total_rows_var.set(f"总记录数：{self.total_rows}")
                )
                self.app.safe_call(
                    lambda: self.status_var.set(
                        f"数据汇总完成，共 {self.total_rows} 条记录，{table_count} 个数据表"
                    )
                )
                self.app.safe_call(lambda: self.export_btn.config(state="normal"))
            
            except Exception as e:
                error_msg = f"汇总失败：{str(e)}"
                self.app.safe_call(lambda: self.status_var.set(error_msg))
                self.app.safe_call(
                    messagebox.showerror,
                    "汇总错误",
                    error_msg
                )
            
            finally:
                # 恢复状态
                def reset_export_state():
                    self.is_exporting = False
                self.app.safe_call(reset_export_state)
                self.app.safe_call(lambda: self.export_btn.config(state="normal"))
                self.app.safe_call(lambda: self.refresh_btn.config(state="normal"))
                self.app.safe_call(lambda: self.progress_frame.pack_forget())
        
        threading.Thread(target=task, daemon=True).start()
    
    def _update_summary_columns(self) -> None:
        """更新总表列（UI线程执行）"""
        if self.total_df is None:
            return
        
        # 清除现有列
        for col in self.summary_tree["columns"]:
            self.summary_tree.delete_column(col)
        
        # 设置可见列
        self.summary_tree["columns"] = self.visible_columns
        for col in self.visible_columns:
            self.summary_tree.heading(col, text=col)
            # 根据列名长度动态调整初始宽度
            self.summary_tree.column(col, width=max(100, len(col)*15), stretch=tk.YES)
    
    def _render_current_page(self) -> None:
        """渲染当前页数据（UI线程执行，避免一次性渲染过多行）"""
        if self.total_df is None:
            return
        
        # 清空现有数据
        self.summary_tree.delete(*self.summary_tree.get_children())
        
        # 计算当前页数据范围
        start = (self.current_page - 1) * self.page_size
        end = min(start + self.page_size, self.total_rows)
        page_df = self.total_df.iloc[start:end]
        
        # 插入当前页数据
        for i, (_, row) in enumerate(page_df.iterrows()):
            # 行号 = 起始行号 + i + 1
            row_num = start + i + 1
            # 只显示可见列的值
            values = [str(row[col]) for col in self.visible_columns]
            self.summary_tree.insert("", tk.END, text=str(row_num), values=values)
        
        # 更新状态提示当前页范围
        self.status_var.set(f"显示第 {start+1}-{end} 行（共 {self.total_rows} 行）")
    
    def _update_pagination(self) -> None:
        """更新分页控件状态（UI线程执行）"""
        self.page_label.config(text=f"第 {self.current_page} 页 / 共 {self.total_pages} 页")
        self.prev_btn.config(state="normal" if self.current_page > 1 else "disabled")
        self.next_btn.config(state="normal" if self.current_page < self.total_pages else "disabled")
    
    def _prev_page(self) -> None:
        """上一页"""
        if self.current_page > 1:
            self.current_page -= 1
            self._render_current_page()
            self._update_pagination()
    
    def _next_page(self) -> None:
        """下一页"""
        if self.current_page < self.total_pages:
            self.current_page += 1
            self._render_current_page()
            self._update_pagination()
    
    def _choose_visible_columns(self) -> None:
        """选择显示的列（UI线程执行）"""
        if self.total_df is None or self.total_df.empty:
            messagebox.showinfo("提示", "请先刷新总表加载数据")
            return
        
        all_cols = self.total_df.columns.tolist()
        dialog = tk.Toplevel(self)
        dialog.title("选择显示列")
        dialog.geometry("300x400")
        dialog.transient(self)
        dialog.grab_set()
        
        # 滚动区域
        frame = ttk.Frame(dialog)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        canvas = tk.Canvas(frame)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # 复选框
        vars_dict: Dict[str, tk.BooleanVar] = {}
        for col in all_cols:
            var = tk.BooleanVar(value=col in self.visible_columns)
            vars_dict[col] = var
            ttk.Checkbutton(
                scrollable_frame,
                text=col,
                variable=var
            ).pack(anchor=tk.W, pady=2)
        
        # 确认按钮
        def on_ok():
            new_visible = [col for col in all_cols if vars_dict[col].get()]
            if not new_visible:  # 至少保留一列
                new_visible = all_cols[:1]
            self.visible_columns = new_visible
            self._update_summary_columns()
            self._render_current_page()  # 重新渲染当前页
            dialog.destroy()
        
        ttk.Button(dialog, text="确定", command=on_ok).pack(pady=10)
        
        # 布局滚动区域
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.wait_window(dialog)
    
    def _add_temp_column(self) -> None:
        """新增临时列（仅在当前会话有效，不影响数据库）"""
        if self.total_df is None or self.total_df.empty:
            messagebox.showinfo("提示", "请先刷新总表加载数据")
            return
        
        col_name = tk.simpledialog.askstring("新增临时列", "请输入临时列名称：")
        if not col_name or not col_name.strip():
            messagebox.showwarning("输入错误", "列名不能为空")
            return
        col_name = col_name.strip()
        
        if col_name in self.total_df.columns:
            messagebox.showwarning("错误", f"列名“{col_name}”已存在")
            return
        
        # 添加空列（临时，不写入数据库）
        self.total_df[col_name] = ""
        self.visible_columns.append(col_name)  # 自动显示新列
        
        # 更新UI
        self._update_summary_columns()
        self._render_current_page()
        self.status_var.set(f"已添加临时列“{col_name}”（仅当前会话有效）")
    
    def _export_excel(self) -> None:
        """导出总表到Excel（子线程执行，支持大文件分块导出）"""
        if self.is_exporting or self.is_refreshing or self.total_df is None or self.total_df.empty:
            return
        
        # 选择导出路径
        initial_dir = str(self.last_export_dir) if self.last_export_dir else None
        default_name = f"总表汇总_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        file_path = filedialog.asksaveasfilename(
            title="导出总表到Excel",
            defaultextension=".xlsx",
            filetypes=[("Excel文件", "*.xlsx"), ("所有文件", "*.*")],
            initialdir=initial_dir,
            initialfile=default_name
        )
        
        if not file_path:
            return  # 用户取消
        
        export_path = Path(file_path)
        self.last_export_dir = export_path.parent
        
        # 初始化导出状态
        self.is_exporting = True
        self.export_btn.config(state="disabled")
        self.refresh_btn.config(state="disabled")
        self.progress_frame.pack(fill=tk.X, pady=10)
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10)
        self.progress_label.pack(side=tk.LEFT, padx=10)
        self.progress_bar.config(mode="determinate")  # 导出进度可确定
        self.status_var.set("开始导出数据到Excel...")
        
        def task():
            try:
                # 调用优化后的导出函数（全量数据，分块写入）
                export_total_to_excel(self.db_path, str(export_path))
                
                # 导出完成
                self.app.safe_call(self.progress_var.set, 100)
                self.app.safe_call(self.progress_label.config, text="导出完成")
                self.app.safe_call(
                    lambda: self.status_var.set(f"总表已成功导出到：{export_path}")
                )
                self.app.safe_call(
                    messagebox.showinfo,
                    "导出成功",
                    f"总表已导出到：\n{export_path}\n\n共 {self.total_rows} 条记录"
                )
            
            except Exception as e:
                error_msg = f"导出失败：{str(e)}"
                self.app.safe_call(lambda: self.status_var.set(error_msg))
                self.app.safe_call(
                    messagebox.showerror,
                    "导出错误",
                    error_msg
                )
            
            finally:
                # 恢复状态：将赋值逻辑封装到普通函数中
                def reset_export_state():
                    self.is_exporting = False  # 赋值操作放在普通函数里
                self.app.safe_call(reset_export_state)  # 调用函数
                
                self.app.safe_call(lambda: self.export_btn.config(state="normal"))
                self.app.safe_call(lambda: self.refresh_btn.config(state="normal"))
                self.app.safe_call(lambda: self.progress_frame.pack_forget())
        
        threading.Thread(target=task, daemon=True).start()
    
    def destroy(self) -> None:
        """销毁页面时清理缓存数据"""
        self.total_df = None  # 释放DataFrame内存
        super().destroy()