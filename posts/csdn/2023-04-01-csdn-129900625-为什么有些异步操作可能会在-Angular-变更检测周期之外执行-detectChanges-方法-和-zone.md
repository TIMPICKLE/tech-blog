# 为什么有些异步操作可能会在 Angular 变更检测周期之外执行？detectChanges()方法 和 zone.run()区别？

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/129900625](https://blog.csdn.net/dongnihao/article/details/129900625)
- **发布时间**：2023-04-01 18:04:35
- **来源平台**：CSDN（`dongnihao`）

基于zone.run()引发的思考？

为什么有些异步操作angular的更新策略能检测到，但是有些就无法检测？

无所diao谓，chatGPT会告诉我答案。LOL

### **为什么有些异步操作可能会在 Angular 变更检测周期之外执行？**

> 在 Angular 应用程序中，当某些事件触发时（例如用户输入或 HTTP 请求完成），Angular 变更检测器会检测应用程序中的数据变化，并更新视图。这个过程是自动进行的，我们不需要手动干预。
>
> 但是，有些异步操作（例如定时器、XHR 请求和 WebSockets）可能会在 Angular 变更检测周期之外执行。这是因为这些操作是由浏览器或其他 JavaScript 库控制的，并不受 Angular 的控制。
>
> 当这些异步操作执行时，它们可能会修改应用程序中的数据状态，但是由于 Angular 变更检测器不知道这些变化，因此它不会更新视图。这可能导致应用程序的数据状态和视图状态不一致，从而导致应用程序的性能和稳定性问题。

### **那么Angular的变更检测器是如何检测的？**

> Angular 的变更检测器是通过比较应用程序中的旧数据和新数据来检测数据变化的。当 Angular 应用程序中的某个事件触发时，例如用户输入或异步操作完成，Angular 会触发变更检测器来检测应用程序中的数据变化。
>
> Angular 的变更检测器会遍历整个组件树，检查每个组件的数据模型是否发生了变化。如果发现数据模型发生了变化，Angular 就会更新相应的视图。这个过程是自动进行的，我们不需要手动干预。
>
> 在 Angular 应用程序中，我们可以通过使用 `ChangeDetectorRef` 类手动触发变更检测器，以确保应用程序的数据状态和视图状态一致。但是，建议在必要时才使用 `ChangeDetectorRef` 类手动触发变更检测器，因为这可能会影响应用程序的性能。

### **ChangeDetectorRef 类手动触发变更检测器的例子有吗（angular 8 版本以上）**

> 在 Angular 8 及以上版本中，可以通过 `ChangeDetectorRef` 类手动触发变更检测器。以下是一个简单的示例：
>
> ```typescript
> import { Component, ChangeDetectorRef } from '@angular/core';
>
> @Component({
>   selector: 'app-my-component',
>   template: `
>     <div>{{ message }}</div>
>     <button (click)="updateMessage()">Update Message</button>
>   `
> })
> export class MyComponent {
>   message = 'Hello, World!';
>
>   constructor(private cdr: ChangeDetectorRef) {}
>
>   updateMessage() {
>     this.message = 'Hello, Angular!';
>     this.cdr.detectChanges(); // 手动触发变更检测器
>   }
> }
> ```
>
> 在上面的示例中，我们定义了一个 `MyComponent` 组件，它包含一个消息和一个按钮。当点击按钮时，我们会更新消息，并手动触发变更检测器来更新视图。
>
> 在 `updateMessage()` 方法中，我们首先更新了 `message` 变量的值。然后，我们调用了 `ChangeDetectorRef` 的 `detectChanges()` 方法来手动触发变更检测器。这将使 Angular 检测到数据变化，并更新视图以反映这些变化。

### **ChangeDetectorRef 的 detectChanges()方法 和 zone.run()都是更新数据？他们有什么区别？**

> `ChangeDetectorRef` 的 `detectChanges()` 方法和 `NgZone` 的 `run()` 方法都可以更新应用程序中的数据，但它们的作用不同。
>
> `detectChanges()` 方法是用于手动触发 Angular 的变更检测器，以检查应用程序中的数据变化并更新视图。这个方法会立即执行变更检测器，并更新视图以反映数据的变化。`detectChanges()` 方法通常用于在异步操作完成后更新视图，或在某些情况下手动更新视图。
>
> `run()` 方法是用于管理 JavaScript 执行上下文，并确保异步操作在 Angular 变更检测周期之外执行。这个方法通常用于处理与 Angular 无关的异步操作，例如定时器或 WebSockets。`run()` 方法允许你在异步操作完成后通知 Angular 执行了这个操作，并触发变更检测器以更新视图。
>
> 因此，`detectChanges()` 方法和 `run()` 方法都可以更新应用程序中的数据，但它们的作用不同。`detectChanges()` 方法用于手动触发变更检测器以更新视图，而 `run()` 方法用于确保异步操作在正确的时间执行，并通知 Angular 执行了这个操作。
