"""模型层共用列类型。

MySQL 下 BIGINT 的自增主键是可用的，但 SQLite（预览模式 PREVIEW_MODE=true 时使用，
见 app/db/init_db.py）只对**声明为 INTEGER PRIMARY KEY** 的列提供 rowid 自增，
BIGINT 主键既不会生成默认值，插入 NULL 时也不会自动补号。SQLite 的 INTEGER 本身
已经是 8 字节有符号整数，与 MySQL BIGINT 的取值范围一致，因此这里统一使用
`BigInteger().with_variant(Integer, "sqlite")`：

- MySQL（生产 / 非预览模式）：仍然是 BIGINT，与 database/schema.sql 完全一致；
- SQLite（本地预览模式）：落成 INTEGER，主键自增正常工作。

迁移到其他方言（如 asyncpg/PostgreSQL）时行为不受影响。
"""
from sqlalchemy import BigInteger, Integer

# 自增主键用：MySQL -> BIGINT，SQLite -> INTEGER（保证 AUTOINCREMENT/rowid 生效）。
BigIntPK = BigInteger().with_variant(Integer, "sqlite")

# 普通大整数列（积分、金额等）：MySQL -> BIGINT，SQLite -> INTEGER（SQLite 本来也只有 64 位 INTEGER）。
BigIntType = BigInteger().with_variant(Integer, "sqlite")
