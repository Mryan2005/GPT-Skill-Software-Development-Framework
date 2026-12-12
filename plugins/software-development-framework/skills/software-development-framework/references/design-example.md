# 提交订单的伪代码、源码骨架与验收

设计小节 `checkout.submit` 定位到调用订单存储的服务方法。存储事务负责原子地验证并扣减库存，随后写入订单。失败时回滚两项变更。两个请求竞争最后一件商品时，恰有一个可以提交。

## 设计伪代码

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

## Python 源码骨架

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

## 验收与测试骨架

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
