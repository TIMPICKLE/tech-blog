# ABP: 重新理解一下RabbitMQ，了解一下ABP中如何使用第三方事件总线

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/126881756](https://blog.csdn.net/dongnihao/article/details/126881756)
- **发布时间**：2022-09-15 23:51:45
- **来源平台**：CSDN（`dongnihao`）

### 2022/10/21 更新

### 前提概念：**消息队列**（英语：Message queue）是一种进程间通信或同一进程的不同线程间的**通信方式**，软件的贮列用来处理一系列的输入，通常是来自用户。

想一想，自己写的接口是不是async的？多线程的？简单来说，发个eventbus就要用到消息队列。

### 

### 首先得了解两个概念：

#### 1.领域事件

为服务内发生的事情，比如打个日志给自己看看

#### 2.集成事件

微服务之间发生的事情，比如A服务打了个日志给B服务看看 📖

（有一说一还是要理解了本质再去看待事物，之前对这些东西理解太浅显了）

当我们面临集成事件的时候，就需要一个第三方的消息服务来给我们当个跑腿的。

so：

称之为事件总线，是不是很熟悉，和ABP 的EventBus一个作用，代理 分发。或者更简单的理解，就是RXJS的subject 😊

> 1、集成事件是服务器间的通信，所以必须借助于第三方服务器作为事件总线。常用的消息中间件有Redis、**RabbitMQ**、Kafka、ActiveMQ等。
>
> 2、RabbitMQ的基本概念：
>
> 1）信道（Channel）：信道是消息的生产者、消费者和服务器进行通信的虚拟连接。TCP连接的建立是非常消耗资源的，所以RabbitMQ在TCP连接的基础上构建了虚拟的信道。我们尽量重复使用TCP连接，而信道则是可以用完了就关闭。
>
> 2）队列（Queue）：用来进行消息收发的地方，生产者把消息放到队列中，消费者从队列中获取数据。
>
> 3）交换机（exchange）：把消息路由到一个或者多个队列中。

**RabbitMQ的routing模式** 

![](../../assets/csdn-126881756/img-01-47fa74aa.png)

生产者把消息发布到交换机中，消息携带一个routingKey属性，交换机会根据routingKey的值把消息发送到一个或者多个队列；消费者会从队列中获取消息；交换机和队列都位于RabbitMQ服务器内部。优点：即使消费者不在线，消费者相关的消息也会被保存到队列中，当消费者上线之后，消费者就可以获取到离线期间错过的消息。

红色部分很容易理解，实际公司项目中经常遇见其他微服务掉链子的情况，等重新上线了，消息不能丢失，等事件总线继续推送过来就好了。

### 落地到ABP

1、安装RabbitMQ服务器。

2、分别创建发送消息的项目和接收消息的控制台项目，这两个项目都安装NuGet包RabbitMQ.Client。

首先 **发送者**

```cs
var factory = new ConnectionFactory();
factory.HostName = "127.0.0.1";//RabbitMQ服务器地址
factory.DispatchConsumersAsync = true;// 设置异步发消息
string exchangeName = "exchange1";//交换机的名字
string eventName = "myEvent";// routingKey的值
using var conn = factory.CreateConnection();
while(true)
{
    string msg = DateTime.Now.TimeOfDay.ToString();//待发送消息
    using (var channel = conn.CreateModel())//创建信道
    {
        var properties = channel.CreateBasicProperties();
        properties.DeliveryMode = 2; 
        channel.ExchangeDeclare(exchange: exchangeName, type: "direct");//声明交换机
        byte[] body = Encoding.UTF8.GetBytes(msg);
        channel.BasicPublish(exchange: exchangeName,routingKey: eventName,
            mandatory: true,basicProperties: properties,body: body);//发布消息        
    }
    Console.WriteLine("发布了消息:" + msg);
    Thread.Sleep(1000);
```

然后 **消费者**

```cs
var factory = new ConnectionFactory();
factory.HostName = "127.0.0.1";
factory.DispatchConsumersAsync = true;
string exchangeName = "exchange1";
string eventName = "myEvent";
using var conn = factory.CreateConnection();
using var channel = conn.CreateModel();
string queueName = "queue1";
channel.ExchangeDeclare(exchange: exchangeName,type: "direct");
channel.QueueDeclare(queue: queueName,durable: true,
        exclusive: false,autoDelete: false,arguments: null);
channel.QueueBind(queue: queueName,
    exchange: exchangeName,routingKey: eventName);
```

```cs
var consumer = new AsyncEventingBasicConsumer(channel);
consumer.Received += Consumer_Received;
channel.BasicConsume(queue: queueName, autoAck: false,consumer: consumer);
Console.ReadLine();
async Task Consumer_Received(object sender, BasicDeliverEventArgs args)
{
    try
    {
        var bytes = args.Body.ToArray();
        string msg = Encoding.UTF8.GetString(bytes);
        Console.WriteLine(DateTime.Now + "收到了消息" + msg);
        channel.BasicAck(args.DeliveryTag, multiple: false);
        await Task.Delay(800);
    }
    catch (Exception ex)
    {
        channel.BasicReject(args.DeliveryTag, true);//失败重发
        Console.WriteLine("处理收到的消息出错"+ex);
    }
}
```
