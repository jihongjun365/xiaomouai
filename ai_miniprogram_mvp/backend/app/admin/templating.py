"""运营管理后台共享的 Jinja2 模板环境.

单独拎成一个模块，避免每个路由文件各自 new 一个 `Jinja2Templates` 实例（模板目录路径只
解析一次）。模板文件全部放在同目录下的 `templates/` 子目录中。
"""
from pathlib import Path

from fastapi.templating import Jinja2Templates

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
