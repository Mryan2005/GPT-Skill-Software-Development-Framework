# 测试与验收伪代码

详细设计用同一套伪代码同时描述功能和验收。每个验收用例有稳定的标识，关联设计小节，并能映射到目标项目中的测试。用例支持 Python 风格语句、直接写入的自然语言、SQL 与信号量操作。

| 写法 | 用途 |
| --- | --- |
| `test <标识>:` 或 `测试 <标识>：` | 声明一个顶层验收用例，每个设计稿中名称唯一。 |
| `given:` 或 `准备：` | 可选。准备输入、固定时钟、测试数据或受控依赖。 |
| `when:` 或 `执行：` | 必填。按顺序写出触发被测行为的步骤。 |
| `then:` 或 `验证：` | 必填。用 `assert <表达式>` 或「验证 <可判定结果>」写出至少一项断言。 |

三个阶段按准备、执行、验证排序。异常案例写明要捕获的异常和异常后的状态。并发案例用事件或屏障控制可观察顺序，断言进入顺序、最大同时进入数或最终数据状态。涉及数据库时，明确数据隔离、关联记录的初态和操作后的结果。

用执行结果或实际状态写出可触发失败的断言。`验证` 后只有一段反引号包住的表达式时，按 `assert` 检查，例如 `` 验证 `count == 4` ``。中文描述也可直接写成「验证候选总数为四」。检查会定位只有恒真断言或缺少可达动作、断言的用例，包括能静态确认的同块前向 `goto` 跳过。条件失败分支中可以用 `assert False`，例如 `if count != 4:` 下的失败断言。

## 示例

下面的 `test` 块可以和实现伪代码放在同一个设计小节里。业务行为和验收步骤可以用中文与 Python 风格语句混写。

```pseudocode
test order_write_failure_rolls_back:
    准备：
        订单存储中有 1 件库存，将写订单操作配置为抛出 OrderWriteFailed。
    执行：
        调用 `checkout.submit(request)`，捕获 `OrderWriteFailed`。
    验证：
        验证 `error_type is OrderWriteFailed`。
        验证库存仍为 1，订单表为空。

test successful_order_returns_id:
    given:
        fixture = prepare_order_with_available_stock()
    when:
        order_id = fixture.checkout.submit(fixture.request)
    then:
        assert fixture.store.load(order_id) is not None
        验证库存减去请求数量。
```

## 生成与运行

- 详细 `/design` 或用户明确要求一并设计的 `/wish` 为每个用例生成同标识的目标语言测试骨架。已经有可用实现和测试夹具时可以生成可运行的测试。待补齐的依赖、断言或行为使用项目可见的待实施标记。
- `/design review` 核对测试覆盖了成功、拒绝和相关失败路径。源码测试中的准备、动作、断言应能回指同标识的伪代码。
- `/dev` 补齐骨架并通过项目现有测试入口运行。记录对应的用例标识、命令和结果，待实施和跳过项单独标明。
- 用 `python3 <skill-dir>/scripts/check_design_syntax.py --require-tests <设计文件.md>` 验证保存前结构。该检查验证用例的语法与阶段，实际验收以项目运行的测试结果为依据。

## 保留已批准的可执行验收

已有可运行的测试或夹具时，可把其完整文本放入逻辑候审包的 `artifacts`，再用 `acceptance_sources` 将项目相对路径映射到对应的原型标识，例如 `{"tests/test_orders.py":"orders-acceptance.py"}`。设计审查时一并检查用例、源码和对应关系。只需保留已批准的文件，带待实现标记的测试骨架仍由开发代理补齐。

开发代理按获批文本运行这些测试。Framework 在运行前核对文件内容，运行后核对同一份快照。验收仍沿用项目测试入口和用例映射。若需求确实改变了验收标准，更新设计与测试并重新评审交接。
