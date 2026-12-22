# 手动实现Angular中的Currency Pipe

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/130289400](https://blog.csdn.net/dongnihao/article/details/130289400)
- **发布时间**：2023-04-21 15:15:54
- **来源平台**：CSDN（`dongnihao`）

创建一个新的Angular管道类并导入Pipe和PipeTransform接口。然后，使用@Pipe装饰器来定义管道名称和元数据。例如，下面的代码定义了名为currencyFormat的管道：

```typescript
import { Pipe, PipeTransform } from '@angular/core';

@Pipe({
  name: 'currencyFormat'
})
export class CurrencyFormatPipe implements PipeTransform {
// implementation here
}
```

确定如何传递输入值到管道中。Currency Pipe需要两个参数：货币符号和小数位数。您可以让管道接受这两个参数，也可以将它们硬编码在管道中。

在管道的transform()方法中实现转换逻辑。该方法接收一个值作为输入，并返回相应的格式化字符串。例如，以下代码显示了将数字转换为以美元($)为货币符号的货币格式的示例：

transform方法接受1+n个参数，第一个是pipe要处理的值，剩余为自定义的传入参数

```typescript
import { Pipe, PipeTransform } from '@angular/core';

@Pipe({
  name: 'currencyFormat'
})
export class CurrencyFormatPipe implements PipeTransform {
  transform(value: number, currencySymbol: string = '$', decimalLength: number = 2): string {
    let formattedValue = value.toFixed(decimalLength).replace(/(\d)(?=(\d{3})+(?!\d))/g, '$1,'); // add commas to separate thousands
    return `${currencySymbol}${formattedValue}`; // add currency symbol
  }
}
```

在上面的代码中，使用了toFixed()方法将数字转换为指定小数位数的字符串，然后使用正则表达式添加千位分隔符，最后添加货币符号。

在模板中使用自定义管道。在需要格式化数字的地方，使用管道运算符（|）和管道名称来调用自定义管道。例如：

```html
<p>{{ totalAmount | currencyFormat : 'EUR' : 0 }}</p>
```
