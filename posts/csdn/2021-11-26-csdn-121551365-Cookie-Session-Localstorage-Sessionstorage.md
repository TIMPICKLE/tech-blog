# Cookie，Session，Localstorage，Sessionstorage

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/121551365](https://blog.csdn.net/dongnihao/article/details/121551365)
- **发布时间**：2021-11-26 01:40:51
- **来源平台**：CSDN（`dongnihao`）

次次面试问这些，干脆整理成文档，梳理一下。

**1. Cookie 是 存储在 浏览器端的 文本数据**

![](../../assets/csdn-121551365/img-01-99f8cbc7.png)

 服务器set-cookie之后，浏览器再请求就会附带cookie。所以网上常说，cookie在请求头里面。

![](../../assets/csdn-121551365/img-02-4fc7b0a7.png)

**2. Session**

会话，服务器 给 不同的 客户端 发放的 身份标识。

那么客户端每次发送请求，都会带上这个标识，浏览器用cookie来存session

**3. Localstorage和Sessionstorage**

**经常用，不多赘述，说说sessionstorage区别**

**sessionstorage关闭当前的窗口，存储内容就没了**

**Localstorage可以实现长期存储（非永久）**
