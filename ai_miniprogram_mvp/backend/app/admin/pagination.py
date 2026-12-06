"""列表页分页辅助函数：生成保留当前筛选条件的"上一页/下一页"链接.

所有管理后台列表页统一用简单的 query string 分页（`?page=N&...`），不引入复杂的分页组件。
"""
from urllib.parse import urlencode


def build_page_url(base_path: str, page: int, **filters: str | int | None) -> str:
    """拼接 `base_path?page=N&筛选参数=...` 形式的URL，自动丢弃值为空的筛选条件。"""
    params = {key: value for key, value in filters.items() if value not in (None, "")}
    params["page"] = page
    return f"{base_path}?{urlencode(params)}"
