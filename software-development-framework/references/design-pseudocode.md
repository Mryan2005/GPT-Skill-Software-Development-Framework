# 设计伪代码与源码骨架

一个设计小节描述一项可验证的变更。标出需求、源码位置、接口和验收案例。在小节中用伪代码写完整的行为，随后给出能映射到目标项目的源码骨架。外部调用可以用抽象接口表达，说明它的输入、结果、错误和状态变化。

## 语句与执行顺序

- 用 Python 风格的缩进、`class`、`Protocol`、`def`、`if`、`for` 和 `return` 组织代码。自然语言可以直接作为语句，例如「如果库存不足，抛出 OutOfStock」或「返回 order_id」。缩进划定作用域，块内按顺序执行。语句里的条件、影响和结果需要足以确定行为。诸如「适当限制数量」的句子要标明缺少的业务规则。
- `goto invalid` 和「跳到 invalid」等价，目标用 `label invalid:` 声明且在同一函数内唯一。允许从普通分支退出到外围处理段。跳转不得进入别的块、越过后续要使用的变量初始化，或跨越事务和并发块的边界。生成源码时按目标语言表达等价控制流。
- `with ...transaction() as tx:` 声明事务边界。正常退出先提交，异常退出回滚，提交成功后才能返回或对外使用事务结果。标明存储契约需要的隔离级别、锁或唯一约束，以及影响行为的失败条件。库存验证与扣减等有竞争的操作应由同一个可验证的存储契约保障。
- `with parallel() as group:` 表达彼此独立的只读分支。各分支读取同一项设计明确的输入，块退出前等待全部结束。结果按声明顺序对应调用，多个失败时传播声明顺序中的第一个错误，失败时停止消费结果。并发写入通过项目的事务和并发控制接口表达，验收写明允许的最终状态。

设计文件使用 `pseudocode` 围栏。结构语句一行一条，用空格缩进。协议里的签名可以写成 `def method(...) -> Result: ...`。中文条件块可用「如果 条件：」和「否则：」，单行跳转可写「如果 条件，跳到 label。」。普通自然语言语句保持原样。[保存前语法合规检查](planning.md#保存前语法合规检查)

数据库设计支持可检查的[SQL 与中文类 SQL](design-sql.md)。可以在伪代码的事务、分支中写行内语句，也可以在设计小节中写多行 SQL。

界面结构用 [HTML 风格的低代码语句](design-ui.md) 描述，事件引用本语言中的行为入口。

共享状态的互斥可以用 `P(sem)`、`V(sem)`，或等价的 `wait(sem)`、`signal(sem)`。中文语句可写「等待信号量 sem」和「释放信号量 sem」。[信号量互斥与源码示例](design-semaphore.md)

## 在自然语言中夹写代码

像口语里夹英文一样，一句自然语言里可以直接放入变量、表达式、调用或一条完整的简单语句。用单个反引号标出实际代码，其余文字写清业务动作。自然语言和独立代码语句可以交替出现。这里借鉴的是口语表达方式，仍用本 Framework 的 Python 风格缩进。[表达方式参考](https://github.com/StepfenShawn/Cantonese)

```pseudocode
def reserve(stock, qty):
    如果 `stock < qty` 嘅話：
        就 `raise OutOfStock`。
    把 `stock - qty` 記做 `remaining`。
    return `remaining`

test insufficient_stock:
    执行：
        呼叫 `reserve(1, 2)`，記低拋出嘅錯誤。
    验证：
        验证 `error_type is OutOfStock`。
```

保存前单独检查反引号里的代码。条件块标题和「验证」断言中的代码必须是表达式。其他自然语言行可以嵌入表达式、单条简单 Python 风格语句，或用 `SQL[方言]`、`类SQL[方言]` 标记的数据库语句。多行代码继续用缩进或对应的 SQL 围栏。AI 生成源码时结合片段和句子理解行为，设计评审核对句子的含义。

## 引入名称

| 写法 | 解析方式 |
| --- | --- |
| `引入 Protocol、AbstractContextManager` | 按目标语言查项目的现有导入、定义和标准库。每个名字都需要能唯一绑定。 |
| `从 dataclasses 引入 dataclass` | 指定来源和名称，按指定来源核实接口。 |
| `from typing import Protocol as Interface`、`import types` | 采用 Python 风格的来源、模块成员和 `as` 别名语义，生成目标语言的实际导入。 |

显式来源优先于同一绑定名的简写。相同绑定去重，两个互相冲突的显式来源作为待确认项。例如，遇到 `引入 Result` 而项目同时提供 `app.api.Result` 和 `app.storage.Result`，应列出两个候选并标出受影响的签名。明确的选择可以写成 `从 app.storage 引入 Result`。找不到符号时标出缺失依赖或接口，让可独立生成的骨架继续前进。

## 配对示例：提交订单

设计小节 `checkout.submit` 定位到调用订单存储的服务方法。存储事务负责原子地验证并扣减库存，随后写入订单。失败时回滚两项变更。两个请求竞争最后一件商品时，恰有一个可以提交。

### 设计伪代码

```pseudocode
引入 Protocol、AbstractContextManager
从 dataclasses 引入 dataclass

class OrderStore(Protocol):
    def transaction(self) -> AbstractContextManager[OrderTransaction]: ...

class Checkout:
    def submit(self, req: OrderRequest) -> OrderId:
        如果请求没有商品，跳到 invalid。

        with self.orders.transaction() as tx:
            扣减库存。库存不足时抛出 OutOfStock。
            创建订单，将订单 ID 记为 order_id。写入失败时抛出 OrderWriteFailed。

        返回 order_id。

        label invalid:
            抛出 InvalidRequest。
```

如果设计还需要并发读取商品信息，可以在写事务前加下列语句。该读取用于展示价格和商品信息，库存仍在事务中核实。

```pseudocode
with parallel() as group:
    商品 = group.start(catalog.load_items, req.items)
    价格 = group.start(pricing.quote, req.items)

使用商品和价格的结果。
```

### Python 源码骨架

示例补齐业务类型；已有项目可复用它自己的定义。协议方法描述待接入的接口，具体方法用 `NotImplementedError` 标记尚待实现。

```python
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol


OrderId = str


@dataclass(frozen=True)
class OrderRequest:
    items: dict[str, int]


class InvalidRequest(Exception):
    pass


class OutOfStock(Exception):
    pass


class OrderWriteFailed(Exception):
    pass


class OrderTransaction(Protocol):
    def reserve(self, items: dict[str, int]) -> None: ...
    def insert(self, req: OrderRequest) -> OrderId: ...


class OrderStore(Protocol):
    def transaction(self) -> AbstractContextManager[OrderTransaction]: ...


class Checkout:
    def __init__(self, orders: OrderStore) -> None:
        self.orders = orders

    def submit(self, req: OrderRequest) -> OrderId:
        raise NotImplementedError
```

### 验收与测试骨架

验收使用[同一套测试伪代码](design-acceptance.md)。目标语言的测试方法沿用用例标识。

```pseudocode
test empty_order_does_not_open_transaction:
    准备：
        使用记录事务开启次数的订单存储。
    执行：
        提交空订单，捕获 InvalidRequest。
    验证：
        验证错误为 InvalidRequest，且事务开启次数为 0。

test insufficient_stock_changes_nothing:
    准备：
        库存为 1，且订单为空。
    执行：
        提交购买 2 件的订单，捕获 OutOfStock。
    验证：
        验证错误为 OutOfStock，库存仍为 1，订单仍为空。

test order_write_failure_rolls_back_stock:
    准备：
        库存为 1，且订单写入会抛出 OrderWriteFailed。
    执行：
        提交购买 1 件的订单，捕获 OrderWriteFailed。
    验证：
        验证错误为 OrderWriteFailed，库存仍为 1，订单为空。

test success_returns_committed_order_id:
    准备：
        库存为 2，允许写入订单。
    执行：
        提交购买 1 件的订单，记录返回的 ID。
    验证：
        验证该 ID 能查到已提交的订单，且库存为 1。

test concurrent_orders_compete_for_last_item:
    准备：
        库存为 1，用屏障让两个提交者都就绪。
    执行：
        放行两个各购买 1 件的订单，等待两个调用结束并记录结果。
    验证：
        验证只有一笔已提交订单，另一笔报 OutOfStock，且库存为 0。
```

```python
import unittest


class CheckoutTests(unittest.TestCase):
    @unittest.skip("待接入测试存储和提交实现")
    def test_empty_order_does_not_open_transaction(self):
        ...

    @unittest.skip("待接入测试存储和提交实现")
    def test_insufficient_stock_changes_nothing(self):
        ...

    @unittest.skip("待接入测试存储和提交实现")
    def test_order_write_failure_rolls_back_stock(self):
        ...

    @unittest.skip("待接入测试存储和提交实现")
    def test_success_returns_committed_order_id(self):
        ...

    @unittest.skip("待接入支持并发的测试存储")
    def test_concurrent_orders_compete_for_last_item(self):
        ...
```
