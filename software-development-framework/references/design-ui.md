# 低代码界面语句

用 `ui` 围栏编写 HTML 风格的页面片段。HTML 标签表达区域、控件和阅读顺序，短属性表达布局与事件接线。按项目已有的组件、视觉规范和 CSS 约定生成源码骨架。Wish 草案可先确定结构，详细设计再补齐行为和验收。

## 结构与布局

可用常见的 HTML 语义标签，例如 `main`、`section`、`form`、`label`、`input`、`button`、`ul`、`li` 和 `table`。为表单控件提供标签，为状态区域写清呈现条件。

| 写法 | 映射 |
| --- | --- |
| 省略 `data-layout` 或写 `data-layout="flow"` | 使用正常文档流。 |
| `data-layout="relative"` | 生成 `position: relative`。元素保留原本在文档流中的空间，可用作绝对定位子元素的参照。 |
| `data-layout="absolute"` | 生成 `position: absolute`。在当前片段内明确给出最近的已定位参照容器。 |
| `data-top`、`data-right`、`data-bottom`、`data-left` | 对应 CSS 同名偏移。值可为 `0`、`8px`、`1rem`、`50%` 或 `-4px` 等长度。 |
| `data-stack="row"` 或 `data-stack="column"` | 生成对应方向的 Flex 容器，`data-gap="8px"` 映射为间距。 |
| `class="order-filter"` | 引用项目的现有样式或生成对应样式类。复杂的尺寸、断点和响应式调整放进项目 CSS。 |

页面主要内容优先随文档流排列。对角标、浮层等需要脱离文档流的元素使用绝对定位。验收时核对不同宽度下的遮挡、文本溢出及交互顺序。[CSS 定位规范](https://www.w3.org/TR/css-position-3/) · [HTML 表单](https://html.spec.whatwg.org/multipage/forms.html)

## JavaScript 与行为伪代码

`data-on-click="handler"`、`data-on-submit="handler"` 或 `data-on-change="handler"` 只指定事件对应的函数或方法名。其他支持的事件包括 `input`、`keydown`、`focus` 和 `blur`。沿用已有的行为伪代码编写输入处理、校验、异步流程、错误路径和状态更新。生成目标项目代码时，用项目的事件 API 将真实事件绑定到对应行为。布局块保留事件引用，把 JavaScript 函数体写到项目的行为层。表单提交是否阻止默认操作由行为设计明确。

## 示例：订单筛选

```ui
<main id="orders" data-stack="column" data-gap="12px">
    <section class="results-card" data-layout="relative">
        <form data-stack="row" data-gap="8px" data-on-submit="filter_orders">
            <label for="order-query">订单编号</label>
            <input id="order-query" name="query" type="search">
            <button type="submit">筛选</button>
        </form>
        <p id="result-count" role="status" data-layout="absolute" data-top="8px" data-right="8px">
            0 条
        </p>
        <ul id="order-results"></ul>
    </section>
</main>
```

```pseudocode
def filter_orders(event):
    调用 `event.preventDefault()`，保留当前页面。
    读取表单中的 `query` 并去掉首尾空白。
    用 `query` 筛选已经加载的订单，更新列表和结果计数。

test filter_by_order_id:
    准备：
        列表里有两笔订单，编号分别为 A01 和 A02。
    执行：
        在订单编号字段输入 A01，然后按回车提交。
    验证：
        验证结果列表只显示 A01，计数显示 1 条。
        验证页面保持在原地址。

test count_stays_inside_card:
    执行：
        将视口缩至项目支持的最小宽度。
    验证：
        验证计数仍定位在结果卡片内，且可见控件没有被遮挡。
```

## 保存与验收

`ui` 围栏参与现有的独立语法审查。检查器覆盖标签闭合、重复 ID、定位参照、偏移和事件引用的格式。可以用 `check_design_syntax.py --format ui` 单独调试片段。实际事件是否绑定到相应的行为、样式是否生效，以及键盘与窄屏操作，按目标项目的构建与界面验收确认。[保存前检查](planning.md#保存前语法合规检查)
