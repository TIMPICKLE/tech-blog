# 关于JS中 local storage的一些事情

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/120620726](https://blog.csdn.net/dongnihao/article/details/120620726)
- **发布时间**：2021-10-06 02:39:26
- **来源平台**：CSDN（`dongnihao`）

首先 local storage只能存储字符串，你可以使用

```
const xxx = JSON.stringify(yyy)
```

先转化为字符串，然后使用

```
window.LocalStorge.setItem('key':xxx)
```

window可以省略,以键值对的形式存储。最大5mb

然后你需要用的时候，记得 先拿出来，再次转化

```
const x = window.LocalStorge.getItem('key')
```

```
　　obj=JSON.parse(x);

obj可以是对象 也可以是其他东西
```

#### 

![](../../assets/csdn-120620726/img-01-706903ff.png)

## **具体使用方式如下：**

　　1.localStorage - 没有时间限制的数据存储

```
　　 var arr=[1,2,3];
　　 localStorage.setItem("temp",arr); //存入 参数： 1.调用的值 2.所要存入的数据 
　　 console.log(localStorage.getItem("temp"));//输出

　2.清空localStorage
　　localStorage.clear(); //

　3.删除键值对
　　localStorage.removeItem("arr");　　
```

```
　　注意：存入的数据只能以字符串形式存入。
```

## 什么时候local storage没有了？

在浏览器中，手动清空cookies和缓存。

## Chrome无痕浏览？

关闭无痕窗口之后，没了。
