# 建议使用includes()代替indexOf()

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/125487353](https://blog.csdn.net/dongnihao/article/details/125487353)
- **发布时间**：2022-06-27 17:02:35
- **来源平台**：CSDN（`dongnihao`）

之前写代码有这样一段逻辑：“判断返回的数组没用null值”

于是乎：

```typescript
if (this.imageStringArray.indexOf(null) != -1) {
    this.msgAboutThirdPartReports.warning('fuck');
    return;
    }
```

需要判断数字，很反人类。

然后就去翻ES6标准入门，**数组实例的 includes( )**

> `includes()` 方法用来判断一个数组是否包含一个指定的值，根据情况，如果包含则返回 `true`，否则返回 `false`。

布尔值就直观多了。这是es7(JavaScript高级程序设计 v4 p.152)才引入的，主要目的是解决indexOf的一些缺点。

1. 语义化问题，其返回值需要和 -1 比较，第一次使用无法直观理解

2. 内部使用严格运算符 即 三等 === ，会导致对**NaN**的误判

```typescript
[NaN].indexOf(NaN)
// 返回值 -1

[NaN].includes(NaN)
// 返回值 true
```

引发的思考：

> 来自阮一峰《ES6标准入门》教程的提醒
>
> Map和Set数据结构有一个**has**方法，需要注意与includes 区分
>
> 1. Map的has用于查找键名
>
> 2. Set的has用于查找值
