# chatGPT测试：angular 8以上，word转pdf的组件生成

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/129759094](https://blog.csdn.net/dongnihao/article/details/129759094)
- **发布时间**：2023-03-24 21:37:40
- **来源平台**：CSDN（`dongnihao`）

User:帮我写一个angular 8以上，word转pdf的组件

assistant: 好的，下面是一个示例 Angular 8+ 组件，使用`docx-to-pdf`库将Word文档转换为PDF格式。

首先，你需要安装以下两个库：

1. `docx-to-pdf`: 用于将 Word 文档转换为 PDF 格式。  
2. `file-saver`: 用于将转换后的 PDF 文件保存到本地。

你可以使用以下命令来安装这两个库：

````
```
npm install docx-to-pdf file-saver
```
````

接下来，创建一个 angular 组件（例子中命名为 `WordToPdfComponent`），并按照以下步骤获取 Word 文件并将其转换为 PDF：

1. 创建模板文件 `word-to-pdf.component.html` ：

````html
```
<div>
  <input type="file" (change)="onFileSelected($event)">
  <button (click)="convertToPdf()">Convert to PDF</button>
</div>
```
````

这里使用一个文件选择器，用于选择需要转换的 Word 文件，并提供一个按钮 `Convert to PDF`。

2. 创建 TypeScript 文件 `word-to-pdf.component.ts` ：

```typescript
import { Component, OnInit } from '@angular/core';
import * as docxToPdf from 'docx-to-pdf';
import * as FileSaver from 'file-saver';

@Component({
  selector: 'app-word-to-pdf',
  templateUrl: './word-to-pdf.component.html',
  styleUrls: ['./word-to-pdf.component.css']
})
export class WordToPdfComponent implements OnInit {
  selectedFile!: File;
  constructor() { }

  ngOnInit(): void {
  }

  onFileSelected(event: any) {
    this.selectedFile = event.target.files[0];
  }

  convertToPdf() {
    docxToPdf(this.selectedFile).then((pdfData: any) => {
      const blob = new Blob([pdfData], { type: 'application/pdf' });
      FileSaver.saveAs(blob, 'convertedPDF.pdf');
    });
  }
}
```

这个组件使用 `docx-to-pdf` 库将 Word 文档转换为 PDF 格式，并使用 `file-saver` 库将生成的 PDF 文件下载到浏览器中。

在组件中，我们定义了一个属性 `selectedFile`，用户可以使用文件选择器选择要转换的 Word 文档。`onFileSelected` 方法会在用户选择文件后将其保存在 `selectedFile` 属性中。`convertToPdf` 方法将选定的 Word 文件传递给`docx-to-pdf`库来进行转换。一旦转换完成，回调函数将接收转换后的PDF数据。最后，我们创建一个`Blob`对象，将PDF数据存储在其中，然后使用`FileSaver`模块将其保存到本地。

3. 在你的模块中导入和声明该组件：

```typescript
import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { WordToPdfComponent } from './word-to-pdf/word-to-pdf.component';

@NgModule({
  declarations: [
    AppComponent,
    WordToPdfComponent
  ],
  imports: [
    BrowserModule
  ],
  providers: [],
  bootstrap: [AppComponent]
})
export class AppModule { }
```

现在，该组件就可以在任何需要的地方使用了。

tips：chatGPT真的nb
