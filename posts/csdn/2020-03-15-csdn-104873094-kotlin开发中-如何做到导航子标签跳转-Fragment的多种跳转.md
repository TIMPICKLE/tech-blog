# kotlin开发中，如何做到导航子标签跳转？Fragment的多种跳转

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/104873094](https://blog.csdn.net/dongnihao/article/details/104873094)
- **发布时间**：2020-03-15 09:11:18
- **来源平台**：CSDN（`dongnihao`）

U1S1，自从从JAVA转Kotlin之后，遇上各种坑。Kotlin应该是JAVA它亲兄弟，但是写起来就是各种不适应。

今天在写导航栏子页面跳转时候死活无法跳转，错误类型如图：

![](../../assets/csdn-104873094/img-01-1f935baa.png)

那么原因是我使用了 Intent 跳转页面，也就是  ：

```
  override fun  onActivityCreated(savedInstanceState: Bundle?) {
        super.onActivityCreated(savedInstanceState)
        imageButton3.setOnClickListener {
            val intent = Intent(this, Comic::class.java)
            startActivity(intent)
        }
    }
```

按道理来说，val intent = intent（contect，java.class）这样写是没错的，但是这只适用于Activity转跳另一个Activity。

回到我们程序本身，导航栏的子页面我们称之为 FragmentActivity，那么原方法必然是不对的。必须修改成：

```
  override fun  onActivityCreated(savedInstanceState: Bundle?) {
        super.onActivityCreated(savedInstanceState)
        imageButton3.setOnClickListener {
            val intent = Intent(activity, Comic::class.java)
            startActivity(intent)
        }
    }
```

很明显我们直接本页面直接使用activity替代，这样就可以实现导航栏的子页面转跳到另外一个activity。

**同样的，既然有FragmentActivity页面转跳到Activity。那么也就会存在以下多种情况（划重点兄弟萌）：**

- **1、从同一个Activiy的一个Fragment跳转到另外一个Fragment**
- **2、从一个Activity的Fragment跳转到另外一个Activity**
- **3、从一个Activity跳转到另外一个Activity的Fragment上**
- **4、从一个Activity的Fragment跳转到另外一个Activity的Fragment上**

此处参考于文章：<https://www.jianshu.com/p/ab1cb7ddf91f> ，接下来以此说明

**1、从同一个Activiy的一个Fragment跳转到另外一个Fragment**

```
getActivity().getSupportFragmentManager() 
    .beginTransaction()
    .replace(R.id.xx, new XxxFragment(), null) 
    .addToBackStack(null)
    .commit();
```

**2、从一个Activity的Fragment跳转到另外一个Activity**  
 这就是我在作业中遇到的问题。

```
Intent intent = new Intent(getActivity(),OtherActivity.class); 
startActivity(intent);
```

**3、从一个Activity跳转到另外一个Activity的Fragment上**  
 例如我们要从OtherActivity跳转到MainActivity的YourFragment上去：  
 首先，我们在OtherActivity中的跳转事件中给MainActivity传递一个名为id的参数：

```
Intent intent = new Intent(OtherActivity.this, MainActivity.class);
intent.putExtra("id",1);
startActivity(intent);
```

然后，我们在MainActivity里接收id值,对值进行判断，如果正确进行跳转操作：

```
 int id = getIntent().getIntExtra("id", 0);
 if (id == 1) {      
      getSupportFragmentManager()
        .beginTransaction()
        .replace(R.id.fragment_container,new YourFragment())
        .addToBackStack(null)
        .commit(); 
 }
```

**4、从一个Activity的Fragment跳转到另外一个Activity的Fragment上**  
 这种跳转与第三种跳转极为类似，我们只需要将上面的  
`Intent intent = new Intent(OtherActivity.this, MainActivity.class);`  
 书写在对应的Fragment中，将OtherActivity.this更改为getActivity()，其他不用改变，几个完成跳转。
