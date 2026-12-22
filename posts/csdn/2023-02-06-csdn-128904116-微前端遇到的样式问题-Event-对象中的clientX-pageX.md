# 微前端遇到的样式问题：Event 对象中的clientX, pageX

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/128904116](https://blog.csdn.net/dongnihao/article/details/128904116)
- **发布时间**：2023-02-06 16:37:19
- **来源平台**：CSDN（`dongnihao`）

问题描述：本地环境调试时候获取鼠标的坐标位置，生产环境使用微前端，分别在顶部和左部添加了导航（相当于两个div），导致线上环境的鼠标坐标获取错误，多出来的距离是导航的宽高。

看图理解其用法:

![](../../assets/csdn-128904116/img-01-af0af5d1.jpg)

![](../../assets/csdn-128904116/img-02-084188f5.jpg)

![](../../assets/csdn-128904116/img-03-6bf86356.jpg)

 暂时尚未解决微前端的中的此类问题，此博客待补充
