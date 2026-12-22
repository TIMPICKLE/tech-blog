# 译：PP-DocBee: Improving Multimodal Document Understanding Through a Bag of Tricks

- **原文链接**：[https://blog.csdn.net/dongnihao/article/details/146422805](https://blog.csdn.net/dongnihao/article/details/146422805)
- **发布时间**：2025-03-21 15:57:55
- **来源平台**：CSDN（`dongnihao`）

### 摘要

随着数字化的快速发展，各种文档图像在生产和日常生活中得到了更广泛的应用，对文档图像内容进行快速准确解析的需求变得日益迫切。因此，本文提出了PP-DocBee，一种用于端到端文档图像理解的新型多模态大语言模型。首先，我们开发了一种针对文档场景的数据合成策略，构建了一个多样化的数据集，以提高模型的泛化能力。然后，我们应用了一些训练技巧，包括动态比例采样、数据预处理和OCR后处理策略。广泛的评估表明，PP-DocBee表现出优越的性能，在英文文档理解基准上取得了最先进的结果，甚至在中文文档理解上超越了现有的开源和商业模型。源代码和预训练模型公开可用，地址为[https://github.com/PaddlePaddle/PaddleMIX。](https://github.com/PaddlePaddle/PaddleMIX%E3%80%82 "https://github.com/PaddlePaddle/PaddleMIX。")

### 1 引言

近年来，多模态大语言模型（MLLMs）在通过视觉编码器与大型语言模型对齐，实现通用视觉语言理解方面展示了显著的能力。具体来说，ViT负责图像处理以提取视觉特征，这些特征随后被MLP处理和集成，LLM组件负责理解和生成文本。这种协同组合使模型能够同时处理图像和文本信息，促进对全面多模态文档的理解。

然而，现有的MLLM模型在处理文本丰富的视觉内容（如文档、表格和图表）时表现出显著的局限性，这主要是由于两个固有约束：（1）现有的视觉到文本模块针对自然图像特征而非文本/结构化表示进行优化；（2）当前的文档理解模型在中文场景下的能力较弱。

为了有效解决这些挑战，我们引入了PP-DocBee，其主要贡献如下：

- 我们提出了一种文档数据合成策略，生成了一个包含47.7万高质量中文文档理解数据集PPInfinityDocData。我们还从各种文档来源收集了一个包含330万张图像的公开数据集。
- 我们验证了数据策略在开源多模态大模型上的有效性。实验表明，通用模型可以通过我们的数据和一些技巧提高文档理解能力。它实现了最先进的性能，超越了同类模型，并且保持了轻量级和快速的架构。

### 2 数据合成策略

在数据质量方面，现有的开源文档数据集存在显著缺陷。缺乏中文语料库、图像和文本质量参差不齐、缺乏信息提取能力以及场景多样性不足等问题尤为突出。现有的多模态大模型在生成数据时面临多个限制，这些问题直接影响了多模态大语言模型（MLLMs）对中文文档的理解能力。

我们提出了一个用于文档理解的数据生成流程，以提高中文语义理解和扩展多模态场景的覆盖范围，如图1所示。该流程针对三种典型的文档类型：文本丰富的文档、表格和图表，设计了差异化的数据生成流程。一种多模态协作生成机制平衡了数据质量和生成效率。核心技术策略包括：（1）构建结合小型光学字符识别（OCR）模型和大型语言模型的级联处理架构，可以协作弥补不足；（2）开发基于语义控制的渲染引擎，有助于扩展中文图表图像；（3）设计文档类型敏感的提示工程模板，有助于生成高质量的中文文档问答（QA）对。

#### 2.1 文本丰富的文档

文本丰富的文档是一种常见的文档类型，包含大量文本和少量图片、表格和图表。这种数据类型有助于模型理解文档的整体语义和一般问题。

我们比较了直接从图像中生成问答对的策略与结合小型OCR模型和大型语言模型生成问答对的策略。使用MLLMs生成问答对的策略可能导致知识扩展，涉及基于非文档知识生成指令的问题。此外，这种策略通常关注视觉感知信息和非常规OCR相关问题。我们提供了一个文本丰富文档图像和问答对生成的示例，如图2所示。

文本丰富图像。我们从学术论文、财务报告和研究报告等专业领域的中文PDF文档中筛选出复杂布局的文档。使用文档解析工具，我们构建了一个包含文本、图像和公式的单页文档图像数据集，保留了原始文档的布局特征。

问答生成。我们提出了一个OCR-LLM协作验证机制，利用PaddleOCR提取准确的布局结构和文本信息。随后，将OCR输出与大型语言模型（ERNIE-Bot 4.0）的语义理解能力相结合：1）使用PaddleOCR解析文档图像并获得相应的布局信息'{json\_string}'，并将图像转换为文本信息。2）设计适当的提示，使LLM能够根据上下文语义纠正OCR识别错误；3）通过指令模板控制生成的问答对的分布。使用以下提示：

Text复制

```
You are a document data visual question-answering dialogue generation system. Your main task is to design instructions and corresponding answers based on the OCR layout information of the provided document image, so that when the obtained multimodal data is used for model training, the model can fully learn the multimodal document understanding ability.Here is the OCR layout information extracted from a research report document image: {json_string}. Please imagine that you are looking at the corresponding image instead of a simple json string based on the content (text-related characters are recognized by line, please fully splice and understand it), and then combine the information in the image to design instructions and answers from the perspective of professional research report readers.When generating these dialogues, please make sure to follow the following guidelines:These instructions must meet the following requirements:1.Instructions focus on the ability to extract information from document images, and the answers can be directly observed from the image.2.Instructions and answers must be highly relevant to the image, and instructions cannot be answered without the image. If the instruction provides too much information from the image, so that the instruction can be answered without the image, it is strictly prohibited.3.The instructions must be generated based on the information in the image, and the accurate answer can be obtained in combination with the image content.4.The text characters in the provided OCR layout information contain the exact answer to the answer. Please strictly ensure that the answer is correct, otherwise do not generate the instruction and answer.5.For each layout area type (printed text, tables, charts, printed formulas, seals), if the document contains this type of information, then please generate instructions based on this type of content, otherwise no need to generate.6.The answer to the instruction should be as concise and accurate as possible. Do not repeat the question and reply directly to the answer. At the same time, ensure that the answer is directly obtained from the original text of the image, and do not summarize.7.Instructions and questions should not contain information about the layout structure.8.Instructions should directly give questions, and do not use words such as 'Please ask', 'Please answer', and 'In the document'.9.When generating instructions related to tables, if the table contains relevant information such as units, percentages, positive and negative signs, please ensure the completeness of the answer.Please generate at least 5 Chinese instructions and answers. You need to provide the generated content in JSON format. Please make sure that ‘‘‘json‘‘‘ is included in the output. You can refer to the following sample to organize your output: {template}.
```

#### 2.2 图表

对于图表数据，MLLMs通常在分析图表方面表现不佳，且高质量的中文图表图像较少。因此，我们总结了目前常见的九种图表类型，如图3所示，并为每种类型的图表设计了图像生成和问答生成方案，总结了可以提问的相应任务类型。

图表图像。我们从LLaVA-Chart公开的英文图表数据集中手动筛选并过滤掉不完整图像信息和文本图像相关性较差的数据，获得2159个高质量图表数据（包括图像、代码和数据表）作为种子数据，并开发了一种参数化中文图表图像生成引擎：1）使用LLM语义修改图表对应的代码中的参数（例如，值、轴、颜色、图例、主题），并从主题池（例如，“艺术与设计”，“科学与自然”）中随机选择并更改图表的主题；2）将图像上呈现的文本翻译成中文，当LLM输出代码时，保持其他参数不变。3）通过固定代码格式，防止生成的代码渲染成图像时出现图像标注超出图像范围等渲染问题；4）将生成的文本解析为Python代码，然后使用Matplotlib将其渲染成图像。这样，我们获得了许多具有丰富场景的中文图表图像。使用以下提示，以面积图为例：

Text复制

```
You are a highly intelligent AI familiar with data visualization and matplotlib.Given the following matplotlib code of an area chart: {code}. Please generate a diversified version of this matplotlib code of area chart. Here are some options you should follow:1.Generate data points that fit the chart and the number of data points should be as much as you can to provide, but you should not skip any data point in your code. Do not add any comment in your code.2.Add or change some data point with new corresponding values to enrich the visualization and print the final table data you use in the code within triple backticks (‘‘‘), and don’t include things like csv, plaintext in the triple backticks (‘‘‘).3.Modify the color scheme using specific color codes (e.g., #RRGGBB) for better clarity or visual appeal. Avoid using color categories.4.Change width and height of the chart reasonably.5.Change the topic, headline, and data type (which fit the topic) of the chart, put the headline in an appropriate place that does not overlap with other things (make sure the headline does not overlap with the legend! Put these two things away), you can refer and choose one (not all) of the topics from: {topics_pool}, but reduce using global topic, do not use temperature.6.Generate only an area chart with one column of value, not a stacked area chart.7.Assign annotation/text label on the chart. Do not use random data.You should choose some of these options, not all of them, to diversify the visualization.Different data points should have different values.You should give FULL code with ALL data points and don’t miss any detail.Make sure the legend appears completely in the chart after the code is rendered.Print table data first in Chinese, the table data format should be able to directly write in csv file, then print your code (keep the topic, headline, and data type (which fit the topic) of the chart in Chinese). Include the code with ‘‘‘ ‘‘‘ format.
```

问答生成。借助图表图像对应的代码和数据表，问答生成将更加准确。我们设计了一种数据-图表驱动的问答生成框架：1）从代码和数据表中提取统计特征作为问题素材；2）根据图表类型和任务类型匹配预设问题模板，如图3所示；3）使用LLM进行语义扩展和逻辑验证，生成包含专业问题和准确答案的中文问答对，格式如模板所示。使用以下提示：

Text复制

```
You are a highly intelligent AI familiar with data visualization and {chart_type}.Below is the matplotlib code for the {chart_type} chart: {code} and the corresponding table data: {table_data}.Please imagine that you are looking at the image generated by the code, not the code itself.Please generate questions of different task types based on the content of the chart.The task type is {task_types}.Remember that in your answer, only the image of the chart is given, and your answer is based on the image. The table data is the real value of the relevant numerical value in the image, so make sure the answer is correct.The value and label of the question are the real basis of your question, so make sure the answer is correct.Avoid using invalid escape characters in strings.Use approximate color names instead of hexadecimal colors.
If there are units, % and other information in the chart, please ensure the integrity of the units , % and other information in the answer.In addition, I hope to save your output as a json file, so I hope you can organize your answer like {template}, and make sure the values of human and gpt in json are all in Chinese.
```

#### 2.3 表格

除了图表数据外，表格数据在文档理解中也很重要。类似于图表，适用于多模态大模型训练的高质量中文表格数据也缺乏。因此，我们基于用于布局分析任务的内部表格数据（包括表格数据和HTML代码）设计了一种高质量的问答生成策略。我们没有生成许多独立的数据，因为文本丰富的数据将包含一些表格数据。

表格图像。基于用于布局分析任务的内部表格数据（包括表格数据和HTML代码），我们构建了一个数据集。

问答生成。我们建立了一种HTML-表格双模态对齐机制，使用原始HTML表格结构作为基准信息来设计层次化提示模板：1）提取HTML代码的表格主题和统计特征，这确保了模型理解和掌握表格中的值；2）根据预设任务类型生成符合认知逻辑的问题，这防止了输出不符合人类偏好的问答对。表格问答生成的一个示例如图4所示。使用以下提示：

Text复制

```
This is a table chart displayed by html code: {html_code}.
Please generate questions of different task types about the chart, and make sure that the answers to the questions can be clearly obtained from the chart, otherwise you can choose not to select the corresponding task.The selectable task types and their explanations are as follows:Factoid: Asks a specific fact, the answer comes from a fragment in the table or a value obtained by aggregation.Free Form: The answer has no fixed format, is usually longer, and is similar to a conversation, such as ChatGPT.Multiple Choice: The question requires selecting one of multiple options as an answer.List: The answer requires providing a series of related items, usually from multiple rows or columns in a table.Yes/No: The answer to the question can only be 'yes' or 'no'.Explanation: The answer requires explaining specific data or trends in the table.Comparison: The answer requires comparing two or more values in the table.Causal: The answer requires explaining the causal relationship between the data in the table.Computation: The answer requires some calculations, such as sum, average, etc.Classification: According to the question, classify or categorize some data in the table.Time Series: The answer requires analyzing the time series data in the table, such as trends, patterns, etc.You need to imagine that you are looking at an image rendered by the code, not the code itself. Remember in your answer, all you are given is an image of a graph, and you are answering based on the image.The values and labels are the ground truth of your question, so make sure the answer is correct.
Avoid using invalid escape characters in strings.
Also, I want to save your output to a json file, so I want you to organize your answer like
{template} and must include the answer in ‘‘‘json‘‘‘ format.
```

##### 2.3.1 PPInfinityDocData

由于智能数据生成流程，我们成功生成并筛选了47.7万高质量中文多模态数据，统称为PPInfinityDocData。该数据集对最终模型训练的提升做出了重要贡献。合成数据集的整体分布如图5所示。

PPInfinityDocData有三个类别：文本丰富文档（Doc）、图表和表格。具体分布为：Doc数量为28.8万，占总数的60%；表格数量为2.6万；图表数量为16.3万。所有中文数据为31.4万，占总数的66%。

### 3 方法论

#### 3.1 模型概述

我们选择了Qwen2-VL作为基础模型，因为它具有更高的综合精度。为了快速部署并方便更多低资源用户，我们选择了Qwen2-VL-2B模型来构建我们的PP-DocBee。尽管Qwen2-VL-2B在文档理解方面具有强大的能力，但其专长主要局限于英语场景，因为其训练数据主要为英语。在中文场景下，其表现显著欠佳，表明有巨大的改进空间。

应用我们的“Bag-of-Freebies”技术并未改变基础模型的参数数量或结构。尽管有这些限制，它显著提高了模型处理英语文档的能力，并在处理中文文档方面取得了显著提升。

#### 3.2 数据预处理

在处理图像时，Qwen2-VL采用基于补丁的方法，将图像分成多个小补丁，每个补丁通常为28×28像素，类似于视觉变压器（ViT）。这种方法将图像分解为一系列视觉标记，使模型能够更好地理解和处理图像内容。值得注意的是，Qwen2-VL的视觉标记长度是动态的，模型根据输入图像的分辨率动态调整视觉标记的数量。这种自适应机制在视觉问答（VQA）任务中尤为有效，因为它提供了更充分和全面的视觉特征。

在训练阶段，我们扩大了调整大小阈值的范围，将上限从512像素提高到768像素。这种方法旨在增加数据集的整体分辨率分布，从而丰富模型可用的视觉特征谱。 在推理阶段，对于常规分辨率的图像，按1.1到1.3的比例因子进行比例放大。相比之下，低分辨率的图像保持原有的预处理策略。这些策略提供了更全面的视觉特征，从而增强了模型的理解能力。

#### 3.3 动态比例采样训练

我们的训练数据包括多种文档理解数据集，如通用VQA图像、OCR图像、图表、丰富文本文档、数学和复杂推理任务、合成数据和平文本数据。我们实施了动态数据比例采样机制，以优化训练过程，并为不同的数据和来源分配不同的采样权重。这种方法显著提高了高质量数据的训练比例，并平衡了不同数据集之间的数量差异。

#### 3.4 OCR后处理

光学字符识别（OCR）工具或模型用于通过OCR识别从图像中预提取文本。提取的文本随后作为图像问题的辅助先验信息提供。具体来说，在推理阶段，将OCR识别的文本通过在原始问题中添加提示的方式纳入PP-DocBee模型的输入：“使用图像和OCR结果作为上下文并回答以下问题：”。这种方法有效提升了模型性能，特别是在包含清晰且有限文本的图像上。

### 4 实验

#### 4.1 训练数据

PP-DocBee使用的SFT数据集如表1所示。这一全面的集合包括各种公开数据集（如表1（a）所述）以及内部生成的合成数据集（如表1（b）所述）。整合这些数据集确保了丰富多样的训练环境，并提高了不同场景和模态的泛化能力。

#### 4.2 实现细节

PP-DocBee初始化自Qwen2-VL-2B模型，该模型采用约6.75亿参数的视觉变压器（ViT）作为视觉编码器，以及15亿参数的Qwen2大型语言模型（LLM）作为语言解码器。在监督微调（SFT）阶段，视觉编码器保持冻结状态，而LLM的参数则得以更新。PP-DocBee在包含近500万样本的数据集上训练了16k次迭代，批次大小为32。整个训练过程使用单节点8块NVIDIA A800 GPU，耗时约2天。

#### 4.3 与最先进水平的比较

我们对PP-DocBee在五个英文文本丰富图像基准和我们内部中文业务场景图像基准上进行了性能评估。将PP-DocBee与现有同参数规模的最先进OCR免费多模态大语言模型（MLLMs）以及闭源API进行了对比。 五个英文基准涵盖了文档（DocVQA、InfoVQA）、图表（ChartQA）、自然图像（TextVQA）和OCR相关图像（OCRBench）。我们内部的中文业务评估集包括财务报告、法律法规、科学工程论文、说明书、人文论文、合同、研究报告等相关场景。所有图像的分辨率都非常高，平均分辨率约为1680×1204，总计1196个数据样本。这些可以分为四种类型：印刷文本（656张图像）、表格（358张图像）、印章（15张图像）和图表（167张图像）。

| 方法 | DocVQA-test | ChartQA | InfoVQA-test | TextVQA | OCRBench |
| --- | --- | --- | --- | --- | --- |
| 闭源MLMMs |  |  |  |  |  |
| GPT-4o (OpenAI, 2024) | 92.8 | 85.7 | 79.2 | 77.4 | 73.6 |
| Gemini-1.5-Pro (Team et al., 2023) | 93.1 | 87.2 | 80.1 | 78.7 | 75.4 |
| 开源MLMMs |  |  |  |  |  |
| MiniCPM-V-2-2B (Yao et al., 2024) | 71.9 | - | - | 74.1 | 60.5 |
| Aquila-VL-2B (Gu et al., 2024) | 85.0 | 76.5 | 58.3 | 76.4 | 77.2 |
| Mini-Monkey-2B (Huang et al., 2024) | 87.4 | 76.5 | 60.1 | 76.0 | 79.4 |
| InternVL2-2B (Chen et al., 2024c) | 86.9 | 76.2 | 58.9 | 73.4 | 78.1 |
| InternVL2.5-2B (Chen et al., 2024b) | 88.7 | 79.2 | 60.9 | 74.3 | 80.4 |
| Qwen2-VL-2B (Wang et al., 2024) | 90.1 | 73.5 | 65.5 | 79.7 | 80.9(82.2) |
| PP-DocBee-2B | 90.6 | 74.6 | 66.2 | 81.2 | 82.8(83.5) |

表2：现有OCR-Free MLLMs在公开基准上的评估。括号内83.5是使用OCR后处理辅助后的得分。

如表2所示，我们比较了PP-DocBee与现有最先进OCR-Free MLLMs和APIs的性能。表格列出了多个开源和闭源模型在DocVQA、ChantQA、InfoVQA、TextVQA和OCRBench五个任务上的性能指标。通过对比这些指标，我们发现PP-DocBee-2B模型在多个任务上表现出色，尤其在TextVQA任务上取得了81.2的高分，在OCRBench任务上也取得了82.8的高分，均为表中所有模型中的最高分。在OCRBench任务中使用OCR后处理辅助后，我们得到了更高的83.5分。这一策略在Qwen2-VL上也证明了其有效性，如表所示，从80.9分提高到了82.2分。我们发现这一策略能有效提升包含清晰且有限文本的图像的处理效果。 综合考虑所有任务的性能，PP-DocBee-2B模型在综合精度方面表现最佳，这表明它在处理中文相关多模态任务时具有高准确性和可靠性。

表3展示了PP-DocBee-2B模型在多个类别的表现。值得注意的是，在“印刷文本”类别中，PP-DocBee-2B模型取得了领先的517分，超越了其他模型。此外，该模型在“表格”类别中也取得了202的高分，表明其在表格数据的理解和处理上具有较高的能力。尽管在“印章”和“图表”类别中的得分相对较低，分别为5和41，但总体得分765在所有模型中是最高的。这一结果表明，PP-DocBee-2B在处理中文多模态数据时具有较高的综合精度，并在文本识别、表格解析和理解其他视觉元素方面展现出了强大的能力。因此，可以得出结论，PP-DocBee-2B在综合精度方面表现最佳。更多案例的详细和高质量展示可在附录A中找到。

| 方法 | 印刷文本 | 表格 | 印章 | 图表 | 总分 |
| --- | --- | --- | --- | --- | --- |
| 闭源MLMMs |  |  |  |  |  |
| GPT-4o (OpenAI, 2024) | 436 | 198 | 5 | 46 | 685 |
| GLM-4V Flash (GLM et al., 2024) | 339 | 169 | 5 | 34 | 547 |
| 开源MLMMs |  |  |  |  |  |
| InternVL2.5-2B (Chen et al., 2024b) | 363 | 182 | 4 | 47 | 596 |
| Qwen2-VL-2B (Wang et al., 2024) | 476 | 167 | 8 | 29 | 680 |
| PP-DocBee-2B | 517 | 202 | 5 | 41 | 765 |

表3：现有OCR-Free MLLMs在内部中文基准上的评估。

| 方法 | DocVQA-val | ChartQA | InfoVQA-val | TextVQA | OCRBench | Internal-CN |
| --- | --- | --- | --- | --- | --- | --- |
| 基线 | 89.2 | 73.5 | 64.1 | 79.7 | 80.9 | 680 |
| 基线 + 3.3M | 89.6 | 74.3 | 65.0 | 80.6 | 81.6 | 726 |
| 基线 + PPIDD | 89.3 | 73.7 | 64.2 | 79.9 | 81.0 | 725 |
| 基线 + 3.3M + PPIDD(12%) | 89.6 | 74.6 | 65.0 | 80.6 | 81.6 | 743 |
| 基线 + 3.3M + PPIDD(12%) + MS | 89.7 | 74.6 | 65.0 | 80.6 | 81.4 | 745 |
| 基线 + 3.3M + PPIDD(20%) + MS | 89.7 | 74.6 | 65.2 | 80.6 | 80.7 | 765 |
| 基线 + 3.3M + PPIDD(30%) + MS | 89.7 | 74.4 | 64.8 | 80.6 | 80.9 | 761 |
| PP-DocBee-2B | 90.1 | 74.6 | 65.4 | 81.2 | 82.8 | 765 |

表4：PP-DocBee的消融研究。“3.3M”表示添加330万开源公开数据集。“PPIDD”表示添加47.7万合成数据集PPInfinityDocData。括号中的数字，如(20%)，表示合成数据在总训练数据中的比例。如果添加了330万公开数据集和47.7万PPInfinityDocData，则合成数据的默认比例为12%。这一比例调整代表了动态比例采样训练策略的使用。“MS”表示更多训练步骤，默认为16k步。基于“基线 + 3.3M + PPIDD + MS”，表中最后一行的PP-DocBee还使用了数据预处理，即将图像输入规模扩大。

#### 4.4 消融研究

为了建立基线性能，我们使用预训练权重初始化Qwen2-VL-2B-Instruct模型，并使用来自dvqa、chartqa、ai2d、docvqa、geoqa+和synthdog的33万样本扩展其训练。 为了全面评估，我们使用五个既定的英文基准数据集以及我们专有的内部中文场景注释评估数据集（名为Internal-CN）。 表4展示了对两项关键创新的有效性进行系统评估的消融研究：数据合成策略和动态比例采样。

数据合成策略的有效性。为了评估数据合成策略的影响，我们进行了一系列消融实验。这些实验比较了在不同设置下训练的模型的性能。 我们可以看到，在Internal-CN上，“基线 + PPIDD”（向基线添加47.7万合成数据PPInfinityDocData）的设置可以达到725分，而“基线 + 3.3M”（向基线添加330万开源数据）的设置也可以达到726分。由于我们的Internal-CN评估集更接近实际应用场景，更接近合成数据集的来源，与开源数据集相比具有一定的优势。然而，仅添加47.7万合成数据对五个既定英文基准数据集的收益有限。 这些结果表明，添加合成数据（尤其是针对实际数据集中特定弱点定制的合成数据）可以显著提高模型的中文文档场景理解性能。

动态比例采样的有效性。我们还进行了实验以评估动态比例采样的效果。在添加了330万开源数据集和47.7万合成数据集后，我们的训练数据集包含了来自不同领域的英文和中文文档图像，包括财务报告、科学文章和法律文件。从整体表格可以看出，使用相同的“基线 + 3.3M + PPIDD + MS”设置，但20%的比例设置最佳，最高得分为765。即使将比例增加到30%，得分也只有761。这一实验结果表明，根据数据的代表性特征和评估集的特点，为训练数据集分配适当的采样权重，可以显著提高模型在某些方面的性能。

### 5 结论

PP-DocBee通过两项重大创新，在文档图像理解领域取得了进展：（1）针对中文文档场景的数据合成策略；（2）一套训练技巧，如动态比例采样训练、数据预处理、OCR后处理等。这些创新显著提升了模型处理和理解复杂文档图像的能力，为该领域设定了新的基准。

在未来，我们计划在更广泛的模型上进行大量实验，并深入研究更专业化的领域，如手写文档分析。我们预计PP-DocBee提供的综合解决方案将能够应对复杂的文档分析任务，从而推动文档图像理解领域的技术进步。

### 附录A 附录

图6：科学工程论文中用于文档内容理解的案例。 图7：科学工程论文中用于表格理解的案例。 图8：科学工程论文中用于图表理解的案例。 图9：财务报告中用于表格理解的案例。
