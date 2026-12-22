# observableCollection＜T＞在MAUI中如何使用

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/130836738](https://blog.csdn.net/dongnihao/article/details/130836738)
- **发布时间**：2023-05-23 22:26:21
- **来源平台**：CSDN（`dongnihao`）

此问题出现的原因：之前看资料，viewmodel中还需要写事件通知view更新，感觉这个很麻烦，后来看到observableCollection<T>可以方便的进行事件通知到控件。

定义：

> `ObservableCollection<T>` 是一个 .NET Framework 中的类，它实现了 `INotifyCollectionChanged` 接口，用于在集合发生更改时通知绑定到该集合的控件。它继承自 `Collection<T>` 类，因此它也具有 `IList<T>` 和 `ICollection<T>` 接口的功能。
>
> 简单来说，`ObservableCollection<T>` 是一个可观察的集合类，它可以在集合中添加、删除或更改元素时通知绑定到该集合的控件进行更新。这使得在 WPF、Windows Forms 和 ASP.NET 等应用程序中，可以轻松地实现数据绑定和 UI 更新。

在 MAUI 中，可以使用 `ObservableCollection<T>` 类来实现数据绑定和 UI 更新。以下是使用 `ObservableCollection<T>` 的步骤：

首先，需要在代码文件的命名空间中添加 `System.Collections.ObjectModel` 命名空间的引用，以便使用 `ObservableCollection<T>` 类。

```cs
using System.Collections.ObjectModel;
```

可以创建一个 `ObservableCollection<T>` 对象，并将其用作数据源。例如，假设有一个 `Person` 类，其中包含 `Name` 和 `Age` 属性，可以创建一个 `ObservableCollection<Person>` 对象来存储多个 `Person` 对象。

```cs
ObservableCollection<Person> people = new ObservableCollection<Person>();
```

接下来，可以将 `ObservableCollection<T>` 对象绑定到 UI 控件上，例如 `ListView` 控件。在 MAUI 中，可以使用 `ItemsSource` 属性将 `ObservableCollection<T>` 对象绑定到 `ListView` 控件上。

```xml
<ListView ItemsSource="{Binding people}">
    <ListView.ItemTemplate>
        <DataTemplate>
            <TextCell Text="{Binding Name}" Detail="{Binding Age}" />
        </DataTemplate>
    </ListView.ItemTemplate>
</ListView>
```

最后，可以通过添加、删除或更改 `ObservableCollection<T>` 对象中的元素来触发 UI 更新。例如，可以使用 `Add` 方法向 `ObservableCollection<T>` 对象中添加新的 `Person` 对象。

```cs
people.Add(new Person { Name = "John", Age = 30 });
```

当添加新的 `Person` 对象时，`ListView` 控件将自动更新以显示新的数据。

这是一个基本的示例，说明了如何在 MAUI 中使用 `ObservableCollection<T>` 实现数据绑定和 UI 更新。当然，实际应用中可能涉及到更复杂的数据绑定和 UI 更新操作，但是基本的原理是相同的。
