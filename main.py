# main.py —— 应用程序入口（优化版）
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from typing import Optional, Dict, Type, Callable
import threading

# 导入页面模块
from pages.home import HomePage
from pages.data import DataPage
from pages.import_page import ImportPage
from pages.summary import SummaryPage


class App(tk.Tk):
    """主应用程序类，管理页面切换和生命周期"""
    
    def __init__(self):
        super().__init__()
        self.title("材料数据库管理系统")
        self.geometry("1200x800")  # 初始窗口大小
        self.minsize(800, 600)     # 最小窗口大小
        
        # 数据库路径（当前打开的数据库）
        self.db_path: Optional[Path] = None
        
        # 页面缓存：键为页面标识，值为页面实例
        self.page_cache: Dict[str, ttk.Frame] = {}
        
        # 当前显示的页面
        self.current_page: Optional[ttk.Frame] = None
        
        # 创建主容器（用于承载所有页面）
        self.container = ttk.Frame(self)
        self.container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 初始化时显示首页
        self.show_home()

    def safe_call(self, func: Callable, *args, **kwargs) -> None:
        """
        安全调用UI更新函数（确保在主线程执行）
        用于子线程中需要更新UI的场景
        """
        if self.winfo_exists():  # 窗口存在时才执行
            self.after(0, func, *args, **kwargs)

    def _clear_current_page(self) -> None:
        """清除当前显示的页面（不销毁，仅隐藏）"""
        if self.current_page:
            self.current_page.pack_forget()

    def _destroy_unused_pages(self, keep: Optional[list[str]] = None) -> None:
        """
        销毁不需要缓存的页面，释放资源
        :param keep: 需要保留的页面标识列表
        """
        keep = keep or []
        to_remove = [key for key in self.page_cache if key not in keep]
        for key in to_remove:
            page = self.page_cache.pop(key, None)
            if page and hasattr(page, 'destroy'):
                try:
                    page.destroy()
                except Exception as e:
                    print(f"销毁页面 {key} 失败: {e}")

    def show_home(self) -> None:
        """显示首页（不缓存，每次打开都是新实例）"""
        self._clear_current_page()
        
        # 首页不需要缓存，先销毁其他所有页面
        self._destroy_unused_pages(keep=[])
        
        # 创建首页实例
        self.current_page = HomePage(
            master=self.container,
            on_open_db=self._on_open_db,
            on_create_db=self._on_create_db
        )
        self.current_page.pack(fill=tk.BOTH, expand=True)
        
        # 更新窗口标题
        self.title("材料数据库管理系统 - 首页")

    def _on_open_db(self, db_path: Path) -> None:
        """打开数据库后的回调（切换到目录页）"""
        self.db_path = db_path
        self.show_data()

    def _on_create_db(self, db_path: Path) -> None:
        """创建数据库后的回调（切换到目录页）"""
        self.db_path = db_path
        self.show_data()

    def show_data(self) -> None:
        """显示目录页（缓存页面，提升切换效率）"""
        if not self.db_path:
            messagebox.showerror("错误", "请先打开或创建数据库")
            self.show_home()
            return

        self._clear_current_page()
        page_key = "data"
        
        # 从缓存获取或创建目录页
        if page_key not in self.page_cache:
            # 创建目录页实例
            self.page_cache[page_key] = DataPage(
                master=self.container,
                db_path=self.db_path,
                on_back=self.show_home,
                on_import=self.show_import,
                on_summary=self.show_summary,
                app=self  # 传递app实例，便于子页面调用safe_call
            )
        
        # 显示目录页
        self.current_page = self.page_cache[page_key]
        self.current_page.pack(fill=tk.BOTH, expand=True)
        
        # 刷新目录数据（确保显示最新内容）
        if hasattr(self.current_page, 'refresh_catalog'):
            self.current_page.refresh_catalog()
        
        # 更新窗口标题
        self.title(f"材料数据库管理系统 - 目录 ({self.db_path.name})")

    def show_import(self, catalog_id: int) -> None:
        """
        显示导入页
        :param catalog_id: 目录ID（对应的数据表ID）
        """
        if not self.db_path:
            messagebox.showerror("错误", "请先打开或创建数据库")
            self.show_home()
            return

        self._clear_current_page()
        page_key = f"import_{catalog_id}"
        
        # 创建导入页实例（不长期缓存，避免占用资源）
        self.page_cache[page_key] = ImportPage(
            master=self.container,
            db_path=self.db_path,
            catalog_id=catalog_id,
            on_back=self.show_data,
            app=self  # 传递app实例，便于子线程更新UI
        )
        
        # 显示导入页
        self.current_page = self.page_cache[page_key]
        self.current_page.pack(fill=tk.BOTH, expand=True)
        
        # 更新窗口标题
        self.title(f"材料数据库管理系统 - 导入数据 (ID: {catalog_id})")

    def show_summary(self) -> None:
        """显示总表页（缓存页面）"""
        if not self.db_path:
            messagebox.showerror("错误", "请先打开或创建数据库")
            self.show_home()
            return

        self._clear_current_page()
        page_key = "summary"
        
        # 从缓存获取或创建总表页
        if page_key not in self.page_cache:
            self.page_cache[page_key] = SummaryPage(
                master=self.container,
                db_path=self.db_path,
                on_back=self.show_data,
                app=self  # 传递app实例，便于子线程更新UI
            )
        
        # 显示总表页
        self.current_page = self.page_cache[page_key]
        self.current_page.pack(fill=tk.BOTH, expand=True)
        
        # 刷新总表数据
        if hasattr(self.current_page, 'refresh_summary'):
            # 总表刷新可能耗时，使用子线程避免UI卡顿
            def refresh_task():
                try:
                    if hasattr(self.current_page, 'refresh_summary'):
                        self.current_page.refresh_summary()
                except Exception as e:
                    self.safe_call(
                        messagebox.showerror, 
                        "刷新失败", 
                        f"总表数据刷新出错：{str(e)}"
                    )
            
            threading.Thread(target=refresh_task, daemon=True).start()
        
        # 更新窗口标题
        self.title(f"材料数据库管理系统 - 总表 ({self.db_path.name})")

    def __del__(self):
        """对象销毁时释放所有页面资源"""
        self._destroy_unused_pages(keep=[])


if __name__ == "__main__":
    # 确保中文显示正常
    app = App()
    
    # 配置全局样式（可选，根据需要调整）
    style = ttk.Style()
    style.configure("Treeview", rowheight=25)  # 增大表格行高，提升可读性
    style.configure("TButton", padding=5)      # 按钮增加内边距
    
    app.mainloop()