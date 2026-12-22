# ABP学习笔记：关于C#的投影 Projection

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/125269075](https://blog.csdn.net/dongnihao/article/details/125269075)
- **发布时间**：2022-06-13 22:51:22
- **来源平台**：CSDN（`dongnihao`）

最近在看LINQ查询，发现很多有意思的操作。看教程的时候发现投影这个概念，emmm完全没概念了。赶紧找资料看一下。

> C# 中的投影  
> LINQ 集成查询中有两个支持投影的扩展方法，分别为: Select 和 SelectMany 操作，可以用它们投影单个或者多个属性，或者投影查询的结果集到一个新的匿名类型中，还可以在投影的过程中执行: 再计算，过滤，或者其他一些必要的操作。

奥，学WinForm时候没用过这个，怪不得好陌生。其实看完之后，我觉得理解为**形象化**可能更容易理解。

一个原有对象，重塑为一个指定的对象。一个对象形象化为一个指定的对象。

![](../../assets/csdn-125269075/img-01-001f0a32.png)

Select 投影  
为了演示目的，我先构造一个 Author 类，代码如下：

```cs
public class Author
{
 public int Id { get; set; }
 public string FirstName { get; set; }
 public string LastName { get; set; }
 public string Address { get; set; }
 public Author(int id, string firstName,
 string lastName, string address)
 {
  this.Id = id;
  this.FirstName = firstName;
  this.LastName = lastName;
  this.Address = address;
 }
}
```

下面的代码展示了如何使用 Select 操作去查询数据。

```cs
static void Main(string[] args)
 {
  var authors = new List<Author>
      {
       new Author(1, "Joydip","Kanjilal", "Hyderabad, INDIA"),
       new Author(2, "Anand","Naraswamy", "Cochin, INDIA"),
       new Author(3, "Steve","Smith", "Ohio, USA"),
       new Author(4, "Uday","Denduluri", "London, UK")
      };
 
  foreach (var name in authors.Select(e => e.FirstName))
  {
   Console.WriteLine(name);
  }
 
  Console.ReadLine();
 }
```

![在这里插入图片描述](../../assets/csdn-125269075/img-02-40355eaf.png)

从上图中可以看到，所有作者的名字都展示到控制台了。

投影到 匿名类型  
你可以从一个数据源中投影多个属性，也可以将查询结果投影到匿名类型中，下面的代码片段展示了如何将多个属性投影到 匿名类型 中。

```cs
static void Main(string[] args)
  {
   var authors = new List<Author>
       {
        new Author(1, "Joydip","Kanjilal", "Hyderabad, INDIA"),
        new Author(2, "Anand","Naraswamy", "Cochin, INDIA"),
        new Author(3, "Steve","Smith", "Ohio, USA"),
        new Author(4, "Uday","Denduluri", "London, UK")
       };
 
   var data = authors.Select(e => new { e.FirstName, e.LastName });
 
   foreach (var item in data)
   {
    Console.WriteLine($"{item.FirstName}, {item.LastName}");
   }
 
   Console.ReadLine();
  }
```

![在这里插入图片描述](../../assets/csdn-125269075/img-03-4283b524.png)

使用 SelectMany 投影  
可以使用 SelectMany 从实现 IEnumerable 接口的集合中查询数据，还有一个，如果你想从多个集合中查询数据，可以使用 SelectMany 将多个集合扁平化到一个 集合，为了演示，接下来在 Author 类中新增一个 Subject 属性，这个集合中包含了当前作者出版书籍的列表，如下代码所示：

```cs
public class Author
 {
  public int Id { get; set; }
  public string FirstName { get; set; }
  public string LastName { get; set; }
  public string Address { get; set; }
  public List<string> Subjects { get; set; }
  public Author(int id, string firstName, string lastName,
 
  string address, List<string> subjects)
  {
   this.Id = id;
   this.FirstName = firstName;
   this.LastName = lastName;
   this.Address = address;
   this.Subjects = subjects;
  }
 }
```

接下来可以用下面的代码获取所有作者出版的书的合集。

```cs
static void Main(string[] args)
  {
   var authors = new List<Author>
       {
        new Author(1, "Joydip","Kanjilal", "Hyderabad, INDIA",new List<string>{"C#", "F#"} ),
        new Author(2, "Anand","Naraswamy", "Cochin, INDIA", new List<string>{"C#", "VB.NET"}),
        new Author(3, "Steve","Smith", "Ohio, USA", new List<string>{"C#", "C++"}),
        new Author(4, "Uday","Denduluri", "London, UK", new List<string>{"C#", "VB.NET"}),
        new Author(5, "Jane","Barlow", "London, UK", new List<string>{"C#", "C++"})
       };
 
   var data = authors.SelectMany(a => a.Subjects).Distinct();
 
   foreach (var subject in data)
   {
    Console.WriteLine(subject);
   }
 
   Console.ReadLine();
  }
```

![在这里插入图片描述](../../assets/csdn-125269075/img-04-6e490e0d.png)

使用 Where 过滤结果集  
可以用 Where 操作符去过滤 SelectMany 产生的结果集，下面的代码片段展示了满足以 J 开头的名字 并且地址包含 UK 的所有作者，并且展示这些作者的 FirstName 和 Subject 的合集，代码如下：

```
var data = authors.Where(a => a.Address.IndexOf("UK") >= 0)
        .SelectMany(a => a.Subjects, (a, Subject) => new { a.FirstName, Subject })
        .Where(n => n.FirstName.StartsWith("J"));
   foreach (var author in data)
   {
    Console.WriteLine(author);
   }
```

当执行完上面的代码后，可以看到如下的截图：

![在这里插入图片描述](../../assets/csdn-125269075/img-05-0ad25e63.png)

**投影 在 EFCore 中被大量使用**
