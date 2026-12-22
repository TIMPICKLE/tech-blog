# mac 下vscode 更新时提示：Could not create temporary directory: 权限被拒绝

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/109127904](https://blog.csdn.net/dongnihao/article/details/109127904)
- **发布时间**：2020-10-17 05:17:44
- **来源平台**：CSDN（`dongnihao`）

mac 下vscode 更新时提示：Could not create temporary directory: 权限被拒绝

解决方式：

```
sudo chown $USER ~/Library/Caches/com.microsoft.VSCode.ShipIt/  
```

重启之后，就可以正常了
