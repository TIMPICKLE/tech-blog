# ABP recall：ABP modularization

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/131504362](https://blog.csdn.net/dongnihao/article/details/131504362)
- **发布时间**：2023-07-02 20:35:22
- **来源平台**：CSDN（`dongnihao`）

为什么recall，因为之前有个task涉及到项目的配置问题，完全不知道配置文件到底在干什么，重新结合 ABP的模块化理解一下。

之前对模块化的理解：[结合ABP VNext来理解DDD\_abp.vnext和abp哪个生产ddd\_董厂长的博客-CSDN博客](https://blog.csdn.net/dongnihao/article/details/123105225?ops_request_misc=%257B%2522request%255Fid%2522%253A%2522168829783016800185812719%2522%252C%2522scm%2522%253A%252220140713.130102334.pc%255Fblog.%2522%257D&request_id=168829783016800185812719&biz_id=0&utm_medium=distribute.pc_search_result.none-task-blog-2~blog~first_rank_ecpm_v1~rank_v31_ecpm-4-123105225-null-null.268%5Ev1%5Ekoosearch&utm_term=%E6%A8%A1%E5%9D%97%E5%8C%96&spm=1018.2226.3001.4450 "结合ABP VNext来理解DDD_abp.vnext和abp哪个生产ddd_董厂长的博客-CSDN博客")

再深入一些：为了柔性部署（**包括独立部署，也可集成部署**）

- 原子封装，高度内聚——从设计原则看职责相对单一独立
- 功能独立，职责单一——从设计原则看摆脱了耦合的风险
- 随意组合，按需装配——从扩展来看十分灵活，容易维护
- **独立开发，独立部署——从任务分解来看，分工非常容易**
- 面向接口，遵循约定——从框架设计来看，功底深厚
- 极少修改，能力复用——从业务角度看，极大提高开发效率

 最能体会的应该是独立开发独立部署。

code example：

> ABP项目中的`program.cs`文件是一个C#控制台应用程序的入口点。它包含一个静态的`Main`方法，该方法是应用程序的起始点。在ABP框架中，`program.cs`文件通常用于启动Web应用程序或后台服务。它可以配置应用程序的**依赖注入容器**、**日志记录**、**数据库上下文等**，**并启动应用程序的主机**。通过编辑`program.cs`文件，可以自定义应用程序的启动过程和配置。![](../../assets/csdn-131504362/img-01-a90586f3.png)

随着项目的增长，配置文件下可能会增加很多配置

![](../../assets/csdn-131504362/img-02-65776133.png)

 第一种想法，把相关的一系列配置抽象为静态方法，例如将所有swagger相关配置放到一个静态方法里面，想用的时候就调用。

![](../../assets/csdn-131504362/img-03-ba12e7ff.png)

缺点：需要注意 A配置可能在B配置之后，需要关注配置顺序。

进一步，抽成一个类库。项目A需要就引用绿色类库，项目B需要也可以引用绿色类库的方法。

缺点没变：需要关注配置顺序。

![](../../assets/csdn-131504362/img-04-f5de9901.png)

 ABP的做法：

![](../../assets/csdn-131504362/img-05-89285b24.png)

![](../../assets/csdn-131504362/img-06-900126d1.png)

![](../../assets/csdn-131504362/img-07-000c3989.png)

 这两个方法和之前的静态方法的改造是一样的道理。给了两个拓展方法

把之前的demo改成拓展方法的形式，看上去就像ABP的progrma.cs：

![](../../assets/csdn-131504362/img-08-ec3ef9b4.png)

简单理解是：接管了这个builder

再改造一下之前的demo：

![](../../assets/csdn-131504362/img-09-c9c5bdc9.png)

![](../../assets/csdn-131504362/img-10-0b41a143.png)
