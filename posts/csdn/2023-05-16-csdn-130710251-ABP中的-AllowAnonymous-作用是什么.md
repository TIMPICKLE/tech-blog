# ABP中的[AllowAnonymous]作用是什么？

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/130710251](https://blog.csdn.net/dongnihao/article/details/130710251)
- **发布时间**：2023-05-16 17:22:51
- **来源平台**：CSDN（`dongnihao`）

### ABP中的[AllowAnonymous]作用是什么？

[AllowAnonymous] 是一个特性标记（attribute），可以应用在 ASP.NET Core MVC 或者 Web API 应用程序的控制器或方法上。它的作用是允许未经认证的用户匿名访问带有身份验证限制的控制器和方法。

通常，授权过滤器需要用户进行身份验证才能访问带有 [Authorize] 特性标记的控制器或方法。如果您想要允许某些操作不需要身份验证，也不需要注册，请使用 [AllowAnonymous] 特性标记。

例如，在您的 Web 应用程序中，您可以使用 [AllowAnonymous] 特性标记来允许任何人可以查看博客文章列表页面，而无需进行身份验证。

使用示例：

```cs
[Authorize]
public class HomeController : Controller  
{
    public IActionResult Index()
    {
        return View();
    }
    
    [AllowAnonymous]
    public IActionResult Blog()
    {
        return View();
    }
}
```

### 这个特性是如何实现的

[AllowAnonymous] 特性的实现是由 ASP.NET Core 中的授权过滤器（Authorization Filters）来处理的。

授权过滤器是在执行控制器或方法之前和之后执行的代码段，它们用于决定是否允许用户访问带有身份验证限制的控制器或方法。在 ASP.NET Core 中，有两个授权过滤器：

1. [Authorize] - 用于限制只有已认证的用户才能访问带有此特性标记的控制器或方法。
2. [AllowAnonymous] - 用于允许未经认证的用户匿名访问带有身份验证限制的控制器或方法。

当应用程序进行身份验证时，ASP.NET Core 框架会检查控制器或方法上的特性，并根据需要执行授权过滤器。 如果控制器或方法带有 [AllowAnonymous] 特性，则 ASP.NET Core 不会要求用户进行身份验证，而是允许未经身份验证的用户访问该控制器或方法。

以下是授权过滤器在 ASP.NET Core 中的基本示例：

```cs
public class AuthorizeFilter : IAuthorizationFilter
{
    public void OnAuthorization(AuthorizationFilterContext context)
    {
        // 判断当前用户是否已经通过身份验证
        if (!context.HttpContext.User.Identity.IsAuthenticated)
        {
            // 如果用户没有通过身份验证，则跳转到登录页面
            context.Result = new RedirectToRouteResult(new
                RouteValueDictionary(new { controller = "Account", action = "Login" })); 
        }
    }
}
```

在上面的示例中，我们自定义了一个授权过滤器 AuthorizeFilter，当用户没有通过身份验证时，它将重定向到登录页面。 [AllowAnonymous] 特性的实现方式与这个示例类似，在判断当前请求是否带有此特性标记时根据结果进行相应的处理。
