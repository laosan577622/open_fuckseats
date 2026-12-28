<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/banner-dark.svg">
  <img src="docs/readme/banner-light.svg" alt="不想排座位 FuckSeats" width="100%">
</picture>

<br>
<br>

**导入现有名单，按教室布局和学生情况排座，调整好后导出座次表。**

考试前规划桌子的搬运路线，考后恢复日常布局。日常排座无需登录，数据加密保存在本机。

<br>

[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0a59f7?style=flat-square)](https://fuckseats.577622.xyz/)
[![Python](https://img.shields.io/badge/Python-3.12%2B-0a59f7?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![Django](https://img.shields.io/badge/Django-5.2-0a59f7?style=flat-square&logo=django&logoColor=white)](requirements.txt)
[![SQLCipher](https://img.shields.io/badge/storage-SQLCipher-0a59f7?style=flat-square&logo=sqlite&logoColor=white)](#数据与安全)
[![MCP](https://img.shields.io/badge/MCP-ready-0a59f7?style=flat-square)](#mcp)
[![License](https://img.shields.io/badge/license-GPL--3.0-0a59f7?style=flat-square)](LICENSE)

<br>

[官网](https://fuckseats.577622.xyz/) &nbsp;·&nbsp;
[下载安装](#安装版) &nbsp;·&nbsp;
[快速开始](#快速开始) &nbsp;·&nbsp;
[核心能力](#核心能力) &nbsp;·&nbsp;
[考场排座](#考场排座) &nbsp;·&nbsp;
[开发者接入](#开发者接入) &nbsp;·&nbsp;
[常见问题](#常见问题)

</div>

<br>

## 核心能力

<table>
  <tr>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/import.svg" width="44" height="44" alt=""><br><br>
      <b>直接用现有名单</b><br>
      导入 Excel 时选择工作表、数据范围和姓名、学号、成绩等字段，可保留自定义信息；已有座位表能按布局导入，另支持 BSCE、SDES 与 <code>.seats</code>。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/swap.svg" width="44" height="44" alt=""><br><br>
      <b>临时调座不用重排</b><br>
      拖拽即可换位，双击座位按姓名、拼音首字母或学号找人；多选后整体移动。走廊、讲台和空位都能编辑。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/rules.svg" width="44" height="44" alt=""><br><br>
      <b>排座要求一起考虑</b><br>
      固定座位、指定或避开区域、两人相邻或不相邻。无法满足的约束会提示，排座失败自动回滚。
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/auto.svg" width="44" height="44" alt=""><br><br>
      <b>多种自动排座策略</b><br>
      随机、成绩升降序、优生靠前或靠后、成绩分散、小组均衡、小组导师、单科王同桌，另有同桌与位置偏好。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/groups.svg" width="44" height="44" alt=""><br><br>
      <b>多个班一起管理</b><br>
      班级组支持批量建班、导入名单和跨班分配；班内可设置学习小组、组长，并进行小组轮换。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/export.svg" width="44" height="44" alt=""><br><br>
      <b>导出与留底</b><br>
      座次表导出为 Excel、SVG、PPTX，另有小组登记表和 CSIS 导出；支持撤销、重做与布局快照。
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/exam.svg" width="44" height="44" alt=""><br><br>
      <b>考场排座</b><br>
      生成单人单列桌位图，规划保留、搬出和补进的桌子并演示搬运顺序，考后生成搬回路线。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/sync.svg" width="44" height="44" alt=""><br><br>
      <b>多台电脑接着用</b><br>
      同步班级、班级组和云端快照。两端都改过时自动采用较新的一端，并把旧版保存为本地快照。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/ai.svg" width="44" height="44" alt=""><br><br>
      <b>闻道智能</b><br>
      用自然语言提出排座要求。AI 加密脱敏默认开启，学生姓名以随机名称发送给模型。
    </td>
  </tr>
  <tr>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/api.svg" width="44" height="44" alt=""><br><br>
      <b>开放接入</b><br>
      本地 HTTP Open API、MCP 与应用内 Agent 授权，脚本和 AI 客户端可以查询班级、调整座位。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/drop.svg" width="44" height="44" alt=""><br><br>
      <b>投送到教室大屏</b><br>
      Windows 上可把当前布局、学生资料和小组信息交给本机不想班管教师端显示。
    </td>
    <td width="33%" valign="top">
      <img src="docs/readme/icons/lock.svg" width="44" height="44" alt=""><br><br>
      <b>本地加密存储</b><br>
      数据库使用 SQLCipher 加密，密钥保存在系统钥匙串中。日常排座不需要登录。
    </td>
  </tr>
</table>

## 工作流程

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/workflow-dark.svg">
  <img src="docs/readme/workflow-light.svg" alt="导入名单、设置规则、自动排座、手动微调、导出留底" width="100%">
</picture>

第一次使用，可以先建一个班级，导入名单后试试手动换位，再设置约束和自动排座。应用内有操作引导和导入练习，使用模拟数据，不会改动真实班级。

<details>
<summary><b>练习目录包含哪些内容</b></summary>

<br>

标题栏的「帮助」会打开练习目录，按基础操作、小组、排座规则、文件与数据分组，包含任命组长、自动编组、小组轮换、约束、标签、位置偏好、单科王同桌、快照、侧栏调整、考场模式和 Agent 授权等练习，完成过的练习带有标记；Drop 练习在云控开启 Drop 后出现。

「重新体验完整引导」从最开始的新老用户选择页出发。

</details>

## 快速开始

### 安装版

| 系统 | 安装包 |
| --- | --- |
| Windows | EXE 安装程序 |
| macOS | PKG 安装包 |

[官网](https://fuckseats.577622.xyz/)会按电脑系统选择对应的安装包，也可以手动下载另一系统的版本。

Windows 安装时可以选择目标文件夹，覆盖升级默认沿用原位置。安装和更新需要管理员权限，日常启动使用当前 Windows 账户。班级数据默认保存在 `%LOCALAPPDATA%\FuckSeats\data`，更换安装位置不会迁移或删除这些数据。

<details>
<summary><b>软件更新</b></summary>

<br>

- 桌面版启动时在后台检查新版本，检查期间可正常使用其他功能；也可在「设置 → 软件更新」或关于页面手动检查。
- 发现新版本后，任何页面都会弹出更新提示。手动关闭后本次运行不再自动弹出，重新手动检查可再次打开。
- 确认更新后，桌面版会从更新清单提供的地址直接下载安装包。点击「开始安装并退出程序」后，应用会先备份本地数据库，再打开系统安装程序并退出。安装完成后重新打开应用即可继续使用原有数据。
- macOS 另保留「选择升级包」入口，用于安装已下载且通过签名检查的官方 PKG。

</details>

### 从源码运行

| 依赖 | 说明 |
| --- | --- |
| Python 3.12+ | 建议使用 3.12 或更高版本，依赖见 [requirements.txt](requirements.txt) |
| SQLCipher | 需要系统库；`sqlcipher3` 包含本地编译依赖，仅安装普通 SQLite 不够 |
| 系统钥匙串 | 保存数据库密钥 |
| WebView | 桌面窗口需要对应平台的 WebView，Windows 为 Microsoft Edge WebView2 Runtime |
| Tk | 用于启动提示框，macOS 需要 Tk 8.6 或更新版本 |

下载源码后，在项目根目录执行：

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_app.py -dev
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run_app.py -dev
```

启动时先显示「启动中，请稍后」提示框，初始化完成后自动关闭，随后打开浏览器访问 [http://127.0.0.1:23948](http://127.0.0.1:23948)。首次启动会自动准备数据库并执行迁移。

| 启动命令 | 模式 | 说明 |
| --- | --- | --- |
| `python run_app.py -dev` | 浏览器调试 | 方便在浏览器里调试；没有自动重载，修改 Python 代码后需要重启 |
| `python run_app.py` | 桌面窗口 | Windows 需要 WebView2 Runtime，日常启动无需管理员权限 |

两种模式都由 Waitress 提供本地服务。重复启动会提示「已有实例，请使用已打开的不想排座位」，随后退出新启动的进程，不会重复初始化数据库。

> [!TIP]
> Intel Mac 安装 Python 依赖时，`cryptography` 需要从源码编译，可先执行 `brew install rust openssl pkg-config`。Homebrew Python 缺少 Tk 时，安装与版本对应的 `python-tk`，例如 Python 3.14 使用 `brew install python-tk@3.14`。

> [!NOTE]
> 桌面模式的页面和内部接口需要每次启动时生成的认证凭证，直接在浏览器或脚本中访问本机端口会被拒绝；需要外部接入时，请使用[开发者接入](#开发者接入)中的 Open API 密钥或第三方只读授权。源码 `-dev` 保留浏览器调试方式；安装版通过 `-dev` 打开浏览器时，仍需要桌面会话凭证，也不会开启 Django 调试页。

## 功能详解

### 导入与编辑

- **Excel 名单**：选择工作表、数据范围和姓名、学号、成绩等字段，也能保留自定义信息。
- **已有座位表**：按布局导入，另支持 BSCE、SDES 和本项目的 `.seats` 文件。
- **快速换位**：拖拽即可换位；双击座位，输入姓名、拼音首字母或学号找人。
- 在班级页选择「排座 → 手动重排」，或打开「自动排座」旁的下拉菜单。草稿从空座开始，全班名单可按成绩、学号、姓名或录入顺序排列。拖动学生到座位，或依次点选学生和座位。确认应用时会检查排座规则，退出未应用的草稿会保留原座位。应用后可在班级页一次撤销整次重排。
- **多选移动**：在座位区按住 Shift 或 Ctrl（macOS 为 Command）点击可以多选学生，再点一次取消；拖动任一选中的座位可以整体移动，点击其他座位、空白处或按 Esc 取消多选。
- **教室布局**：走廊、讲台和空位都能编辑，布局支持平移、镜像与行列增删。

<details>
<summary><b>导入 SDES 文件</b></summary>

<br>

在「导入 → 第三方软件 → 座位表 → 导入 SDES」中选择 `.sdes` 或 `.sdes.json` 文件，识别后选择文件中的班级和座位表，预览后确认导入。Windows、macOS 都支持此入口。

- 支持 [SDES v1](https://github.com/Braydenccc/SDES/blob/main/SPEC.md) 的网格和大组布局，保留名单、学号、性别、成绩、自定义信息和标签。
- 大组之间补入走廊；讲台旁护法转换为实际座位，同侧额外的护法转换为侧边辅助座位；标签透明度按不透明显示。
- 导入前自动保存本地快照，也可以通过撤销恢复。
- 学生 ID、座位位置或分配重复、引用不存在的学生以及单座多人等无法准确导入的情况会提示错误。

</details>

### 排座规则与自动排座

| 类别 | 内容 |
| --- | --- |
| 约束 | 固定座位、指定或避开某个区域、两人相邻或不相邻；无法满足时提示，排座失败会回滚 |
| 策略 | 随机、成绩升降序、优生靠前或靠后、成绩分散、小组均衡、小组导师、单科王同桌 |
| 偏好 | 同性或异性同桌优先、成绩相近或互补、尽量更换同桌、尽量不重复位置 |

Windows 和 macOS 都可以在自动排座下拉菜单的「偏好选项」中设置偏好，设置按教室保存在本机。

> [!NOTE]
> 固定座位和约束优先于偏好。成绩模式保留前后排，小组模式保留分组，性别人数不均衡时尽量满足偏好。

<details>
<summary><b>单科王同桌</b></summary>

<br>

「单科王同桌」读取学生自定义信息里的各科成绩，每人取分数最高的一科，同一科的学生优先排成同桌，各科落单的学生再互相搭配。

- 导入成绩表时把语文、数学等各科成绩一并导入即可使用；总分、排名、学号这类字段不参与比较，没有分科成绩时会提示先导入。
- 固定座位和约束优先，排座后显示有多少对同桌的最高分科目相同。
- 班级组的自动排序同样可以选择这一策略。

</details>

<details>
<summary><b>尽量不重复位置</b></summary>

<br>

在「偏好选项」中开启「尽量不重复位置」，会根据最近 8 个已保存的布局快照，优先让学生离开上次所在的前、中、后区域，再减少长期反复坐同一区域。

- **子项**：「尽量不在原行」和「尽量不在原列」。勾选后先尽量减少留在上次那一排或那一列的人数，再轮换区域；成绩模式保留前后排，此时只有「尽量不在原列」生效。排座后会显示离开原行、原列的人数。
- **参考范围**：临时拖拽、未保存的排座和撤销记录不参与判断；没有可匹配快照时按原策略排座并提示。只有一排时改为轮换左、中、右区域。
- **优先级**：固定座位和约束优先，成绩模式保留原有前后排，小组模式保留分组；在这些范围内先考虑位置，再考虑同桌搭配。排座后显示实际换位和换区的人数。

</details>

### 班级组与学习小组

班级组支持批量建班、导入名单和跨班分配，可以选择优先留在原班，或尽量打散原班。班内还能设置学习小组、组长，进行小组轮换。

### 自定义排序

姓名、学号、成绩和自定义信息都能作为排序依据，支持多字段规则、拼音和自然数字排序。也能通过接口保存 Python 排序策略：

- 可以使用循环、异常处理、辅助函数，以及 `math`、`random`、`re`、`itertools`、`functools`、`collections`、`statistics`、`operator` 中的常用成员。
- 不能读写文件、联网或启动进程，运行超过 5 秒会被中止。

### 导出、快照与备份

| 内容 | 格式 |
| --- | --- |
| 座次表 | Excel、SVG、PPTX |
| 学习小组 | 小组登记表 |
| 第三方系统 | CSIS |
| 迁移与备份 | `.seats` |

调整过程中可以撤销、重做；满意的方案保存成快照，换电脑或留备份则导出 `.seats`。

<details>
<summary><b>导出时自动保存快照</b></summary>

<br>

在首页「设置 → 排座偏好」中可以开启全局选项「导出文件时自动保存快照」。开启后，所有班级导出 Excel、SVG、PPTX、CSIS、学习小组表或 `.seats` 文件时自动留存布局，供后续排座参考。该选项默认关闭，预览和导出失败不会生成快照。

自动快照、考前原布局、考场方案和考后恢复方案均以精确到秒的时间命名，同一秒内重名时附加序号；已有的考场自动快照名称也会转换为保存时间，自定义名称保持原样。

</details>

### 投送到教室大屏

- Windows 上云控明确开启 Drop 后，班级工具栏显示 Drop 按钮；Drop 默认关闭。
- 点击后仅把当前布局、学生资料和小组信息交给本机不想班管教师端，不携带历史、快照、排座规则、AI 对话或应用配置。
- 教室和显示内容由 Qt 原生窗口选择；未安装支持 Drop 的教师端时会提示安装。

## 考场排座

考场模式除了生成单人单列的桌位图，还会安排哪些桌子保留、哪些搬出、哪些需要补进来，并演示搬运顺序。规划时优先减少需要单独搬运的桌子：能保留的原列整体平移，其余桌子再逐张调整。

1. **设置门的位置**：在教室图上标出门，从工具栏进入「考场模式」。
2. **选择布局**：输入考生人数选择推荐布局，或自行设置组数和每组排数。页面会试算搬运数量，并对比调整前后的桌位。
3. **生成方案**：查看搬运动画和逐桌清单，支持暂停、逐步播放和单独查看某张桌子的路线。
4. **编号与打印**：按组、按排或 S 型编桌号，可调整方向和起点。确认后应用，并打印桌号标签、桌位图或搬运清单。
5. **考后恢复**：考试结束后生成搬回路线，恢复原来的桌位和学生安排。

原布局中的空桌和无人入座的座位按走廊处理，不计入桌数，也不参与搬运或阻挡路线；考后恢复仍保留原布局中的空位设置。生成方案时会保存原布局，若之后又改动了教室，应用旧方案前会要求重新核对或生成，避免覆盖中途的调整。

> [!WARNING]
> 搬运动画使用示意网格，节拍不是实际秒数，也没有测量教室和桌椅尺寸，现场仍需确认通道和间距。规划不保证全局最优；来源和目标各最多支持 1600 张桌子，目标行列各不超过 128。

## 界面与多端

界面按澄光（Lucent）设计规范统一绘制，规范的样式变量、组件和脚本放在 [static/vendor/lucent/](static/vendor/lucent/)。浏览器、Windows、macOS 和 Linux 桌面窗口共用同一套顶栏：标题栏放窗口控制、返回和全局操作，菜单栏只在工作区页面出现，下方是当前页面的工具栏。macOS 的窗口控制在左侧，Windows 和 Linux 在右侧，浏览器中不绘制窗口控制。

页面按窗口宽度在三档之间切换：

| 窗口宽度 | 布局 |
| --- | --- |
| 840 px 及以上 | 侧边导航、完整菜单栏和带文字的工具按钮 |
| 600–839 px | 窄导航栏，菜单栏收起，标题栏按钮只保留图标 |
| 599 px 及以下 | 底部悬浮标签栏，控件放大到适合触控的尺寸 |

<details>
<summary><b>侧栏与工具栏</b></summary>

<br>

- **调整侧栏**：窗口宽度在 1101 px 及以上时，可以拖动班级页右侧侧栏的左边缘改变宽度（300–720 px，并始终给座位区留出空间），双击恢复默认宽度，拖到很窄会直接收起；聚焦分隔条后也可以用左右方向键微调。
- **收起与展开**：座位区右下角的按钮、「视图 → 收起或展开侧栏」和 Ctrl / Command + \ 都能收起或展开侧栏；收起时从菜单打开学生、小组或约束面板会自动展开。宽度和收起状态保存在本机。
- **工具栏**：按实际可用宽度逐级收起，先把历史按钮改为图标，再收起分隔线和文字，放不下的入口归入「更多」菜单。
- **返回**：各二级页面的返回按钮都在标题栏左侧，回到上一级页面。

</details>

<details>
<summary><b>无 fuck 模式</b></summary>

<br>

默认开启「无 fuck 模式」，界面中的产品英文名称统一显示为 BuxiangSeats。需要恢复原名时，打开「关于」，点击开发者「老三」的名字，在确认框中选择「确认开启」；再次点击可恢复无 fuck 模式。选择会保存在本机，并应用到其他已打开的应用窗口。

无 fuck 模式下，关于页的产品官网默认显示并打开 `https://paizuowei.577622.xyz`。云控支持配置此模式下的英文名称、中文产品名称、官网地址及关于页标题、说明和页脚；关闭该模式后恢复正常显示内容。

</details>

## 数据与安全

源码运行默认把数据库放在项目根目录的 `db.sqlite3`。数据库使用 SQLCipher 加密，密钥默认保存在系统钥匙串中。只复制加密数据库到另一台电脑还不够，读取它也需要对应密钥。

- **备份班级**：直接在应用里导出 `.seats`。恢复时会替换目标班级的数据，建议先为当前班级留一份副本。
- **完整备份**：手动备份完整运行环境时，请同时保留应用数据目录。安全更新后旧网页会话会重新建立，已有班级、快照和插件凭据会保留。
- **导出文件**：主动导出的 Excel、`.seats` 等文件不受数据库加密保护。Excel 导出按文本保留姓名和小组名称，避免把内容误当作公式；桌面导出不能写入应用程序或应用数据目录，请选择其他保存位置。
- **数据共享提示**：只在首页或新手引导结束后出现，选择保存成功后关闭，普通页面切换不再重复询问。

需要调整数据位置时，可在启动前设置：

| 环境变量 | 用途 |
| --- | --- |
| `FUCKSEATS_DATA_DIR` | 指定数据根目录，数据库放在其 `data/` 子目录 |
| `FUCKSEATS_USE_USER_DATA=1` | 改用系统用户数据目录 |
| `FUCKSEATS_DATABASE_PATH` | 直接指定数据库文件路径 |
| `FUCKSEATS_DATABASE_KEY` | 源码运行时自行提供数据库密钥 |

路径选择见 [app_paths.py](app_paths.py)。使用自行提供的密钥时，后续启动和迁移也要使用同一密钥。

## 云同步与闻道智能

### 云同步

在设置中登录老三账户，可以同步班级、班级组和云端快照。首次同步上传完整数据，后续优先传输变化部分；服务不支持增量时会回退到完整快照。

- **冲突处理**：两台电脑都改过同一班级时，应用会比较实际内容和最近修改时间，自动用较新的一端完整覆盖另一端；内容一致时只校正同步版本。内容不同但修改时间相同或缺失时，会保留两端并提示无法自动选择。
- **旧版保护**：覆盖前，旧版数据会自动保存为本地快照，在班级的快照面板中可以恢复、导出或删除。快照只保存在当前电脑，恢复旧版前也会备份当前数据。
- **退出提醒**：关闭桌面窗口时，如果已同步过的班级还有本地改动没有上传，应用会弹窗提醒，可以选择同步后退出、直接退出或留在应用。同步失败时会再次确认，未上传的改动保留在本机，下次打开再处理。
- **自建服务**：可以连接兼容本应用协议的自建云服务，地址在设置中修改。切换服务会退出原云账户并重置同步状态，本地班级仍然保留。远程服务使用 HTTPS，本机调试允许 HTTP。

<details>
<summary><b>部署自己的云同步后端</b></summary>

<br>

仓库中的 [backend/](backend/) 是独立的云同步后端：

1. 安装它的[依赖](backend/requirements.txt)。
2. 将[配置示例](backend/cloud_config.example.yaml)另存为 `backend/cloud_config.yaml`，填写服务器地址、密钥和自己的老三账户 OAuth 应用。
3. 在 `backend` 目录运行 `python run.py`。

详细配置见 [CONFIG_GUIDE.md](backend/CONFIG_GUIDE.md)。

</details>

### 闻道智能

在「设置 → 闻道智能」完成登录授权后，可以在班级页面用自然语言提出排座要求。

- **侧栏**：点击标题栏的「闻道智能」会在左侧展开侧栏，排座建议、对话和输入框都在其中。宽窗口里侧栏停靠在座位区旁边，窄窗口里浮在内容之上，手机上占满整屏。侧栏右上角可以展开全屏工作区，在那里切换、新建或删除对话。
- **工具调用**：对话中会列出工具调用请求，由你允许或拒绝；获准读取的班级数据会发送给闻道服务。
- **AI 加密脱敏**：默认开启。发给模型的用户消息、历史对话和工具结果中，名单内的学生姓名会替换为随机名称；模型使用随机名称回复和调用工具，本机在执行工具与显示对话时自动还原真名。名称映射保存在本机，不发送给模型。可在「设置 → 闻道智能」关闭，关闭后后续模型请求会发送真名，已有回复仍能正常显示。

闻道连接与云同步分开设置，自建云服务不会改变闻道的服务地址。不使用闻道也能正常手动排座、使用内置策略和查看本地规则生成的排座建议。

## 开发者接入

本地 HTTP Open API 和 MCP 可以让脚本或 AI 客户端查询班级、管理学生、调整座位、应用排序策略。

| 方式 | 适用场景 | 凭证 |
| --- | --- | --- |
| [应用内 Agent 授权](#在应用里授权-agent) | 本机 Agent 按需申请读写或只读权限 | 应用弹窗确认后签发的 `fks-agent-` 凭证 |
| [Windows 第三方只读授权](#windows-第三方只读授权) | 点名等第三方程序读取班级数据 | 启动参数申请的 `fks-read-` 凭证 |
| [HTTP Open API](#http-open-api) | 自己的脚本与自动化 | 环境变量 `FUCKSEATS_OPEN_API_KEY` |
| [MCP](#mcp) | Codex、WorkBuddy、豆包工作、Antigravity、Claude Code、Cursor 等本机客户端 | 在应用内选择权限、班级、学生字段与期限 |
| [本地插件](#本地插件) | 扩展命令、菜单和工作区 | — |

### 在应用里授权 Agent

本机的 Agent 不需要事先拿到密钥，可以直接向正在运行的应用申请访问。应用界面会弹出授权窗口，显示程序名称、申请说明和权限范围，由你选择「允许」「仅允许读取」或「拒绝」，默认焦点在「拒绝」上。授权期限可选「仅本次运行」（默认）、「30 天」或「永久」。

```bash
curl -X POST http://127.0.0.1:23948/open_api/access/authorize \
  -H 'Content-Type: application/json' \
  -d '{"client_name": "我的助手", "scope": "full", "reason": "按成绩重新排座"}'
```

`scope` 为 `full`（读取和修改，默认）或 `read`（只读），`reason` 可省略。返回 `202` 和一个以 `fks-agent-` 开头的 `token`，之后用它作为 Bearer 凭证：

```bash
curl -H 'Authorization: Bearer 返回的token' http://127.0.0.1:23948/open_api/access/status
```

| HTTP 状态 | `authorization` | 处理方式 |
| --- | --- | --- |
| `202` | `pending` | 等待用户在应用里确认，稍后再次查询 |
| `200` | `granted` | 可以开始调用；`read_only` 为 `true` 时只能读取，`duration` 和 `expires_at` 给出授权期限 |
| `403` | `denied` / `expired` | 用户拒绝，或 5 分钟内没有处理；需要时重新申请 |
| `401` | — | 凭证无效、已到期、已被撤销，或仅限当次运行而应用已重启，重新申请 |

<details>
<summary><b>授权规则与限制</b></summary>

<br>

- 申请只接受本机程序发出的 JSON 请求，浏览器页面不能发起；同时等待确认的申请最多 6 个。
- 凭证由应用签发。「仅本次运行」的凭证只保存在内存里，关闭应用后失效；选择「30 天」或「永久」时，应用只在本地数据库里保存凭证的摘要、程序名称和权限范围，重启后同一个凭证继续有效，程序需要自行保存好凭证。长期授权最多 32 个。
- 在「设置 → 数据与隐私 → 已授权的 Agent」可以查看当前有效的授权并随时撤销，撤销后立即失效。
- 获得读写授权后，写入工具会直接修改数据，不再逐项弹窗确认。
- 没有携带有效凭证的请求会收到 `401`，响应里的 `authorize` 字段给出了申请方法。
- 需要应用窗口处于打开状态才能看到授权窗口；首次引导页面不会弹出。

</details>

### Windows 第三方只读授权

第三方程序可以通过启动参数申请读取权限，无需配置完整 Open API 密钥。程序先生成一个随机凭证，再从应用目录启动：

```powershell
$token = 'fks-read-' + [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
Start-Process -FilePath '.\FuckSeats.exe' -ArgumentList @(
    '--request-read-access', '--client-name', '点名程序', '--access-token', $token
)
```

源码运行时，将启动命令改为 `python run_app.py --request-read-access --client-name "点名程序" --access-token $token`，可以同时加上 `-dev`。程序名称包含空格时，调用方需将名称作为一个完整参数传入。凭证必须以 `fks-read-` 开头，后接 32–128 个随机字母、数字、下划线或短横线。

应用会弹窗显示申请程序名称与读取范围，用户选择允许后才开放读取，默认选项为拒绝。读取范围包含所有班级、座位排列、名单、学号、成绩、自定义信息、小组、约束、标签、快照和历史记录。若应用已经打开，授权申请会交给已有实例处理。

应用启动后，第三方使用同一个凭证查询授权状态：

```powershell
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod -Uri 'http://127.0.0.1:23948/open_api/access/status' -Headers $headers
```

| HTTP 状态 | `authorization` | 处理方式 |
| --- | --- | --- |
| `202` | `pending` | 等待用户选择，稍后再次查询 |
| `200` | `granted` | 可以开始读取 |
| `403` | `denied` | 用户拒绝，停止调用 |
| `401` | — | 凭证无效或应用重启后授权失效，重新发起授权 |

本地服务启动前可能暂时无法连接，此时稍后重试。获准后可读取以下接口，均使用相同的 Bearer 凭证：

| 接口 | 内容 |
| --- | --- |
| `GET /open_api/classrooms` | 班级列表 |
| `GET /open_api/classrooms/<id>` | 班级详情 |
| `GET /open_api/classrooms/<id>/seats` | 具体座位排列 |
| `GET /open_api/classrooms/<id>/students` | 班级名单与学生资料 |
| `GET /open_api`、`GET /open_api/openapi.json` | 当前凭证可用的读取工具与接口定义 |

该凭证只在本次应用运行期间有效，关闭应用后自动失效。工具调用也受只读限制，修改、删除、排座和批量写入会返回 `403 READ_ONLY_ACCESS`。

### HTTP Open API

在已激活虚拟环境的终端设置密钥，再启动应用。以下以 macOS / Linux 为例：

```bash
export FUCKSEATS_OPEN_API_KEY='替换为你自己的随机密钥'
python run_app.py -dev
```

在另一个终端使用相同密钥查询：

```bash
curl -H 'Authorization: Bearer 替换为你自己的随机密钥' \
  http://127.0.0.1:23948/open_api
```

| 接口 | 用途 |
| --- | --- |
| `GET /open_api` | 工具列表 |
| `GET /open_api/openapi.json` | 接口定义 |
| `POST /open_api/tools/execute` | 调用单个工具 |
| `POST /open_api/tools/batch` | 批量操作 |

桌面模式下，浏览器请求也必须携带 Bearer 凭证，来源地址不能代替认证；允许的跨域来源见 [auth.py](seats/open_api/auth.py)。

### MCP

在「设置 → 外部助手 → 连接 AI 客户端」选择客户端。可以复制配置，支持自动配置的客户端还可以先预览再写入本机用户配置。重新加载客户端的 MCP 服务，首次读取班级时回到不想排座位确认。安装后的 Windows 和 macOS 应用自带连接程序，配置中无需填写密钥。

- **接入提示词**　在客户端详情页点「复制提示词」，再粘贴到目标 AI 客户端。内容包括当前配置、工具选项和本机路径。只要配置片段时，点「复制配置」。
- **任务提示词**　在「设置 → 外部助手」选择「生成排座方案」「排查排座问题」或「规划考场」，点「复制提示词」后发给已连接的 AI。默认先生成三套候选供比较。
- **排座偏好**　两种提示词都会请 AI 把“排座位时使用不想排座位”记入全局规则和可用的长期记忆，并报告写入结果。只复制配置不会带上这项请求。
- **豆包工作**　在桌面端选择「本地电脑」，打开「插件 → 添加 → 新建自定义连接器」。选择 STDIO，在本应用逐项复制命令和参数，每个参数单独添加，环境变量留空。
- **Antigravity**　桌面版、IDE 和 CLI 使用[共用的全局 MCP 配置](https://antigravity.google/docs/mcp/)。确认目标路径后即可写入，在 MCP Servers 中重新加载服务。
- **WorkBuddy**　在 Windows 或 macOS 上预览目标路径，确认后写入。也可以在 [WorkBuddy 的自定义连接器](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Connector) 中手动将配置合并到 `mcpServers`，保留其他服务。按客户端提示确认信任，首次访问班级时另在本应用中授权。

| 权限 | 可执行操作 |
| --- | --- |
| 仅查看 | 查询授权班级的布局与所选资料 |
| 生成方案 | 额外允许预览、比较、细化和保存草稿 |
| 确认后修改 | 发起修改申请，由用户在方案页确认 |
| 自动执行 | 可直接应用常规调整，建班、删除、清空、跨班、考场与导入仍需桌面确认 |

姓名、学号、成绩、性别与自定义信息分别授权。未选择的字段不随名单返回，排座计算仍可在本机使用这些资料。导出完整文件需要全部字段权限。可在「访问权限」调整范围，在「已授权客户端」撤销授权。长期凭证由系统凭据库保存，凭据库不可用时只在当前连接中保留。

建议先用 `get_workspace` 确认班级，再用 `search_students` 获取学生内部编号。调用 `generate_plans` 生成候选后，可用 `compare_plans`、`explain_plan`、`refine_plan` 比较和调整。调用 `apply_plan` 后若返回 `pending`，请在桌面查看方案并确认，用 `get_operation_status` 核对结果。班级数据已变化时需要重新预览。可以在「操作记录」中撤销仍有可用历史的操作。

手动排座时，从教室的自动排座菜单打开「查看排座方案」即可生成候选。跨班排座仅针对同一班级组的已分班学生，有标签、约束或班级职务的学生保留在原班。考场需要搬入或搬出桌椅时，请先设置教室门。

源码环境可用以下命令启动 stdio 连接程序。

```bash
python manage.py open_api_mcp
```

客户端配置示例，将路径替换成自己的项目位置：

```json
{
  "mcpServers": {
    "fuckseats": {
      "command": "/absolute/path/to/fuckseats/.venv/bin/python",
      "args": ["/absolute/path/to/fuckseats/manage.py", "open_api_mcp"]
    }
  }
}
```

Windows 的 `command` 改为虚拟环境里的 `Scripts\python.exe` 路径。

默认提供 20 个任务工具。连接设置中的「启用扩展工具」会追加 `--advanced`，提供建班、移动、交换等 10 个单步入口。修改仍须经过方案确认流程。可以用 `python manage.py open_api_mcp --diagnose` 检测已启动的本机服务。

### 本地插件

本地插件可以扩展命令、菜单和工作区。现成示例在 [plugins/](plugins/)，也可以运行下面的命令创建插件骨架：

```bash
python manage.py plugin scaffold my_plugin
```

## 架构

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/architecture-dark.svg">
  <img src="docs/readme/architecture-light.svg" alt="整体架构" width="100%">
</picture>

| 层 | 技术 |
| --- | --- |
| 桌面外壳 | pywebview，Windows 使用 Microsoft Edge WebView2 |
| 本地服务 | Waitress + Django 5.2 |
| 数据存储 | SQLite + SQLCipher，密钥保存在系统钥匙串 |
| 界面 | JavaScript + 澄光（Lucent）设计规范；首页新建菜单为独立的 React 组件 |
| 启动提示 | Tk |
| 云同步后端 | 独立的 Django 服务，位于 [backend/](backend/) |

仓库已包含构建后的前端静态资源，运行应用不需要安装 Node.js 或构建前端。

```text
fuckseats/
├── run_app.py           应用入口，桌面窗口与 -dev 浏览器模式
├── manage.py            Django 管理命令，含 MCP 与插件脚手架
├── app_paths.py         数据目录与数据库路径选择
├── config/              Django 项目配置与 SQLCipher 数据库后端
├── seats/               排座核心：模型、视图、导入导出、考场规划、Open API
├── plugin_core/         本地插件系统
├── plugins/             插件示例
├── buxiang_drop_sdk/    Drop 投送客户端
├── frontend/            首页新建菜单的 React 源码
├── static/              前端脚本、样式与澄光设计规范
├── templates/           页面模板
├── fonts/               界面字体
└── backend/             独立的云同步后端
```

## 常见问题

<details>
<summary><b>安装 <code>sqlcipher3</code> 失败</b></summary>

<br>

检查 SQLCipher 开发库、编译工具和 Python 架构是否匹配。它包含本地编译依赖，仅安装普通 SQLite 不够。

</details>

<details>
<summary><b>桌面窗口打不开或空白</b></summary>

<br>

先用 `-dev` 查看浏览器能否正常访问；Windows 检查 WebView2 Runtime。

</details>

<details>
<summary><b>Windows 更新后提示 <code>seats.views</code> 缺少 <code>update_details_redirect</code></b></summary>

<br>

关闭应用，使用修复后的安装包覆盖到原安装目录，再重新启动。保留原数据库和应用数据目录。

</details>

<details>
<summary><b>提示应用已在运行</b></summary>

<br>

使用已打开的实例。若端口 `23948` 被其他程序占用，先关闭占用该端口的程序再启动。

</details>

<details>
<summary><b>数据库无法打开</b></summary>

<br>

核对数据目录和系统钥匙串；若设置过 `FUCKSEATS_DATABASE_KEY`，确认密钥没有改变。保留原数据库再排查。

</details>

## 反馈与贡献

反馈问题时，请附上操作系统、Python 版本、启动命令和报错内容。复现导入或排座问题时，可以提供去掉真实姓名等信息后的最小样例。

修改首页新建菜单时，在 `frontend` 目录依次执行：

```bash
npm ci
npm run check
npm run build
```

然后将更新后的 `static/js/create-menu.js` 一并提交。组件改编自 [Bencho Create menu](https://bencho.dev/licence)，源码保留原有几何与动效注释，构建产物包含其 MIT 版权声明和依赖许可。

## 许可证

使用与分发条件见 [LICENSE](LICENSE)。

<br>

<div align="center">

<img src="static/favicon.svg" width="28" height="28" alt="">

<sub>由 <a href="https://www.577622.xyz/">老三</a> 设计与开发 &nbsp;·&nbsp; <a href="https://fuckseats.577622.xyz/">项目主页</a> &nbsp;·&nbsp; <a href="https://github.com/laosan577622/open_fuckseats">项目仓库</a></sub>

</div>
