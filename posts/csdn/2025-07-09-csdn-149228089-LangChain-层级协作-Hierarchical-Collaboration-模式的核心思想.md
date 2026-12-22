# LangChain 层级协作（Hierarchical Collaboration）模式的核心思想

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/149228089](https://blog.csdn.net/dongnihao/article/details/149228089)
- **发布时间**：2025-07-09 16:51:47
- **来源平台**：CSDN（`dongnihao`）

### 解构LangChain中的层级Agent协作

在构建复杂的AI应用时，我们常常会发现单个Agent的能力上限。一个试图“无所不能”的Agent，最终可能“无一精通”。就像在人类组织中一样，解决复杂问题的最佳方式是团队协作——让不同领域的专家各司其职。

在LangChain中，\*\*层级Agent协作（Hierarchical Agent Collaboration）\*\*正是实现了这一思想的强大模式。本文将深入剖析这种模式，并揭示其核心理念：**将一个完整的Agent封装成一个工具，供另一个更高层级的Agent调用。**

#### 核心思想：Agent即工具（Agent as a Tool）

让我们先来建立一个心智模型。想象一下你是一位项目总监，你的任务是撰写一份关于“人工智能发展趋势”的市场报告。你不会亲自去谷歌搜索、整理数据、分析图表、撰写每一个字。相反，你会这样做：

1. **指令下达**：你告诉你的**研究员**：“去收集关于AI、机器学习和深度学习的最新资料。”
2. **任务执行**：研究员（他有自己的工具，比如公司内部数据库、网络搜索引擎）完成调研，并把原始资料交给你。
3. **二次分派**：你拿到资料后，转交给**数据分析师**：“分析这些资料，找出关键的趋势和见解。”
4. **整合与终稿**：分析师交付了分析报告，你最后把它交给**内容撰写人**：“基于这份分析，写一篇简洁明了的总结报告。”

在这个流程中，你作为**总监（Coordinator Agent）**，你的“工具”就是你的团队成员：研究员、分析师和撰写人。你专注于高层次的决策——“做什么”和“按什么顺序做”，而你的团队成员（**子Agent/Specialist Agents**）则专注于具体的执行——“如何做”。

这，就是LangChain层级协作的精髓。

#### 代码解构：三层架构的实现

让我们通过分析`hierarchical_agents_collaboration.py`文件来理解这一模式是如何在代码中实现的。

##### 第一层：基础工具（The Specialist’s Skills）

这是最底层的能力，是每个专家Agent赖以生存的具体技能。在我们的代码中，它们是简单的Python函数，用`@tool`装饰器标记。

```python
// ...existing code...
# 定义研究员Agent的工具
@tool
def search_information(query: str) -> str:
    """搜索与特定主题相关的信息"""
    # ... 模拟搜索 ...

# 定义分析员Agent的工具
@tool
def analyze_data(data: str) -> str:
    """分析提供的数据并给出见解"""
    # ... 模拟分析 ...

# 定义总结员Agent的工具
@tool
def create_summary(analysis: str) -> str:
    """基于分析创建总结报告"""
    # ... 模拟总结 ...
// ...existing code...
```

这些是原子性的操作，是整个系统的基石。

##### 第二层：专家Agent（The Specialist Team Members）

这是实现“Agent即工具”的关键。我们创建一些函数，它们本身也被定义为`@tool`，但它们内部的逻辑是**创建一个完整的、专门的Agent并执行它**。

以`run_researcher`为例：

```python
// ...existing code...
# 创建子Agent执行工具 - 这些工具将由主Agent调用
@tool
def run_researcher(query: str) -> str:
    """运行研究员Agent来收集信息"""
    # 1. 定义专家Agent的提示，明确其角色和可用工具
    researcher_prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一位研究助手...使用search_information工具..."),
        # ...
    ])

    # 2. 创建专家Agent，注意：它只能访问基础工具 `search_information`
    researcher_agent = create_openai_tools_agent(
        llm=llm,
        tools=[search_information], # 仅赋予基础搜索能力
        prompt=researcher_prompt
    )

    # 3. 创建该Agent的执行器
    researcher_executor = AgentExecutor(
        agent=researcher_agent,
        tools=[search_information],
        verbose=True
    )
    
    # 4. 执行并返回结果
    result = researcher_executor.invoke({"input": query, "chat_history": []})
    return result["output"]
// ...existing code...
```

`run_analyst`和`run_summarizer`的结构与此完全相同。这里的要点是：

- **封装**：`run_researcher`函数将创建和运行研究员Agent的整个复杂过程封装成了一个简单的函数调用。
- **专一**：`researcher_agent`被明确告知其角色，并且其工具箱里**只有**`search_information`这一个工具。这使得它非常专注和高效。

##### 第三层：协调员Agent（The Project Director）

这是层级结构的顶端，是我们的“项目总监”。它不关心底层的`search_information`等工具，它的工具箱里装的是我们刚刚创建的“专家Agent工具”。

```python
// ...existing code...
# 创建主Agent
coordinator_prompt = ChatPromptTemplate.from_messages([
    ("system", """你是一位协调员，负责管理和协调多个专家Agent...
    你可以使用以下工具：
    - run_researcher：运行研究员Agent来收集信息
    - run_analyst：运行分析员Agent来分析数据
    - run_summarizer：运行总结员Agent来创建总结
    ..."""),
    # ...
])

coordinator_agent = create_openai_tools_agent(
    llm=llm,
    # 注意这里的工具列表！
    tools=[run_researcher, run_analyst, run_summarizer],
    prompt=coordinator_prompt
)

coordinator_executor = AgentExecutor(
    agent=coordinator_agent,
    tools=[run_researcher, run_analyst, run_summarizer],
    verbose=True
)
// ...existing code...
```

当`coordinator_executor`接收到用户请求时，它会分析任务，然后在其工具列表（`run_researcher`, `run_analyst`, `run_summarizer`）中进行选择，从而实现对子Agent的调度。

#### 为什么这种架构如此强大？

1. **高度模块化**：每个Agent都是一个独立的模块。你可以随时优化`researcher_agent`的提示或更换其工具，而`coordinator_agent`完全不受影响。
2. **关注点分离**：主Agent专注于“做什么”（策略），子Agent专注于“怎么做”（执行）。这使得系统逻辑清晰，易于维护和调试。
3. **可扩展性强**：需要一个“代码审查”功能？没问题。只需创建一个`code_review_tool`，然后封装一个`run_code_reviewer`的专家Agent工具，最后把它加入到`coordinator_agent`的工具箱里即可。整个系统可以像乐高积木一样轻松扩展。
4. **模拟真实世界的协作**：这种模式非常自然地模拟了人类组织的协作方式，使其在处理需要多领域知识的复杂任务时非常有效。

#### 结论

通过将Agent本身抽象为工具，LangChain的层级协作模式为我们打开了构建更复杂、更智能、更健壮的AI系统的大门。它不仅仅是一种技术实现，更是一种架构思想——从构建单一的“瑞士军刀”式Agent，转向构建一个各司其职、高效协作的“专家团队”。

下次当你面对一个盘根错节的复杂任务时，不妨退后一步，思考一下：我需要的不是一个更聪明的Agent，而是一个更聪明的**Agent团队**。

**appendix**  
源代码如下：

```python
"""
LangChain 0.3 层级Agent协作示例

这个脚本展示了如何使用LangChain 0.3创建层级结构的Agent协作系统，
其中一个主Agent负责协调和管理多个子Agent。
"""

import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
import json

# 加载环境变量
load_dotenv()

# 初始化LLM
llm = ChatOpenAI(model="gpt-3.5-turbo")

# 定义研究员Agent的工具
@tool
def search_information(query: str) -> str:
    """搜索与特定主题相关的信息"""
    # 模拟搜索结果
    if "人工智能" in query:
        return "人工智能(AI)是计算机科学的一个分支，它致力于创建能够执行通常需要人类智能的任务的系统。"
    elif "机器学习" in query:
        return "机器学习是人工智能的一个子集，它专注于开发能够从数据中学习并做出预测的算法。"
    elif "深度学习" in query:
        return "深度学习是机器学习的一个子集，使用多层神经网络来模拟人脑的工作方式，特别适合处理非结构化数据。"
    else:
        return "没有找到相关信息，请尝试其他关键词。"

# 定义分析员Agent的工具
@tool
def analyze_data(data: str) -> str:
    """分析提供的数据并给出见解"""
    # 模拟分析过程
    return f"基于提供的数据分析，主要见解是：{data[:50]}...表明这是一个重要的研究领域。"

# 定义总结员Agent的工具
@tool
def create_summary(analysis: str) -> str:
    """基于分析创建总结报告"""
    # 模拟总结生成
    return f"总结报告：{analysis[:30]}...这表明该主题值得进一步研究。"

# 创建子Agent执行工具 - 这些工具将由主Agent调用
@tool
def run_researcher(query: str) -> str:
    """运行研究员Agent来收集信息"""
    # 创建研究员Agent
    researcher_prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一位研究助手，专注于收集信息。使用search_information工具来查找数据。"),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    researcher_agent = create_openai_tools_agent(
        llm=llm,
        tools=[search_information],
        prompt=researcher_prompt
    )

    researcher_executor = AgentExecutor(
        agent=researcher_agent,
        tools=[search_information],
        verbose=True
    )
    
    # 执行研究员Agent并返回结果
    result = researcher_executor.invoke({"input": query, "chat_history": []})
    return result["output"]

@tool
def run_analyst(data: str) -> str:
    """运行分析员Agent来分析数据"""
    # 创建分析员Agent
    analyst_prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一位数据分析师，专注于分析和解释数据。使用analyze_data工具来分析数据。"),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    analyst_agent = create_openai_tools_agent(
        llm=llm,
        tools=[analyze_data],
        prompt=analyst_prompt
    )

    analyst_executor = AgentExecutor(
        agent=analyst_agent,
        tools=[analyze_data],
        verbose=True
    )
    
    # 执行分析员Agent并返回结果
    result = analyst_executor.invoke({"input": f"请分析以下数据: {data}", "chat_history": []})
    return result["output"]

@tool
def run_summarizer(analysis: str) -> str:
    """运行总结员Agent来创建总结"""
    # 创建总结员Agent
    summarizer_prompt = ChatPromptTemplate.from_messages([
        ("system", "你是一位总结专家，专注于创建清晰简洁的总结。使用create_summary工具来创建总结。"),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    summarizer_agent = create_openai_tools_agent(
        llm=llm,
        tools=[create_summary],
        prompt=summarizer_prompt
    )

    summarizer_executor = AgentExecutor(
        agent=summarizer_agent,
        tools=[create_summary],
        verbose=True
    )
    
    # 执行总结员Agent并返回结果
    result = summarizer_executor.invoke({"input": f"请根据以下分析创建总结: {analysis}", "chat_history": []})
    return result["output"]

# 创建主Agent
coordinator_prompt = ChatPromptTemplate.from_messages([
    ("system", """你是一位协调员，负责管理和协调多个专家Agent来完成复杂任务。
    你可以使用以下工具：
    - run_researcher：运行研究员Agent来收集信息
    - run_analyst：运行分析员Agent来分析数据
    - run_summarizer：运行总结员Agent来创建总结
    
    你需要根据用户的请求，决定调用哪些子Agent以及以什么顺序调用它们。
    确保在每一步都提供清晰的解释，并在最终返回一个全面的结果。"""),
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}"),
    MessagesPlaceholder(variable_name="agent_scratchpad"),
])

coordinator_agent = create_openai_tools_agent(
    llm=llm,
    tools=[run_researcher, run_analyst, run_summarizer],
    prompt=coordinator_prompt
)

coordinator_executor = AgentExecutor(
    agent=coordinator_agent,
    tools=[run_researcher, run_analyst, run_summarizer],
    verbose=True
)

def run_hierarchical_agent_collaboration():
    print("开始层级Agent协作流程...\n")
    
    # 用户请求
    user_request = "我想了解人工智能、机器学习和深度学习的区别和联系"
    
    # 主Agent协调整个流程
    print(f"协调员接收到用户请求: {user_request}")
    final_result = coordinator_executor.invoke({
        "input": user_request,
        "chat_history": []
    })
    
    print("\n最终结果:")
    print(final_result["output"])
    
    return final_result

if __name__ == "__main__":
    # 确保设置了OpenAI API密钥
    if not os.getenv("OPENAI_API_KEY"):
        print("请设置OPENAI_API_KEY环境变量")
    else:
        run_hierarchical_agent_collaboration()
```
