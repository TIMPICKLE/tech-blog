# 《重构》：移除中间人（Remove Middle Man）/ 偶尔有用的迪米特建议

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/130132122](https://blog.csdn.net/dongnihao/article/details/130132122)
- **发布时间**：2023-04-13 15:45:32
- **来源平台**：CSDN（`dongnihao`）

首先明确，Remove middle man 和 hide delegate 这两种重构技巧并不是对立面。

> 隐藏委托关系和移除中间人这两种重构技巧并不是相对立的，它们可以互相结合使用。
>
> 在某些情况下，使用隐藏委托关系能够将**复杂度封装在一个类中**，并提供一个更加简单的接口给客户端，从而降低耦合性。
>
> 但是，在某些复杂的对象之间如果存在多层嵌套的情况，使用隐藏委托关系可能会导致代码的可读性变差，因为需要在多个类之间进行上下文切换，看起来会比较繁琐。这时候，就可以考虑使用移除中间人来减少嵌套关系、简化调用链。

隐藏委托关系（Hide Delegate）和移除中间人（Remove Middle Man）这两个重构技巧有相似之处，都是为了降低代码的耦合性。但是它们侧重的点不同。

**隐藏委托关系指的是在一个对象中封装其所使用的另一个对象，并提供一个简单的接口来访问该对象的方法，从而隐藏掉客户端与被委托对象之间的直接关系，以达到降低耦合度的目的。**

而移除中间人则是指减少客户端代码对于**多层嵌套结构中的中间对象的依赖关系，通过直接访问最终的对象，将中间对象从调用链中移除**，从而达到简化代码、提高可读性和可维护性的目的。

举个例子：

假设我们有一个订单类 Order 中含有顾客 Customer 对象，在顾客类中又嵌套了 Address 类，现在需要获取订单中顾客的地址信息。如果使用隐藏委托关系技巧，则可能会在 Customer 类中添加一个 getAddress() 方法，然后在 Order 类中直接使用 customer.getAddress() 方法来获取顾客的地址信息，这样可以隐藏掉 Order 类与 Address 类之间的直接关系。

如果使用移除中间人的技巧，可能会直接在 Order 类中通过 customer.address 来获取顾客地址信息，这样就不必在 Customer 类中添加额外的方法。

因此，这两个重构技巧可以结合使用，但是根据具体场景和代码结构的不同，需要选择合适的技巧来达到降低代码耦合度的目的。

JS代码举例子：

```javascript
class Department {
  constructor(manager) {
    this.manager = manager;
  }

  getManager() {
    return this.manager;
  }
}

class Manager {
  constructor(name) {
    this.name = name;
  }

  getName() {
    return this.name;
  }

  getDepartmentName() {
    return this.department.getName();
  }
}

class Employee {
  constructor(name, manager) {
    this.name = name;
    this.manager = manager;
  }

  getName() {
    return this.name;
  }

  getManager() {
    return this.manager;
  }

  getManagerName() {
    return this.manager.getName();
  }

  getManagerDepartmentName() {
    return this.manager.getDepartmentName();
  }
}
```

在这个示例中，我们可以看到 `Manager` 类扮演了一个“中间人”的角色，它将 `Employee` 对象委托给 `Department` 对象来获取部门名称。

使用移除中间人重构后，代码如下所示：

```typescript
class Department {
  constructor(name) {
    this.name = name;
  }

  getName() {
    return this.name;
  }
}

class Employee {
  constructor(name, department) {
    this.name = name;
    this.department = department;
  }

  getName() {
    return this.name;
  }

  getDepartmentName() {
    return this.department.getName();
  }
}
```

在这个示例中，我们已经成功移除了 `Manager` 类，将 `Employee` 和 `Department` 直接联系起来。这样可以减少代码的复杂性和不必要的耦合性，从而提高代码的可读性和可维护性。

注：暂时工作中还没见过这种耦合性代码，也有可能是我没有注意到。。
