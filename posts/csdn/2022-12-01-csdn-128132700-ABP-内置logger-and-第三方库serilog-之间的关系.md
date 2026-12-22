# ABP：内置logger and 第三方库serilog 之间的关系

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/128132700](https://blog.csdn.net/dongnihao/article/details/128132700)
- **发布时间**：2022-12-01 15:59:01
- **来源平台**：CSDN（`dongnihao`）

今天在看项目的日志记录功能，比较疑惑为什么项目中有的地方使用 **Logger< T > \_logger** 然后又在资源文件下看见日志的第三方库 **Serilog**

解答：

> ASP.NET Core Build-in Logging  
>  ASP.NET Core 提供了 Logging 的抽象接口, third party 都会依据抽象来做实现. ASP.NET Core 自己也实现了一套简单的 log, 它只能 log to console. 不能 log to file.
>
> 只能输出到控制台，但是不能输出到文件
>
> **所以绝大部分项目都会搭配一个 third party library, 比如 Serilog.**

### Serilog 的 config 不是通过 appsetting 设置的,

### 如果想用 appsetting 来管理可以另外安装一个 DLL

```cs
dotnet add package Serilog.Settings.Configuration 
```

### appsetting 里的 log config 是给 ASP.NET Core build-in log 的, Serilog 不会读取它来用.

#### 所以第0步：装Serilog

```cs
dotnet add package Serilog.AspNetCore
```

#### 第1步：新建一个文件覆写内置的log功能

![](../../assets/csdn-128132700/img-01-75ab16d7.png)

```cs
using System;
using System.IO;
using Serilog;
using Serilog.Events;

namespace UIH.RT.HRuiJin.Log
{
    public class SerilogByMySelf :  ILogger // 看吧serilog要接盘内置的log
    {
        private readonly Serilog.Core.Logger _logger;
        private const string logFilePath = "文件路径.txt";
        protected string logFileFolder = "日志文件夹的名字";
        protected string date = DateTime.Today.ToString("yyyyMMdd");

        protected virtual string LogFilePath => Path.Combine(logFolderName, date, logFilePath);

        public SerilogByMySelf()
        {
            _logger = new LoggerConfiguration()
                .MinimumLevel.Verbose()
                .MinimumLevel.Override("Microsoft", LogEventLevel.Information)
                .MinimumLevel.Override("Microsoft.EntityFrameworkCore", LogEventLevel.Warning)
                .WriteTo.Async("写你的文件路径")
                .CreateLogger();
        }

        // 接盘之后也可以加自定义操作
        public void Warning(object obj)
        {
            _logger.Warning(obj.ToString());
        }

    }
}
```

#### 第2步：go to the  program.cs 去程序的入口配置

解决答案REF：[c# - Use Serilog with Microsoft.Extensions.Logging.ILogger - Stack Overflow](https://stackoverflow.com/questions/61544047/use-serilog-with-microsoft-extensions-logging-ilogger "c# - Use Serilog with Microsoft.Extensions.Logging.ILogger - Stack Overflow")

```cs
    public class Program
    {
        public static int Main(string[] args)
        {
            SeriLog.Logger = new SerilogFucker();

        internal static IHostBuilder CreateHostBuilder(string[] args) =>
            Host.CreateDefaultBuilder(args)
                .ConfigureWebHostDefaults(webBuilder => webBuilder.UseStartup<Startup>()})
                .UseSerilog(); // 这一行最重要！！！
    }
```

> 关于内置logger的资料 ：[ASP.NET Core 源码学习之 Logging[1]:Introduction - 雨夜朦胧 - 博客园](https://www.cnblogs.com/RainingNight/p/asp-net-core-logging-introduction.html "ASP.NET Core 源码学习之 Logging[1]:Introduction - 雨夜朦胧 - 博客园")

#### 现在面临的问题：

1. 对于微服务的调用记录，存储方式如何？ 文件 or 数据库

2. 如果是文件，改代码最方便的方法是新建一个 “Api\_History” 文件，在调用proxy api时候对每一个方法手动地添加 \_logger.info( )

3. 或者适配器模式，抽象出一个适配器类 or 桥接类 or super class虚方法？

4.或者ABP的审计更合适？

2022/12/1

得，问了问TeamLeader， 方法函数内纯手打就行了。直接干就完事了
