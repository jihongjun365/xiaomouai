"""对外展示用数字ID的生成逻辑。

生成的 digital_id 与数据库自增主键 users.id 完全独立：自增主键是内部实现细节，
不应作为"个人中心 -> 一键复制"展示的那个ID对外暴露（否则可被遍历推测注册用户规模，
或被用于枚举攻击）。这里用随机数字字符串生成一个独立展示ID，由调用方
（app/api/auth.py 创建新用户时）负责在插入前查重，查重逻辑见该函数的 docstring。
"""
import random


def generate_digital_id(length: int = 10) -> str:
    """生成一个指定长度的纯数字字符串，首位不为0（避免视觉上像被截断）。

    注意：这里只负责生成候选值，不保证全局唯一；调用方必须结合数据库的
    UNIQUE 约束 + 重试机制处理极小概率的冲突（例如插入时捕获唯一约束冲突异常后
    重新生成一次），本函数本身不做数据库查询，保持职责单一、可单测。
    """
    first_digit = random.randint(1, 9)
    rest_digits = "".join(str(random.randint(0, 9)) for _ in range(length - 1))
    return f"{first_digit}{rest_digits}"
