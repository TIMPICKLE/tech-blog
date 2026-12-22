# 在vue或者react或angular中，模板表达式中的箭头函数是无效的吗？为什么无效？

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/134594945](https://blog.csdn.net/dongnihao/article/details/134594945)
- **发布时间**：2023-11-24 11:34:14
- **来源平台**：CSDN（`dongnihao`）

出现此问题的背景：

我在Angular项目中对一个标签属性绑定了一个箭头函数，编译报错。

### 在vue或者react或angular中，模板表达式中的箭头函数是无效的吗？

在 Vue、React 或 Angular 中，模板表达式中的箭头函数是无效的。

原因是，模板表达式在编译时会被转换为 JavaScript 代码，并且在运行时会通过 JavaScript 的 `eval()` 函数执行。然而，`eval()` 并不支持箭头函数语法。

在 Vue 中，您可以使用计算属性 (computed property) 来实现类似的功能。在 React 和 Angular 中，您可以使用相应框架提供的其他方式来处理此类逻辑。

### JavaScript 的 eval() 函数是什么？为什么不支持箭头函数

JavaScript 的 eval() 函数是一个内建函数，它将字符串作为参数，并将其**解析**并执行为 JavaScript 代码。eval() 函数在运行时动态地执行代码，可以对表达式、函数和对象进行求值。

尽管 eval() 函数在某些情况下非常有用，但它也存在一些安全风险。由于 eval() 可以执行任意的 JavaScript 代码，如果用户输入的数据直接传递给 eval() 函数，那么就可能会导致代码注入攻击的安全漏洞。因此，使用 eval() 函数时需要非常小心，并且避免接受用户输入的数据作为参数。

至于为什么 eval() 函数不支持箭头函数，原因是箭头函数具有自己的作用域绑定规则。箭头函数继承了**父级作用域**（即外部函数或全局作用域）的 this 值，并且无法通过 call()、apply() 或 bind() 方法来更改。而 eval() 函数在执行时会创建一个新的作用域，并且会改变其中的 this 值。这两种功能之间的冲突使得在 eval() 函数中定义箭头函数没有明确定义的行为。因此，JavaScript 设计者选择不支持在 eval() 函数中使用箭头函数，以避免潜在的混淆和错误。如果你需要在 eval() 中执行特定的函数逻辑，可以使用普通函数来替代箭头函数。

### 详细描述一下箭头函数的作用域在哪？并且给出代码例子

箭头函数在 JavaScript 中具有特定的作用域规则。它们继承自外部函数的作用域，而不是创建一个新的作用域。

下面是一个代码示例来说明箭头函数的作用域：

```typescript
function outerFunction() {
  let outerVariable = "Outer";

  // 普通函数
  function regularFunction() {
    let regularVariable = "Regular";
    console.log(outerVariable); // 输出 "Outer"
    console.log(regularVariable); // 输出 "Regular"
  }

  // 箭头函数
  const arrowFunction = () => {
    let arrowVariable = "Arrow";
    console.log(outerVariable); // 输出 "Outer"
    console.log(arrowVariable); // 输出 "Arrow"
  };

  regularFunction();
  arrowFunction();
}

outerFunction();
```

在上面的示例中，`outerFunction` 是一个包含两个内部函数的外部函数。其中，`regularFunction` 是一个普通函数，`arrowFunction` 则是一个箭头函数。

无论是普通函数还是箭头函数，它们都可以访问到外部函数的变量 `outerVariable`。这是因为它们继承了外部函数作用域的变量。所以，它们都能够访问并输出 `"Outer"`。

另外，`regularFunction` 还定义了一个局部变量 `regularVariable`，而 `arrowFunction` 则定义了一个局部变量 `arrowVariable`。这些局部变量只能在各自的函数内部访问。所以，`regularFunction` 可以输出 `"Regular"`，而 `arrowFunction` 可以输出 `"Arrow"`。

总结起来，箭头函数的作用域是继承自外部函数作用域，通过这种方式可以方便地访问外部函数的变量。
