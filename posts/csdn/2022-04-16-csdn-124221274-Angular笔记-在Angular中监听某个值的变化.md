# Angular笔记：在Angular中监听某个值的变化

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/124221274](https://blog.csdn.net/dongnihao/article/details/124221274)
- **发布时间**：2022-04-16 21:51:28
- **来源平台**：CSDN（`dongnihao`）

### 使用getter

在 `Angular` 中可以用 `getter` 来监听某个值的变化，类似于 `Vue` 中的 `watch`

```typescript
import { Component } from '@angular/core';
@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.css']
})
export class AppComponent {

  _inputVal;

  set inputVal(val) {
    this._inputVal = val;
    this.inputChange();
  };

  get inputVal() {
    return this._inputVal;
  }

  inputChange(val) {
    console.log(val);
  }
}
```
