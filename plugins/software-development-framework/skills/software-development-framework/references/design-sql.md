# SQL 与中文类 SQL

沿用目标项目的数据库方言、迁移约定和参数绑定方式。设计稿中的 SQL 作为待评审的源码，保存前只解析语法。表和列是否存在、权限、迁移是否可执行及约束实际行为，按项目证据与隔离测试确认。

## 原生 SQL

用 `sql` 围栏，可加方言，例如 `sql postgres`、`sql mysql` 或 `sql sqlite`。支持多行及多条 SQL，语句之间用分号分隔。已有数据库项目应使用其实际方言。未标明方言时用 SQLGlot 的通用语法。

```sql postgres
CREATE TABLE order_items (
    id BIGINT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    FOREIGN KEY (order_id) REFERENCES orders (id)
        ON DELETE CASCADE ON UPDATE RESTRICT
);

SELECT i.id, i.quantity
FROM order_items AS i
JOIN orders AS o ON o.id = i.order_id
WHERE o.id = :order_id;
```

## 中文类 SQL

用 `sql-like` 围栏，每行一条。操作词和连接词用中文，标识符、类型、参数和值表达式沿用 SQL。更新未写 `条件` 时涉及全表；整表删除须明确写 `删除 表名 全部`。评审时核对影响的行范围。

```sql-like postgres
建表 order_items (id BIGINT PRIMARY KEY, order_id BIGINT NOT NULL, quantity INTEGER NOT NULL)
为 order_items 添加外键 (order_id) 引用 orders (id) 删除时 级联 更新时 限制
向 order_items 插入 (id、order_id、quantity) 值 (:item_id, :order_id, :quantity)
从 order_items 查询 id, quantity 条件 order_id = :order_id
更新 order_items 设置 quantity = :quantity 条件 id = :item_id
删除 order_items 条件 id = :item_id
```

外键可用 `删除时`、`更新时` 分别描述动作。支持 `级联`、`限制`、`置空`、`设为默认`、`不执行动作`。SQLite 外键应写在 `建表` 的 SQL 列或约束定义中，现有表的变更按项目的重建迁移处理。联接、聚合、索引或复杂迁移可以直接写原生 SQL。[PostgreSQL 约束](https://www.postgresql.org/docs/current/ddl-constraints.html) · [SQLite 外键](https://www.sqlite.org/foreignkeys.html)

## 在伪代码中混用

行首 `SQL[方言]` 或 `类SQL[方言]` 表示一条可检查的数据库语句。方括号及方言可一起省略。参数绑定和预期结果按项目实际接口补充。

```pseudocode
def remove_order_item(order_id, item_id):
    with store.transaction() as tx:
        SQL[postgres] SELECT id FROM orders WHERE id = :order_id
        类SQL[postgres] 删除 order_items 条件 order_id = :order_id AND id = :item_id
        返回删除的行数。
```

## 验收

```pseudocode
test deleting_order_cascades_to_its_items:
    准备：
        在隔离数据库中为订单 1 和订单 2 各创建一条明细。
    执行：
        SQL[postgres] DELETE FROM orders WHERE id = 1
    验证：
        SQL[postgres] SELECT order_id FROM order_items ORDER BY order_id
        验证查询只返回订单 2 的明细。
```

## 保存检查

在使用 SQL 的环境中安装 Skill 随附的解析依赖。原有伪代码和 Python 骨架的检查可以独立运行。

```sh
python3 -m pip install -r plugins/software-development-framework/skills/software-development-framework/scripts/requirements-sql.txt
python3 plugins/software-development-framework/skills/software-development-framework/scripts/check_design_syntax.py design.md
python3 plugins/software-development-framework/skills/software-development-framework/scripts/check_design_syntax.py --format sql --dialect postgres migration.sql
```

中文类 SQL 先转为 SQL，再用同一个方言解析。缺少解析器、无效语法、未知方言或解析器只能将语句当作不透明命令时，检查失败并阻止保存。评审级联时记录会连带删除或修改的表、受影响的范围及回滚验证。
